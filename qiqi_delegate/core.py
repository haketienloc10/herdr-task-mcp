from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any, Iterable

CAPTURE_MAX_RESPONSES = 8
CAPTURE_MAX_RESPONSE_CHARS = 256_000
CAPTURE_LATEST_ACCEPT_RATIO = 0.35
CAPTURE_HOUSEKEEPING_REJECT_RATIO = 0.15
CAPTURE_MIN_SIGNIFICANT_DROP_CHARS = 600
SUPPORTED_HOOK_ADAPTERS = {"claude", "codex"}


def active_capture_filename(adapter: str, repo: Path) -> str:
    if adapter not in SUPPORTED_HOOK_ADAPTERS:
        raise ValueError(f"unsupported adapter: {adapter}")
    key = hashlib.sha256(f"{adapter}\0{repo.resolve()}".encode("utf-8")).hexdigest()
    return f"{key}.json"


def codex_stop_hook_hash(command: str) -> str:
    if not isinstance(command, str) or not command.strip():
        raise ValueError("Codex hook command must not be empty")
    # Mirrors Codex's NormalizedHookIdentity -> TOML -> canonical JSON
    # fingerprint for one Stop command hook with timeout=10 and default
    # async=false. Optional TOML fields with None are omitted before hashing.
    identity = {
        "event_name": "stop",
        "hooks": [
            {
                "async": False,
                "command": command,
                "timeout": 10,
                "type": "command",
            }
        ],
    }
    canonical = json.dumps(
        identity, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return f"sha256:{digest}"


def codex_session_hook_key() -> str:
    # Current Codex hook discovery assigns SessionFlags a synthetic config path
    # and persists per-hook state as <source>:<event>:<group>:<handler>.
    if os.name == "nt":
        source = r"C:\<session-flags>\config.toml"
    else:
        source = "/<session-flags>/config.toml"
    return f"{source}:stop:0:0"


def normalize_hook_payload(
    *,
    adapter: str,
    nonce: str,
    payload: Any,
    captured_at_ns: int | None = None,
) -> dict[str, Any]:
    if adapter not in SUPPORTED_HOOK_ADAPTERS:
        raise ValueError(f"unsupported adapter: {adapter}")
    if not isinstance(payload, dict):
        raise ValueError("hook input must be a JSON object")

    event = payload.get("hook_event_name")
    if not isinstance(event, str):
        raise ValueError("hook payload is missing hook_event_name")
    if adapter == "codex" and event != "Stop":
        raise ValueError("Codex result capture only supports Stop")
    if adapter == "claude" and event not in {"Stop", "StopFailure"}:
        raise ValueError(f"unsupported hook event: {event!r}")

    session_id = payload.get("session_id")
    if not isinstance(session_id, str) or not session_id.strip():
        raise ValueError("hook payload is missing session_id")

    response = payload.get("last_assistant_message")
    if response is not None and not isinstance(response, str):
        raise ValueError("last_assistant_message must be a string or null")

    background_task_count = 0
    if event == "Stop":
        if not isinstance(response, str) or not response.strip():
            raise ValueError("Stop hook is missing the native final assistant message")
        if adapter == "claude":
            raw_background_tasks = payload.get("background_tasks")
            if not isinstance(raw_background_tasks, list):
                state = "capture_error"
                error = (
                    "Claude Stop hook is missing background_tasks; "
                    "upgrade Claude Code to a version that reports background task state"
                )
            else:
                background_task_count = len(raw_background_tasks)
                state = "pending_async" if raw_background_tasks else "settled"
                error = None
        else:
            state = "settled"
            error = None
    else:
        state = "failed"
        error_value = payload.get("error")
        error = (
            error_value
            if isinstance(error_value, str) and error_value
            else "unknown"
        )
        if not response:
            details = payload.get("error_details")
            response = (
                details
                if isinstance(details, str) and details
                else f"Claude turn failed: {error}"
            )

    native_turn_id = payload.get("turn_id")
    if native_turn_id is not None and not isinstance(native_turn_id, str):
        raise ValueError("turn_id must be a string when present")

    cwd = payload.get("cwd")
    if cwd is not None and not isinstance(cwd, str):
        raise ValueError("cwd must be a string when present")

    return {
        "version": 1,
        "adapter": adapter,
        "nonce": nonce,
        "hook_event": event,
        "state": state,
        "session_id": session_id,
        "native_turn_id": native_turn_id,
        "agent_response": response,
        "error": error,
        "cwd": cwd,
        "background_task_count": background_task_count,
        "captured_at_ns": (
            captured_at_ns if captured_at_ns is not None else time.time_ns()
        ),
    }


def load_capture_events(sink_dir: Path, nonce: str) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    if not sink_dir.is_dir():
        return events
    for path in sorted(sink_dir.glob("event-*.json")):
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(raw, dict) or raw.get("nonce") != nonce:
            continue
        events.append(raw)
    return events


def select_capture_events(
    events: Iterable[dict[str, Any]],
    *,
    adapter: str,
    session_id: str,
) -> list[dict[str, Any]]:
    matching = [
        event
        for event in events
        if event.get("version") == 1
        and event.get("adapter") == adapter
        and event.get("session_id") == session_id
        and event.get("state") in {"pending_async", "settled", "failed", "capture_error"}
        and isinstance(event.get("agent_response"), str)
        and event.get("agent_response")
    ]
    if not matching:
        raise RuntimeError(
            "native result hook produced no valid response capture for the Herdr session"
        )
    matching.sort(key=lambda item: int(item.get("captured_at_ns") or 0))
    if len(matching) > CAPTURE_MAX_RESPONSES:
        raise RuntimeError(
            "native result capture overflow: "
            f"{len(matching)} responses exceeds limit {CAPTURE_MAX_RESPONSES}"
        )
    total_response_chars = sum(len(str(item["agent_response"])) for item in matching)
    if total_response_chars > CAPTURE_MAX_RESPONSE_CHARS:
        raise RuntimeError(
            "native result capture overflow: "
            f"{total_response_chars} response characters exceeds limit "
            f"{CAPTURE_MAX_RESPONSE_CHARS}"
        )
    return matching


def select_capture_event(
    events: Iterable[dict[str, Any]],
    *,
    adapter: str,
    session_id: str,
) -> dict[str, Any]:
    return select_capture_events(
        events,
        adapter=adapter,
        session_id=session_id,
    )[-1]


def _capture_response_length(event: dict[str, Any]) -> int:
    return len(str(event["agent_response"]).strip())


def resolve_capture_events(
    events: Iterable[dict[str, Any]],
    *,
    adapter: str,
    session_id: str,
) -> dict[str, Any]:
    matching = select_capture_events(
        events,
        adapter=adapter,
        session_id=session_id,
    )
    latest = matching[-1]
    state = latest.get("state")
    if state in {"failed", "capture_error", "pending_async"}:
        return dict(latest)

    stops = [
        event
        for event in matching
        if event.get("hook_event") == "Stop"
        and event.get("state") in {"pending_async", "settled"}
    ]
    if len(stops) <= 1:
        return dict(latest)

    distinct_responses: list[str] = []
    for event in stops:
        response = str(event["agent_response"])
        if response not in distinct_responses:
            distinct_responses.append(response)
    if len(distinct_responses) == 1:
        return dict(latest)

    max_length = max(_capture_response_length(event) for event in stops)
    latest_length = _capture_response_length(stops[-1])

    if latest_length >= max_length * CAPTURE_LATEST_ACCEPT_RATIO:
        return dict(stops[-1])

    drop = max_length - latest_length
    if (
        latest_length <= max_length * CAPTURE_HOUSEKEEPING_REJECT_RATIO
        and drop >= CAPTURE_MIN_SIGNIFICANT_DROP_CHARS
    ):
        substantial = [
            event
            for event in stops
            if _capture_response_length(event)
            >= max_length * CAPTURE_LATEST_ACCEPT_RATIO
        ]
        selected = dict(substantial[-1])
        selected["capture_source_state"] = selected.get("state")
        selected["state"] = "settled"
        return selected

    return {
        "version": 1,
        "adapter": adapter,
        "session_id": session_id,
        "native_turn_id": latest.get("native_turn_id"),
        "state": "capture_ambiguous",
        "agent_response": None,
        "candidate_count": len(distinct_responses),
        "capture_events": stops,
        "captured_at_ns": latest.get("captured_at_ns"),
    }



