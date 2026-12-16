"""Operator-only maintenance commands. Never exposed through the QiQi MCP server."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

from qiqi_delegate.runtime import (
    DelegateRuntime,
)


def _validated_runtime(
    workspace: Path, repository: str, *, allow_legacy_claim: bool = False,
) -> DelegateRuntime:
    if not repository or not repository.strip():
        raise ValueError("repository must be a registered non-empty name")
    if not workspace.is_dir():
        raise ValueError(f"workspace directory does not exist: {workspace}")
    runtime = DelegateRuntime(workspace)
    registered = runtime.repos()
    if repository not in registered:
        if not allow_legacy_claim:
            raise ValueError(f"unregistered repository: {repository!r}")
        # Only permit old names for exact, unmapped claims retained during
        # an upgrade. Do not turn this into arbitrary CLI repo targeting.
        with runtime._connect() as db:
            legacy = db.execute(
                "SELECT 1 FROM write_claims "
                "WHERE repository=? AND repository_root IS NULL",
                (repository,),
            ).fetchone()
        if legacy is None:
            raise ValueError(f"unregistered repository: {repository!r}")
    return runtime


def _claim_lookup(
    runtime: DelegateRuntime, *, repository: str | None,
    claim_repository: str | None,
) -> tuple[list[Any], str]:
    """Find a claim by current root alias OR its immutable SQLite row identity.

    The latter is for worker recovery after repos.yaml has been remapped.
    Never resolve --claim-repository through the mutable registry.
    """
    if (repository is None) == (claim_repository is None):
        raise ValueError("supply exactly one of repository or claim_repository")
    if claim_repository is not None:
        if not isinstance(claim_repository, str) or not claim_repository.strip():
            raise ValueError("claim_repository must be a non-empty persisted claim key")
        if not runtime.root.is_dir():
            raise ValueError("workspace directory missing")
        with runtime._connect() as db:
            rows = db.execute(
                "SELECT repository, repository_root, claim_id, created_at_ns "
                "FROM write_claims WHERE repository=?",
                (claim_repository,),
            ).fetchall()
        return rows, claim_repository
    assert repository is not None
    _validated_runtime(runtime.root, repository, allow_legacy_claim=True)
    roots = runtime.repos()
    canonical = str(roots[repository]) if repository in roots else None
    with runtime._connect() as db:
        rows = db.execute(
            "SELECT repository, repository_root, claim_id, created_at_ns "
            "FROM write_claims WHERE repository_root = ? "
            "OR (repository = ? AND repository_root IS NULL) "
            "ORDER BY repository_root IS NULL ASC",
            (canonical, repository),
        ).fetchall()
    return rows, repository


def show_claim(
    *, workspace: Path, repository: str | None = None,
    claim_repository: str | None = None,
) -> dict[str, Any]:
    """Read a claim by root alias or exact persisted claim row key."""
    if not workspace.is_dir():
        raise ValueError("workspace directory missing")
    runtime = DelegateRuntime(workspace)
    rows, selector = _claim_lookup(
        runtime, repository=repository, claim_repository=claim_repository,
    )
    row = rows[0] if rows else None
    return {
        "repository": selector,
        "claim_repository": row["repository"] if row else None,
        "repository_root": row["repository_root"] if row else None,
        "claim_id": row["claim_id"] if row else None,
        "created_at_ns": row["created_at_ns"] if row else None,
    }


def release_stale_claim(
    *,
    workspace: Path,
    repository: str | None = None,
    claim_repository: str | None = None,
    claim_id: str,
    worker_termination_confirmed: bool,
) -> dict[str, Any]:
    """Delete exactly ONE persisted row after explicit worker-exit confirmation.

    --claim-repository selects the immutable SQLite primary key, even if the
    original alias was removed or reassigned in repos.yaml. The exact claim ID
    is mandatory; this never searches by claim_id alone or releases a wildcard.
    """
    if worker_termination_confirmed is not True:
        raise ValueError(
            "refusing to release claim: first verify the Herdr worker has stopped "
            "and pass --worker-termination-confirmed"
        )
    if not isinstance(claim_id, str) or not claim_id.strip():
        raise ValueError("claim_id must be an exact non-empty value")
    if not workspace.is_dir():
        raise ValueError("workspace directory missing")
    runtime = DelegateRuntime(workspace)
    # Legacy --repository continues to resolve CURRENT aliases against the
    # stable root. --claim-repository intentionally bypasses mutable aliases.
    rows, selector = _claim_lookup(
        runtime, repository=repository, claim_repository=claim_repository,
    )
    if not rows:
        raise RuntimeError(f"no write claim exists for repository {selector!r}")
    # Validate the exact saved identity again UNDER the write transaction.
    with runtime._connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if claim_repository is not None:
            current = db.execute(
                "SELECT repository, repository_root, claim_id "
                "FROM write_claims WHERE repository=?",
                (claim_repository,),
            ).fetchall()
        else:
            assert repository is not None
            roots = runtime.repos()
            canonical = str(roots[repository]) if repository in roots else None
            current = db.execute(
                "SELECT repository, repository_root, claim_id "
                "FROM write_claims WHERE repository_root = ? OR "
                "(repository = ? AND repository_root IS NULL)",
                (canonical, repository),
            ).fetchall()
        matches = [row for row in current if row["claim_id"] == claim_id]
        if len(matches) != 1:
            raise RuntimeError(
                f"claim_id mismatch for repository {selector!r}; "
                "refusing to release a different writer"
            )
        holder = matches[0]
        # A mutable alias may have been remapped between the first lookup
        # and BEGIN IMMEDIATE. Never release a *different* root's claim,
        # especially when an worker claim_id is shared by all roots.
        identities = {(row["repository"], row["repository_root"]) for row in rows}
        if (holder["repository"], holder["repository_root"]) not in identities:
            raise RuntimeError("claim mapping changed during recovery")
        db.execute("""
            CREATE TABLE IF NOT EXISTS write_claim_recovery_audit (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repository TEXT NOT NULL,
                claim_id TEXT NOT NULL,
                worker_termination_confirmed INTEGER NOT NULL CHECK (worker_termination_confirmed = 1),
                released_at_ns INTEGER NOT NULL
            )
        """)
        released = db.execute(
            "DELETE FROM write_claims WHERE repository = ? AND claim_id = ? "
            "AND repository_root IS ?",
            (holder["repository"], claim_id, holder["repository_root"]),
        )
        if released.rowcount != 1:
            raise RuntimeError("write claim changed during recovery")
        db.execute(
            "INSERT INTO write_claim_recovery_audit "
            "(repository, claim_id, worker_termination_confirmed, released_at_ns) "
            "VALUES (?, ?, 1, ?)",
            (holder["repository"], claim_id, time.time_ns()),
        )
    return {"repository": selector, "claim_id": claim_id, "released": True}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Operator-only QiQi maintenance; not an MCP tool",
    )
    actions = parser.add_subparsers(dest="action", required=True)

    show = actions.add_parser("show-claim", help="Inspect a repository write claim")
    show.add_argument("--workspace", required=True, type=Path)
    show_selector = show.add_mutually_exclusive_group(required=True)
    show_selector.add_argument("--repository", help="Current registered root alias")
    show_selector.add_argument(
        "--claim-repository",
        help="Exact persisted claim repository key, independent of repos.yaml",
    )

    release = actions.add_parser(
        "release-claim",
        help="Release an exact stale claim only after confirming worker termination",
    )
    release.add_argument("--workspace", required=True, type=Path)
    release_selector = release.add_mutually_exclusive_group(required=True)
    release_selector.add_argument("--repository", help="Current root alias")
    release_selector.add_argument(
        "--claim-repository",
        help="Exact persisted claim key; use for blocked worker recovery",
    )
    release.add_argument("--claim-id", required=True)
    release.add_argument(
        "--worker-termination-confirmed", action="store_true",
        help="I verified that the old Herdr worker is no longer running",
    )

    args = parser.parse_args(argv)
    try:
        if args.action == "show-claim":
            output = show_claim(
                workspace=args.workspace, repository=args.repository,
                claim_repository=args.claim_repository,
            )
        else:
            output = release_stale_claim(
                workspace=args.workspace,
                repository=args.repository,
                claim_repository=args.claim_repository,
                claim_id=args.claim_id,
                worker_termination_confirmed=args.worker_termination_confirmed,
            )
    except (ValueError, RuntimeError, OSError) as exc:
        print(f"qiqi maintenance error: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(output, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
