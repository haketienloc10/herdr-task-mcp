"""Lead-facing delegate tool: plain prompts, resume and repository isolation."""
import asyncio
import importlib
import subprocess

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from qiqi_delegate.runtime import PROMPT_HEADER, RESPONSE_PAGE_BYTES, DelegateRuntime


def environment(tmp_path, monkeypatch):
    control = tmp_path / "control"
    control.mkdir()
    repo = tmp_path / "backend"
    repo.mkdir()
    subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
    (control / "repos.yaml").write_text(
        "repositories:\n  - name: backend\n    path: ../backend\n",
        encoding="utf-8",
    )
    (control / "agent-routing.yaml").write_text(
        'routes:\n  codex-balanced:\n    agent: codex\n    args: []\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("QIQI_WORKSPACE_ROOT", str(control))
    runtime = DelegateRuntime(control)
    server = importlib.import_module("qiqi_delegate.server")
    monkeypatch.setattr(server, "runtime", runtime)
    return server, runtime


def test_delegate_sends_headed_prompts_and_resumes_only_in_the_same_repository(
    tmp_path, monkeypatch,
):
    server, runtime = environment(tmp_path, monkeypatch)
    frontend = tmp_path / "frontend"
    frontend.mkdir()
    subprocess.run(["git", "-C", str(frontend), "init", "-q"], check=True)
    repos = runtime.root / "repos.yaml"
    repos.write_text(repos.read_text() + "  - name: frontend\n    path: ../frontend\n")
    (runtime.root / "agent-routing.yaml").write_text(
        "default_route: selected\n"
        "routes:\n"
        "  claude-balanced: {agent: claude, args: []}\n"
        "  selected: {agent: codex, args: []}\n",
    )

    directories, launch_args, prompts = [], [], []

    async def create(*args):
        assert args[:2] == ("workspace", "create")
        directories.append(args[args.index("--cwd") + 1])
        return {"workspace": {"workspace_id": "w"}, "root_pane": {"pane_id": "p"}}

    async def start(pane, adapter, args):
        assert (pane, adapter) == ("p", "codex")
        launch_args.append(args)
        return f"{directories[-1].rsplit('/', 1)[-1]}-session", {}

    async def prompt(name, text, adapter):
        prompts.append(text)
        return "done", {
            "agent_session": {"kind": "id", "agent": adapter, "value": name}
        }

    async def capture(sink, nonce, adapter, session_id):
        return {"state": "settled", "agent_response": f"Reply from {session_id}"}

    async def run(*args, **kwargs):
        assert args in (("status", "server"), ("workspace", "close", "w"))
        return 0, "", ""

    monkeypatch.setattr("qiqi_delegate.runtime.shutil.which", lambda _: "/bin/true")
    monkeypatch.setattr(runtime, "_json", create)
    monkeypatch.setattr(runtime, "_start_agent", start)
    monkeypatch.setattr(runtime, "_prompt", prompt)
    monkeypatch.setattr(runtime, "_capture", capture)
    monkeypatch.setattr(runtime, "_run", run)

    initial_prompt = "Đọc source.\nBáo vị trí file:line."

    async def scenario():
        first = await server.delegate(repository="backend", prompt=initial_prompt)
        assert first["agent_response"] == "Reply from backend-session"
        second = await server.delegate(repository="frontend", prompt="- Kiểm tra ảnh hưởng")
        assert second["session_id"] == "frontend-session"
        follow_up = await server.delegate(
            repository="backend", prompt="/clear", session_id=first["session_id"],
        )
        assert follow_up["session_id"] == first["session_id"]
        with pytest.raises(ToolError, match="session owned by another repository/agent"):
            await server.delegate(
                repository="frontend", prompt="Sai module", session_id=first["session_id"],
            )
        with pytest.raises(ToolError, match="session_id must be non-empty"):
            await server.delegate(repository="backend", prompt="Xem thêm", session_id="")
        with pytest.raises(ToolError, match="prompt must contain text"):
            await server.delegate(repository="backend", prompt=" \n")

    asyncio.run(scenario())
    assert directories == [str(tmp_path / "backend"), str(frontend), str(tmp_path / "backend")]
    assert not PROMPT_HEADER.startswith("/")
    assert prompts == [
        PROMPT_HEADER + text
        for text in (initial_prompt, "- Kiểm tra ảnh hưởng", "/clear")
    ]
    assert launch_args[-1][-2:] == ["resume", "backend-session"]
    with runtime._connect() as db:
        assert db.execute("SELECT count(*) FROM write_claims").fetchone()[0] == 0


def test_long_response_is_paged_without_loss(tmp_path, monkeypatch):
    server, runtime = environment(tmp_path, monkeypatch)
    # Mixed 1-, 2- and 3-byte characters: page cuts must not split or drop any.
    report = "".join(f"{i} Kiểm tra 調査 a\n" for i in range(6000))

    async def create(*args):
        return {"workspace": {"workspace_id": "w"}, "root_pane": {"pane_id": "p"}}

    async def start(*args):
        return "peer", {}

    async def prompt(name, text, adapter):
        return "done", {"agent_session": {"kind": "id", "agent": adapter, "value": name}}

    async def capture(*args):
        return {"state": "settled", "agent_response": report}

    async def run(*args, **kwargs):
        return 0, "", ""

    monkeypatch.setattr("qiqi_delegate.runtime.shutil.which", lambda _: "/bin/true")
    for name, stub in (("_json", create), ("_start_agent", start), ("_prompt", prompt),
                       ("_capture", capture), ("_run", run)):
        monkeypatch.setattr(runtime, name, stub)

    async def scenario():
        page = await server.delegate(repository="backend", prompt="Khảo sát")
        assert page["truncated"] is True
        assert page["total_chars"] == len(report)
        turn_id, pages = page["turn_id"], [page["agent_response"]]
        while page["next_offset"] is not None:
            page = await server.read_response(turn_id, page["next_offset"])
            pages.append(page["agent_response"])
        assert page["truncated"] is False
        assert "".join(pages) == report
        assert all(len(text.encode()) <= RESPONSE_PAGE_BYTES for text in pages)
        for offset in (-1, len(report) + 1):
            with pytest.raises(ToolError, match="offset must be between"):
                await server.read_response(turn_id, offset)
        with pytest.raises(ToolError, match="unknown turn_id"):
            await server.read_response("missing", 0)

    asyncio.run(scenario())
