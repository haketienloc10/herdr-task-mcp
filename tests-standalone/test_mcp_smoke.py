import asyncio
import json
import os
import shlex
import subprocess
import sys

import pytest

from qiqi_delegate.runtime import DelegateRuntime

def test_standalone_mcp_imports_without_supervisor_or_workspace_template(tmp_path):
    env = dict(os.environ, QIQI_WORKSPACE_ROOT=str(tmp_path))
    result = subprocess.run([
        sys.executable, "-c",
        "from qiqi_delegate.server import mcp; assert hasattr(mcp, 'run')"
    ], env=env, capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stdout + result.stderr


def test_mcp_initialize_stdio_handshake(tmp_path):
    """Import-only tests miss crashes in MCPServer.run and stdio transport."""
    env = dict(os.environ, QIQI_WORKSPACE_ROOT=str(tmp_path))
    initialize = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "qiqi-startup-test", "version": "1.0.0"},
        },
    }
    proc = subprocess.run(
        [sys.executable, "-m", "qiqi_delegate.server"],
        input=json.dumps(initialize) + "\n",
        env=env, capture_output=True, text=True, timeout=20,
    )
    replies = []
    for line in proc.stdout.splitlines():
        try:
            response = json.loads(line)
        except ValueError:
            continue
        if response.get("id") == 1:
            replies.append(response)
    assert len(replies) == 1, (
        f"MCP initialize response missing; exit={proc.returncode}; "
        f"stdout={proc.stdout[-2000:]!r}; stderr={proc.stderr[-4000:]!r}"
    )
    assert "result" in replies[0], f"MCP initialize error: {replies[0]!r}"
    assert replies[0]["result"].get("serverInfo", {}).get("name"), replies[0]

def test_failed_headless_server_readiness_reaps_detached_process(tmp_path, monkeypatch):
    """A failing status probe after spawn must not leak an orphaned Herdr."""
    rt = DelegateRuntime(tmp_path)
    calls = []

    class Child:
        returncode = None

        def terminate(self):
            calls.append("terminate")

        async def wait(self):
            calls.append("wait")
            self.returncode = -15
            return self.returncode

    child = Child()

    async def spawn(*args, **kwargs):
        calls.append("spawn")
        return child

    async def status(*args, **kwargs):
        assert args[:2] == ("status", "server")
        calls.append("status")
        # First two status checks request the headless launch; the third
        # raises after the detached child exists.
        if calls.count("status") < 3:
            return 1, "", ""
        raise RuntimeError("Herdr command timeout during startup probe")

    monkeypatch.setattr(rt, "_run", status)
    monkeypatch.setattr("qiqi_delegate.runtime.asyncio.create_subprocess_exec", spawn)

    with pytest.raises(RuntimeError, match="timeout during startup probe"):
        asyncio.run(rt._ensure_herdr_server())
    assert calls == [
        "status", "status", "spawn", "status", "terminate", "wait",
    ]


@pytest.mark.parametrize("cancel_during_reap", [False, True])
def test_cancelled_herdr_command_always_kills_and_reaps(
    tmp_path, monkeypatch, cancel_during_reap,
):
    """Cancellation, including a second cancellation during cleanup, cannot orphan children."""
    rt = DelegateRuntime(tmp_path)

    async def scenario():
        first_communicate = asyncio.Event()
        reaping = asyncio.Event()
        allow_reaping = asyncio.Event()

        class HangingChild:
            returncode = None
            killed = False
            reaped = False
            communications = 0

            def kill(self):
                self.killed = True

            async def communicate(self):
                self.communications += 1
                if self.communications == 1:
                    first_communicate.set()
                    await asyncio.Event().wait()
                reaping.set()
                await allow_reaping.wait()
                self.reaped = True
                self.returncode = -9
                return b"", b""

        child = HangingChild()

        async def spawn(*argv, **kwargs):
            assert argv[-2:] == ("status", "server")
            return child

        monkeypatch.setattr(
            "qiqi_delegate.runtime.asyncio.create_subprocess_exec", spawn,
        )
        work = asyncio.create_task(rt._run("status", "server", timeout=60))
        await asyncio.wait_for(first_communicate.wait(), 2)
        work.cancel()
        await asyncio.wait_for(reaping.wait(), 2)
        assert child.killed and not child.reaped
        if cancel_during_reap:
            work.cancel()  # Repeated cancellation must not cancel the reaper.
            await asyncio.sleep(0)
        allow_reaping.set()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(work, 2)
        assert child.killed
        assert child.reaped
        assert child.communications == 2
        assert child.returncode == -9

    asyncio.run(scenario())


def test_cancellation_during_command_timeout_cleanup_wins_after_reap(
    tmp_path, monkeypatch,
):
    """A late MCP cancellation takes precedence over an earlier command timeout."""
    rt = DelegateRuntime(tmp_path)

    async def scenario():
        first_communicate = asyncio.Event()
        cleaning_up = asyncio.Event()
        allow_reap = asyncio.Event()

        class TimedOutChild:
            returncode = None
            killed = False
            reaped = False
            communicates = 0

            def kill(self):
                self.killed = True

            async def communicate(self):
                self.communicates += 1
                if self.communicates == 1:
                    first_communicate.set()
                    await asyncio.Event().wait()
                cleaning_up.set()
                await allow_reap.wait()
                self.reaped = True
                self.returncode = -9
                return b"", b""

        child = TimedOutChild()

        async def spawn(*argv, **kwargs):
            return child

        monkeypatch.setattr(
            "qiqi_delegate.runtime.asyncio.create_subprocess_exec", spawn,
        )
        task = asyncio.create_task(rt._run("status", "server", timeout=0.01))
        await asyncio.wait_for(first_communicate.wait(), 2)
        await asyncio.wait_for(cleaning_up.wait(), 2)
        assert child.killed and not child.reaped
        task.cancel()  # Arrives while the timed-out command is being reaped.
        await asyncio.sleep(0)
        assert not task.done()
        allow_reap.set()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, 2)
        assert child.reaped and child.communicates == 2
        assert child.returncode == -9

    asyncio.run(scenario())


def test_repeated_cancellation_during_detached_server_reap_is_shielded(
    tmp_path, monkeypatch,
):
    """The second cancellation must not abandon a terminated headless server."""
    rt = DelegateRuntime(tmp_path)

    async def scenario():
        probe_in_progress = asyncio.Event()
        server_reaping = asyncio.Event()
        allow_server_reap = asyncio.Event()
        probes = []

        class DetachedServer:
            returncode = None
            terminated = False
            reaped = False

            def terminate(self):
                self.terminated = True

            async def wait(self):
                server_reaping.set()
                await allow_server_reap.wait()
                self.reaped = True
                self.returncode = -15
                return self.returncode

        server = DetachedServer()

        async def spawn(*argv, **kwargs):
            return server

        async def status(*argv, **kwargs):
            probes.append(argv)
            if len(probes) <= 2:
                return 1, "", ""
            probe_in_progress.set()
            await asyncio.Event().wait()

        monkeypatch.setattr(rt, "_run", status)
        monkeypatch.setattr(
            "qiqi_delegate.runtime.asyncio.create_subprocess_exec", spawn,
        )
        task = asyncio.create_task(rt._ensure_herdr_server())
        await asyncio.wait_for(probe_in_progress.wait(), 2)
        task.cancel()  # Cancel post-launch readiness probe.
        await asyncio.wait_for(server_reaping.wait(), 2)
        assert server.terminated and not server.reaped
        task.cancel()  # Cancel while waiting for the terminated child.
        await asyncio.sleep(0)
        assert not task.done()
        allow_server_reap.set()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, 2)
        assert server.reaped
        assert server.returncode == -15

    asyncio.run(scenario())


def test_herdr_command_asyncio_timeout_kills_and_reaps_child(tmp_path, monkeypatch):
    """Python 3.10 asyncio.TimeoutError must reach subprocess cleanup."""
    rt = DelegateRuntime(tmp_path)
    class TimedOutChild:
        returncode = None

        def __init__(self):
            self.killed = False
            self.reaped = False

        def kill(self):
            self.killed = True

        async def communicate(self):
            if self.killed:
                self.reaped = True
            return b"", b""

    child = TimedOutChild()

    async def create_child(*argv, **kwargs):
        return child

    async def raise_timeout(task, timeout):
        # Avoid leaving an un-awaited coroutine in this intentionally mocked wait.
        task.close()
        raise asyncio.TimeoutError("synthetic Python 3.10-style wait_for timeout")

    monkeypatch.setattr("qiqi_delegate.runtime.asyncio.create_subprocess_exec", create_child)
    monkeypatch.setattr("qiqi_delegate.runtime.asyncio.wait_for", raise_timeout)

    with pytest.raises(RuntimeError, match="Herdr command timeout"):
        asyncio.run(rt._run("status", "server", timeout=0.001))
    assert child.killed and child.reaped


@pytest.mark.parametrize("close_succeeds", [True, False])
def test_delegate_workspace_close_survives_repeated_cancellation(
    tmp_path, monkeypatch, close_succeeds,
):
    """Never abandon workspace close on a second cancellation of the request."""
    repo = tmp_path / "backend"
    repo.mkdir()
    subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
    (tmp_path / "repos.yaml").write_text(
        "repositories:\\n  - name: backend\\n    path: backend\\n".replace("\\n", "\n")
    )
    (tmp_path / "agent-routing.yaml").write_text(
        "routes:\\n  codex-balanced:\\n    agent: codex\\n    args: []\\n".replace("\\n", "\n")
    )
    rt = DelegateRuntime(tmp_path)
    monkeypatch.setattr("qiqi_delegate.runtime.shutil.which", lambda _: "/bin/true")

    async def scenario():
        prompting = asyncio.Event()
        closing = asyncio.Event()
        permit_close = asyncio.Event()
        close_completed = False
        close_calls = 0

        async def server_ready():
            return None

        async def create_workspace(*args, **kwargs):
            return {"workspace": {"workspace_id": "w-cancel"}, "root_pane": {"pane_id": "p"}}

        async def start(*args, **kwargs):
            return "peer", {"agent_status": "idle"}

        async def prompt(*args, **kwargs):
            prompting.set()
            await asyncio.Event().wait()

        async def run(*args, **kwargs):
            nonlocal close_calls, close_completed
            assert args == ("workspace", "close", "w-cancel")
            close_calls += 1
            closing.set()
            await permit_close.wait()
            if not close_succeeds:
                raise RuntimeError("synthetic close failure")
            close_completed = True
            return 0, "", ""

        monkeypatch.setattr(rt, "_ensure_herdr_server", server_ready)
        monkeypatch.setattr(rt, "_json", create_workspace)
        monkeypatch.setattr(rt, "_start_agent", start)
        monkeypatch.setattr(rt, "_prompt", prompt)
        monkeypatch.setattr(rt, "_run", run)
        task = asyncio.create_task(
            rt.delegate(repository="backend", route="codex-balanced", prompt="Test")
        )
        await asyncio.wait_for(prompting.wait(), 2)
        with rt._connect() as db:
            assert db.execute("SELECT count(*) FROM write_claims").fetchone()[0] == 1
        task.cancel()  # Cancel while Peer is working.
        await asyncio.wait_for(closing.wait(), 2)
        task.cancel()  # Cancel again while workspace teardown is blocked.
        await asyncio.sleep(0)
        assert not task.done()
        with rt._connect() as db:
            assert db.execute("SELECT count(*) FROM write_claims").fetchone()[0] == 1
        permit_close.set()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, 2)
        assert close_calls == 1
        assert close_completed is close_succeeds
        with rt._connect() as db:
            # Keep the write claim if Herdr does not confirm workspace closure.
            assert db.execute("SELECT count(*) FROM write_claims").fetchone()[0] == (
                0 if close_succeeds else 1
            )

    asyncio.run(scenario())


def test_direct_native_capture_creates_and_releases_repo_claim(tmp_path, monkeypatch):
    repo = tmp_path / "backend"
    repo.mkdir()
    subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
    (tmp_path / "repos.yaml").write_text(
        "repositories:\n  - name: backend\n    path: backend\n"
    )
    (tmp_path / "agent-routing.yaml").write_text(
        "routes:\n  codex-balanced:\n    agent: codex\n    args: []\n"
    )
    rt = DelegateRuntime(tmp_path)
    monkeypatch.setattr("qiqi_delegate.runtime.shutil.which", lambda _: "/bin/true")
    async def mock_json(*args, **kwargs):
        assert args[:2] == ("workspace", "create")
        return {"workspace": {"workspace_id": "w1"}, "root_pane": {"pane_id": "p1"}}
    async def mock_start(*args, **kwargs):
        return "myagent", {"agent_status": "idle"}
    async def mock_prompt(*args, **kwargs):
        return "done", {
            "agent_status": "done",
            "agent_session": {"kind": "id", "agent": "codex", "value": "native-session-1"}
        }
    async def mock_capture(*args, **kwargs):
        return {"state": "settled", "agent_response": "Native hook result was captured"}
    async def mock_run(*args, **kwargs):
        if args[:2] == ("status", "server"):
            return 0, "", ""
        assert args[:3] == ("workspace", "close", "w1")
        return 0, "", ""
    monkeypatch.setattr(rt, "_json", mock_json)
    monkeypatch.setattr(rt, "_start_agent", mock_start)
    monkeypatch.setattr(rt, "_prompt", mock_prompt)
    monkeypatch.setattr(rt, "_capture", mock_capture)
    monkeypatch.setattr(rt, "_run", mock_run)
    result = asyncio.run(rt.delegate(
        repository="backend", route="codex-balanced", prompt="API implementation",
    ))
    assert result["state"] == "settled"
    assert result["session_id"] == "native-session-1"
    assert result["agent_response"] == "Native hook result was captured"
    with rt._connect() as db:
        assert db.execute("SELECT count(*) FROM turns").fetchone()[0] == 1
        assert db.execute("SELECT count(*) FROM write_claims").fetchone()[0] == 0
    assert not (repo / ".qiqi").exists()
    assert not (repo / ".herdr-task-mcp").exists()

def test_tool_errors_include_registry_reason_and_repair_action(tmp_path):
    """No generic 'Error executing tool' when a sibling/registry path is invalid."""
    (tmp_path / "repos.yaml").write_text(
        "repositories:\n  - name: frontend\n    path: ../../forbidden\n"
    )
    (tmp_path / "agent-routing.yaml").write_text(
        "routes:\n  codex-balanced:\n    agent: codex\n    args: []\n"
    )
    script = """
import asyncio
from mcp.server.mcpserver.exceptions import ToolError
from qiqi_delegate.server import delegate, workspace_info

async def verify():
    for label, invocation in (
        ('delegate', lambda: delegate('frontend', 'Read frontend')),
        ('info', lambda: workspace_info()),
    ):
        try:
            await invocation()
        except ToolError as exc:
            message = str(exc)
            assert 'code=repository_registry_invalid' in message, message
            assert 'escapes the workspace parent boundary' in message, message
            assert 'action=' in message, message
        else:
            raise AssertionError(label + ': invalid path unexpectedly accepted')
asyncio.run(verify())
"""
    env = dict(os.environ, QIQI_WORKSPACE_ROOT=str(tmp_path))
    result = subprocess.run(
        [sys.executable, "-c", script], env=env,
        capture_output=True, text=True, timeout=20
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_herdr_uses_current_socket_by_default_and_named_session_only_when_opted_in(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("HERDR_SOCKET_PATH", "/tmp/herdr-existing.sock")
    monkeypatch.delenv("QIQI_HERDR_SESSION", raising=False)
    current = DelegateRuntime(tmp_path)
    assert current.herdr_session is None
    assert current._herdr_argv("workspace", "list") == [
        "herdr", "workspace", "list"
    ]

    monkeypatch.setenv("QIQI_HERDR_SESSION", "isolated-work")
    dedicated = DelegateRuntime(tmp_path)
    assert dedicated._herdr_argv("workspace", "list") == [
        "herdr", "--session", "isolated-work", "workspace", "list"
    ]

    monkeypatch.setenv("QIQI_HERDR_SESSION", " ")
    with pytest.raises(ValueError, match="non-empty"):
        DelegateRuntime(tmp_path)


def test_herdr_existing_server_reused_without_nested_client_launch(tmp_path, monkeypatch):
    rt = DelegateRuntime(tmp_path)
    calls = []
    async def healthy(*args, **kwargs):
        calls.append(args)
        assert args[:2] == ("status", "server")
        return 0, "", ""
    monkeypatch.setattr(rt, "_run", healthy)
    asyncio.run(rt._ensure_herdr_server())
    assert calls == [("status", "server")]


def test_herdr_missing_server_starts_headless_without_session_attach(tmp_path, monkeypatch):
    monkeypatch.delenv("QIQI_HERDR_SESSION", raising=False)
    rt = DelegateRuntime(tmp_path)
    commands = []
    checks = []
    class FakeServer:
        returncode = None
    async def probe(*args, **kwargs):
        checks.append(args)
        assert args[:2] == ("status", "server")
        return (0 if len(checks) >= 3 else 1), "", ""
    async def launch(*argv, **kwargs):
        commands.append((argv, kwargs))
        return FakeServer()

    monkeypatch.setattr(rt, "_run", probe)
    monkeypatch.setattr("qiqi_delegate.runtime.asyncio.create_subprocess_exec", launch)
    asyncio.run(rt._ensure_herdr_server())
    assert len(checks) == 3
    assert len(commands) == 1
    argv, options = commands[0]
    assert argv == ("herdr", "server")
    assert options["start_new_session"] is True
    assert "attach" not in argv



def test_workspace_info_reports_default_route_and_rejects_unknown_default(tmp_path):
    repo = tmp_path / "frontend"
    repo.mkdir()
    subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
    (tmp_path / "repos.yaml").write_text(
        "repositories:\n  - name: frontend\n    path: frontend\n"
    )
    routing = tmp_path / "agent-routing.yaml"
    routing.write_text(
        "routes:\n  codex-balanced:\n    agent: codex\n    args: []\n"
    )
    script = """
import asyncio
from pathlib import Path
from mcp.server.mcpserver.exceptions import ToolError
from qiqi_delegate.server import delegate, workspace_info

async def main():
    info = await workspace_info()
    assert info["repositories"] == ["frontend"], info
    assert info["default_route"] == "codex-balanced", info
    assert info["agent"] == "codex", info
    assert info["herdr_session"] == "qiqi-delegate", info
    Path("agent-routing.yaml").write_text(
        "default_route: explore\\nroutes:\\n  codex-balanced: {agent: codex, args: []}\\n"
    )
    for call in (workspace_info, lambda: delegate("frontend", "Inspect")):
        try:
            await call()
        except ToolError as exc:
            assert "default_route must name a configured route" in str(exc), str(exc)
        else:
            raise AssertionError("unknown default_route accepted")
asyncio.run(main())
"""
    env = dict(os.environ, QIQI_WORKSPACE_ROOT=str(tmp_path),
               QIQI_HERDR_SESSION="qiqi-delegate")
    proc = subprocess.run([sys.executable, "-c", script], env=env, cwd=tmp_path,
                          capture_output=True, text=True, timeout=20)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_blocked_startup_preserves_workspace_claim_and_diagnostics(tmp_path, monkeypatch):
    """Startup approval must not lose its pane before the user can inspect it."""
    from qiqi_delegate.runtime import AgentStartupBlocked
    repo = tmp_path / "backend"
    repo.mkdir()
    subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
    (tmp_path / "repos.yaml").write_text(
        "repositories:\n  - name: backend\n    path: backend\n"
    )
    (tmp_path / "agent-routing.yaml").write_text(
        "routes:\n  codex-balanced:\n    agent: codex\n    args: []\n"
    )
    rt = DelegateRuntime(tmp_path)
    recorded_sinks = []
    original_hook_args = rt._hook_args

    def capture_sink(adapter, sink, nonce):
        recorded_sinks.append(sink)
        return original_hook_args(adapter, sink, nonce)

    monkeypatch.setattr(rt, "_hook_args", capture_sink)
    monkeypatch.setattr("qiqi_delegate.runtime.shutil.which", lambda _: "/bin/true")
    async def ready():
        return None
    async def create(*args, **kwargs):
        assert args[:2] == ("workspace", "create")
        return {"workspace": {"workspace_id": "w-blocked"}, "root_pane": {"pane_id": "p-blocked"}}
    calls = []
    async def commands(*args, **kwargs):
        calls.append(args)
        if args[:2] == ("agent", "start"):
            return 1, "", json.dumps({"error": {
                "code": "agent_not_ready", "message": "blocked during startup"
            }})
        if args[:2] == ("agent", "explain"):
            return 0, '{"status":"blocked","matcher":"approval"}', ""
        if args[:2] == ("workspace", "close"):
            raise AssertionError("must not destroy blocked startup pane")
        raise AssertionError(args)
    monkeypatch.setattr(rt, "_ensure_herdr_server", ready)
    monkeypatch.setattr(rt, "_json", create)
    monkeypatch.setattr(rt, "_run", commands)
    with pytest.raises(AgentStartupBlocked) as exc:
        asyncio.run(rt.delegate(
            repository="backend", route="codex-balanced", prompt="Inspect module",
        ))
    error = str(exc.value)
    assert "agent_not_ready" in error
    assert "workspace_id=w-blocked" in error
    assert "write_claim_id=turn:" in error
    assert "agent explain" in error and "agent read" in error
    # Recovery must use the MCP process interpreter, not an unqualified CLI
    # which is absent from PATH under the documented non-activated venv setup.
    assert (
        f"{shlex.quote(sys.executable)} -m qiqi_delegate.maintenance "
        "release-claim" in error
    )
    assert f"--workspace {shlex.quote(str(tmp_path.resolve()))}" in error
    assert "--worker-termination-confirmed" in error
    assert "qiqi-delegate-admin" not in error
    assert not any(x[:2] == ("workspace", "close") for x in calls)
    with rt._connect() as db:
        claim = db.execute("SELECT claim_id FROM write_claims WHERE repository='backend'").fetchone()
    assert claim is not None and claim[0] in error
    assert f"--claim-id {shlex.quote(claim[0])}" in error
    assert exc.value.recovery_command in exc.value.actionable_detail()
    # Normal Peer/Discovery delegates keep the original managed temporary
    # hook lifecycle and do not leak a sink that has no recovery operation.
    assert len(recorded_sinks) == 1
    assert not recorded_sinks[0].exists()


def test_long_recovery_command_survives_public_mcp_error(tmp_path, monkeypatch):
    """Clip verbose diagnostics, not exact recovery arguments, on the direct tool."""
    monkeypatch.setenv("QIQI_WORKSPACE_ROOT", str(tmp_path))
    from mcp.server.mcpserver.exceptions import ToolError
    from qiqi_delegate.runtime import AgentStartupBlocked
    from qiqi_delegate.server import _public_tool_errors

    long_workspace = "/tmp/" + "/".join(["it's-a-long-workspace-" * 15] * 6)
    recovery = (
        f"{shlex.quote(sys.executable)} -m qiqi_delegate.maintenance "
        f"release-claim --workspace {shlex.quote(long_workspace)} "
        "--repository backend --claim-id turn:actual "
        "--worker-termination-confirmed"
    )
    blocker = AgentStartupBlocked(
        "qiqi-agent", "pane-id", "startup evidence " * 200,
        recovery_command=recovery,
        public_context="agent_not_ready; inspect: " + "verbose data " * 200,
    )

    @_public_tool_errors
    async def blocked():
        raise blocker

    with pytest.raises(ToolError) as exc:
        asyncio.run(blocked())
    public = str(exc.value)
    assert public.startswith("code=agent_startup_blocked;")
    assert f"recovery_command={recovery}" in public
    assert public.endswith("operator-side claim cleanup before retrying.")
    assert "--repository backend --claim-id turn:actual " in public
    assert "--worker-termination-confirmed" in public
    assert len(public) > 1200
    assert "verbose data " * 100 not in public


def test_removed_mcp_tools_are_not_public(tmp_path, monkeypatch):
    """Review batching is the only public review entry point; recovery is not MCP."""
    monkeypatch.setenv("QIQI_WORKSPACE_ROOT", str(tmp_path))
    from qiqi_delegate import server
    for removed in ("get_node_review", "release_write_claim", *REMOVED_LEGACY_TOOLS):
        assert not hasattr(server, removed), removed
    assert hasattr(server, "delegate")


def test_native_ambiguous_capture_is_reported_without_a_turn(tmp_path, monkeypatch):
    """An ambiguous capture returns no response and leaves no turn or claim."""

    repo = tmp_path / "backend"
    repo.mkdir()
    subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
    (tmp_path / "repos.yaml").write_text(
        "repositories:\n  - name: backend\n    path: backend\n"
    )
    (tmp_path / "agent-routing.yaml").write_text(
        "routes:\n  codex-balanced:\n    agent: codex\n    args: []\n"
    )
    rt = DelegateRuntime(tmp_path)
    monkeypatch.setattr("qiqi_delegate.runtime.shutil.which", lambda _: "/bin/true")

    async def ready():
        return None

    async def create(*args, **kwargs):
        assert args[:2] == ("workspace", "create")
        return {"workspace": {"workspace_id": "w1"}, "root_pane": {"pane_id": "p1"}}

    async def start(*args, **kwargs):
        return "agent1", {"agent_status": "idle"}

    async def prompt(*args, **kwargs):
        return "done", {
            "agent_status": "done",
            "agent_session": {"kind": "id", "agent": "codex", "value": "native-1"},
        }

    async def capture(*args, **kwargs):
        return {
            "state": "capture_ambiguous",
            "agent_response": None,
            "candidate_count": 2,
        }

    async def run(*args, **kwargs):
        assert args[:3] == ("workspace", "close", "w1")
        return 0, "", ""

    monkeypatch.setattr(rt, "_ensure_herdr_server", ready)
    monkeypatch.setattr(rt, "_json", create)
    monkeypatch.setattr(rt, "_start_agent", start)
    monkeypatch.setattr(rt, "_prompt", prompt)
    monkeypatch.setattr(rt, "_capture", capture)
    monkeypatch.setattr(rt, "_run", run)

    output = asyncio.run(rt.delegate(
        repository="backend", route="codex-balanced", prompt="Inspect",
    ))
    assert output["state"] == "capture_ambiguous"
    assert output["agent_response"] is None
    assert output["candidate_count"] == 2
    with rt._connect() as db:
        assert db.execute("SELECT count(*) FROM turns").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM write_claims").fetchone()[0] == 0



PUBLIC_LEAD_TOOLS = {"workspace_info", "delegate", "read_response"}
REMOVED_LEGACY_TOOLS = (
    "prepare_task_request", "get_task_request", "get_task_request_summary",
    "add_task_source", "submit_context_assessment", "delegate_discovery",
    "delegate_repo_task", "start_graph", "get_node_reviews",
    "submit_workflow", "continue_workflow", "get_task_source", "get_review_bundle",
    "get_review_evidence", "submit_decisions", "reconcile_graph", "delegate_next",
    "get_graph", "get_graph_definition", "rebind_graph",
)


def test_mcp_tool_registry_exposes_only_the_lead_workflow(tmp_path):
    """Complete the MCP handshake before asking for tools/list over live stdio."""
    env = dict(os.environ, QIQI_WORKSPACE_ROOT=str(tmp_path))
    initialize = {
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "qiqi-evaluator-regression", "version": "1"},
        },
    }

    async def query_tools():
        proc = await asyncio.create_subprocess_exec(
            sys.executable, "-m", "qiqi_delegate.server",
            env=env, stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            limit=1024 * 1024,
        )
        assert proc.stdin is not None and proc.stdout is not None

        async def response_for(request_id):
            async def read_reply():
                while line := await proc.stdout.readline():
                    try:
                        message = json.loads(line)
                    except ValueError:
                        continue
                    if message.get("id") == request_id:
                        return message
                stderr = await proc.stderr.read()
                raise AssertionError(
                    f"MCP closed before response {request_id}: "
                    f"stderr={stderr.decode(errors='replace')[-4000:]}"
                )
            return await asyncio.wait_for(read_reply(), timeout=20)

        try:
            proc.stdin.write((json.dumps(initialize) + "\n").encode())
            await proc.stdin.drain()
            first = await response_for(1)
            assert "result" in first, first

            # Closing stdin immediately after sending all three frames races
            # the MCP server's EOF shutdown against tools/list processing.
            messages = (
                {"jsonrpc": "2.0", "method": "notifications/initialized"},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            )
            proc.stdin.write(
                "".join(json.dumps(message) + "\n" for message in messages).encode()
            )
            await proc.stdin.drain()
            return await response_for(2)
        finally:
            proc.stdin.close()
            try:
                await asyncio.wait_for(proc.wait(), timeout=5)
            except asyncio.TimeoutError:
                proc.kill()
                await proc.wait()

    response = asyncio.run(query_tools())
    assert "result" in response, response
    names = {tool["name"] for tool in response["result"]["tools"]}
    assert names == PUBLIC_LEAD_TOOLS
    assert not names.intersection({
        "start_final_evaluation",
        "get_final_evaluation",
        "finalize_graph",
        "show_final_evaluation",
        "recover_final_evaluation",
    })
    assert not any("evaluat" in name.lower() for name in names)
