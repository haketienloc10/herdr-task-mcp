"""Standalone QiQi MCP tools: delegate prompts to Peers in Herdr."""
from __future__ import annotations

import os
from functools import wraps
from typing import Any
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from qiqi_delegate.runtime import AgentStartupBlocked, DelegateRuntime, workspace_root

runtime = DelegateRuntime(workspace_root())
mcp = MCPServer(
    "QiQi Delegate (standalone)",
    instructions=(
        "Lead delegates repository work to Peers; the workspace AGENTS.md holds the full Lead policy. "
        "Use workspace_info when you need repository names. Call delegate with a prompt "
        "for one registered repository. Read agent_response and reuse session_id for "
        "a follow-up in the same Peer conversation. When truncated is true, call "
        "read_response until next_offset is null before judging the result. For work across repositories, "
        "send a separate prompt to each repository and combine the results. "
        "Lead never reads, edits or runs commands in target repositories."
    ),
)

def _public_tool_errors(func):
    """Expose actionable input/runtime failures instead of 'Error executing tool'."""
    @wraps(func)
    async def wrapper(*args, **kwargs):
        try:
            return await func(*args, **kwargs)
        except ToolError:
            raise
        except (ValueError, RuntimeError) as exc:
            detail = str(exc).strip() or type(exc).__name__
            lowered = detail.lower()
            if "agent_not_ready" in lowered:
                code = "agent_startup_blocked"
                action = (
                    "inspect the preserved Herdr startup pane using the exact "
                    "agent name and workspace ID in the error; handle any "
                    "interactive trust/auth prompt manually. After closing "
                    "the workspace and confirming the worker stopped, arrange "
                    "operator-side claim cleanup before retrying."
                )
            elif "repos.yaml" in lowered or "repository" in lowered:
                code = "repository_registry_invalid"
                action = (
                    "check repos.yaml paths against existing exact Git roots; "
                    "paths inside the workspace or to registered sibling repos "
                    "under the workspace parent are supported"
                )
            elif "route" in lowered or "agent-routing.yaml" in lowered:
                code = "routing_invalid"
                action = "check agent-routing.yaml for an exact supported route and CLI arguments"
            elif "herdr" in lowered or "agent" in lowered:
                code = "worker_runtime_failed"
                action = "check the Herdr CLI, integration status, agent pane and runtime logs"
            else:
                code = "delegation_invalid"
                action = "inspect the reported input, task state or runtime stage and retry"
            # Startup recovery may contain a long, shell-quoted workspace path.
            # Clip only diagnostic evidence, never the exact operator command.
            public_detail = (
                exc.actionable_detail()
                if isinstance(exc, AgentStartupBlocked)
                else detail[:1200]
            )
            raise ToolError(
                f"code={code}; {public_detail}; action={action}"
            ) from exc
    return wrapper



@mcp.tool()
@_public_tool_errors
async def delegate(
    repository: str,
    prompt: str,
    session_id: str | None = None,
) -> dict[str, Any]:
    """Send one prompt to a Peer in Herdr and wait for its captured final response.

    Use a registered repository name. The workspace's default route starts the
    Peer. Pass the returned session_id to continue the same conversation. When
    truncated is true, read the rest with read_response(turn_id, next_offset).
    """
    return await runtime.delegate(
        repository=repository, route=runtime.default_route(), prompt=prompt,
        session_id=session_id,
    )


@mcp.tool()
@_public_tool_errors
async def read_response(turn_id: str, offset: int) -> dict[str, Any]:
    """Read the next page of a truncated delegate response.

    Pass turn_id and next_offset from the previous result. Repeat until
    next_offset is null.
    """
    return runtime.read_response(turn_id, offset)


@mcp.tool()
@_public_tool_errors
async def workspace_info() -> dict[str, Any]:
    """List registered repository names, the default Peer route and Herdr session."""
    route = runtime.default_route()
    return {
        "repositories": sorted(runtime.repos()),
        "default_route": route,
        "agent": runtime.route_details(route)["agent"],
        "herdr_session": runtime.herdr_session or "inherited/default",
        "herdr_socket_env_present": bool(os.environ.get("HERDR_SOCKET_PATH")),
    }


def main():
    mcp.run()

if __name__ == "__main__":
    main()
