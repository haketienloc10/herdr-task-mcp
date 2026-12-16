"""Safe operator-only recovery of stale write claims."""
from __future__ import annotations

import json
import subprocess
import sys

import pytest

from qiqi_delegate.maintenance import release_stale_claim, show_claim
from qiqi_delegate.runtime import DelegateRuntime


def setup_workspace(tmp_path):
    for name in ("backend", "frontend"):
        repo = tmp_path / name
        repo.mkdir()
        subprocess.run(
            ["git", "-C", str(repo), "init", "-q"], check=True,
            capture_output=True, text=True,
        )
    (tmp_path / "repos.yaml").write_text(
        "repositories:\n"
        "  - name: backend\n"
        "    path: backend\n"
        "  - name: frontend\n"
        "    path: frontend\n"
    )
    return DelegateRuntime(tmp_path)


def test_operator_recovery_requires_termination_and_exact_pair(tmp_path):
    runtime = setup_workspace(tmp_path)
    runtime._claim("backend", "turn:blocked")
    runtime._claim("frontend", "turn:other")

    assert show_claim(workspace=tmp_path, repository="backend")["claim_id"] == "turn:blocked"
    with pytest.raises(ValueError, match="worker has stopped"):
        release_stale_claim(
            workspace=tmp_path, repository="backend",
            claim_id="turn:blocked", worker_termination_confirmed=False,
        )
    with pytest.raises(RuntimeError, match="claim_id mismatch"):
        release_stale_claim(
            workspace=tmp_path, repository="backend",
            claim_id="turn:different", worker_termination_confirmed=True,
        )
    with pytest.raises(ValueError, match="unregistered repository"):
        release_stale_claim(
            workspace=tmp_path, repository="unknown",
            claim_id="turn:blocked", worker_termination_confirmed=True,
        )

    with runtime._connect() as db:
        assert db.execute("SELECT COUNT(*) FROM write_claims").fetchone()[0] == 2

    result = release_stale_claim(
        workspace=tmp_path, repository="backend",
        claim_id="turn:blocked", worker_termination_confirmed=True,
    )
    assert result == {
        "repository": "backend", "claim_id": "turn:blocked", "released": True,
    }
    assert show_claim(workspace=tmp_path, repository="backend")["claim_id"] is None
    assert show_claim(workspace=tmp_path, repository="frontend")["claim_id"] == "turn:other"
    with runtime._connect() as db:
        rows = db.execute(
            "SELECT repository, claim_id, worker_termination_confirmed "
            "FROM write_claim_recovery_audit"
        ).fetchall()
        assert len(rows) == 1
        assert tuple(rows[0]) == ("backend", "turn:blocked", 1)

    with pytest.raises(RuntimeError, match="no write claim"):
        release_stale_claim(
            workspace=tmp_path, repository="backend",
            claim_id="turn:blocked", worker_termination_confirmed=True,
        )
    runtime._claim("backend", "turn:new-worker")
    with pytest.raises(RuntimeError, match="claim_id mismatch"):
        release_stale_claim(
            workspace=tmp_path, repository="backend",
            claim_id="turn:blocked", worker_termination_confirmed=True,
        )
    assert show_claim(workspace=tmp_path, repository="backend")["claim_id"] == "turn:new-worker"


def test_maintenance_cli_guard_and_exact_release(tmp_path):
    runtime = setup_workspace(tmp_path)
    runtime._claim("backend", "turn:blocked")
    base = [
        sys.executable, "-m", "qiqi_delegate.maintenance",
        "release-claim", "--workspace", str(tmp_path),
        "--repository", "backend", "--claim-id", "turn:blocked",
    ]
    denied = subprocess.run(base, capture_output=True, text=True)
    assert denied.returncode == 1
    assert "worker has stopped" in denied.stderr
    with runtime._connect() as db:
        assert db.execute(
            "SELECT claim_id FROM write_claims WHERE repository='backend'"
        ).fetchone()[0] == "turn:blocked"

    shown = subprocess.run(
        [
            sys.executable, "-m", "qiqi_delegate.maintenance", "show-claim",
            "--workspace", str(tmp_path), "--repository", "backend",
        ],
        capture_output=True, text=True,
    )
    assert shown.returncode == 0, shown.stderr
    assert json.loads(shown.stdout)["claim_id"] == "turn:blocked"

    released = subprocess.run(
        [*base, "--worker-termination-confirmed"],
        capture_output=True, text=True,
    )
    assert released.returncode == 0, released.stderr
    assert json.loads(released.stdout)["released"] is True

    runtime._claim("backend", "turn:next")
    with pytest.raises(RuntimeError, match="busy"):
        runtime._claim("backend", "turn:conflict")
    assert show_claim(workspace=tmp_path, repository="backend")["claim_id"] == "turn:next"


def test_renaming_registry_entry_cannot_bypass_canonical_claim(tmp_path):
    runtime = setup_workspace(tmp_path)
    runtime._claim("backend", "turn:old-worker")
    (tmp_path / "repos.yaml").write_text(
        "repositories:\n"
        "  - name: renamed\n    path: backend\n"
        "  - name: frontend\n    path: frontend\n"
    )
    renamed = DelegateRuntime(tmp_path)
    with pytest.raises(RuntimeError, match="busy"):
        renamed._claim("renamed", "turn:new-worker")
    with renamed._connect() as db:
        rows = db.execute(
            "SELECT repository, repository_root FROM write_claims"
        ).fetchall()
        assert len(rows) == 1
        assert rows[0]["repository"] == "backend"
        assert rows[0]["repository_root"] == str((tmp_path / "backend").resolve())

    # The currently registered alias can inspect/release the old holder only
    # by matching the same canonical root and exact original claim ID.
    assert show_claim(
        workspace=tmp_path, repository="renamed"
    )["claim_id"] == "turn:old-worker"
    with pytest.raises(RuntimeError, match="claim_id mismatch"):
        release_stale_claim(
            workspace=tmp_path, repository="renamed",
            claim_id="turn:not-old", worker_termination_confirmed=True,
        )
    release_stale_claim(
        workspace=tmp_path, repository="renamed",
        claim_id="turn:old-worker", worker_termination_confirmed=True,
    )
    renamed._claim("renamed", "turn:new-worker")
    with renamed._connect() as db:
        assert db.execute("SELECT COUNT(*) FROM write_claims").fetchone()[0] == 1
        assert db.execute(
            "SELECT repository FROM write_claims"
        ).fetchone()[0] == "renamed"


def test_unmapped_legacy_claim_blocks_writes_until_exact_manual_recovery(tmp_path):
    runtime = setup_workspace(tmp_path)
    # Model an active claim from the previous version, whose repository root
    # was never recorded. A name may have changed since this row was written.
    with runtime._connect() as db:
        db.execute("DROP TABLE write_claims")
        db.execute(
            "CREATE TABLE write_claims (repository TEXT PRIMARY KEY, "
            "claim_id TEXT NOT NULL, created_at_ns INTEGER NOT NULL)"
        )
        db.execute(
            "INSERT INTO write_claims VALUES ('backend', 'turn:legacy', 1)"
        )
    (tmp_path / "repos.yaml").write_text(
        "repositories:\n"
        "  - name: renamed\n    path: backend\n"
        "  - name: frontend\n    path: frontend\n"
    )
    migrated = DelegateRuntime(tmp_path)
    with migrated._connect() as db:
        row = db.execute(
            "SELECT repository_root FROM write_claims "
            "WHERE repository = 'backend'"
        ).fetchone()
        assert row[0] is None

    with pytest.raises(RuntimeError, match="unmapped legacy write claim"):
        migrated._claim("renamed", "turn:new")
    # Even unrelated repositories are held during ambiguous legacy state.
    with pytest.raises(RuntimeError, match="unmapped legacy write claim"):
        migrated._claim("frontend", "turn:other")
    assert show_claim(
        workspace=tmp_path, repository="backend"
    )["claim_id"] == "turn:legacy"
    release_stale_claim(
        workspace=tmp_path, repository="backend",
        claim_id="turn:legacy", worker_termination_confirmed=True,
    )
    migrated._claim("renamed", "turn:new")
    with migrated._connect() as db:
        assert db.execute("SELECT COUNT(*) FROM write_claims").fetchone()[0] == 1




def test_exact_claim_repository_recovers_removed_alias_without_guessing(tmp_path):
    runtime = setup_workspace(tmp_path)
    runtime._claim("backend", "turn:old")
    runtime._claim("frontend", "turn:old")
    (tmp_path / "repos.yaml").write_text(
        "repositories:\n"
        "  - name: renamed_backend\n    path: backend\n"
        "  - name: renamed_frontend\n    path: frontend\n",
        encoding="utf-8",
    )
    assert show_claim(
        workspace=tmp_path, claim_repository="backend",
    )["claim_id"] == "turn:old"
    with pytest.raises(ValueError, match="unregistered"):
        show_claim(workspace=tmp_path, repository="backend")
    with pytest.raises(ValueError, match="exactly one"):
        show_claim(workspace=tmp_path, repository="renamed_backend",
                   claim_repository="backend")
    with pytest.raises(ValueError, match="worker has stopped"):
        release_stale_claim(
            workspace=tmp_path, claim_repository="backend",
            claim_id="turn:old", worker_termination_confirmed=False,
        )
    with pytest.raises(RuntimeError, match="mismatch"):
        release_stale_claim(
            workspace=tmp_path, claim_repository="backend",
            claim_id="turn:different", worker_termination_confirmed=True,
        )
    with pytest.raises(RuntimeError, match="no write claim"):
        release_stale_claim(
            workspace=tmp_path, claim_repository="unknown",
            claim_id="turn:old", worker_termination_confirmed=True,
        )
    assert release_stale_claim(
        workspace=tmp_path, claim_repository="backend",
        claim_id="turn:old", worker_termination_confirmed=True,
    )["released"]
    with runtime._connect() as db:
        rows = db.execute("SELECT repository, claim_id FROM write_claims").fetchall()
        assert [(x["repository"], x["claim_id"]) for x in rows] == [
            ("frontend", "turn:old"),
        ]
    assert release_stale_claim(
        workspace=tmp_path, claim_repository="frontend",
        claim_id="turn:old", worker_termination_confirmed=True,
    )["released"]


def test_original_root_claim_cannot_release_reassigned_alias(tmp_path):
    runtime = setup_workspace(tmp_path)
    runtime._claim("backend", "turn:original")
    (tmp_path / "repos.yaml").write_text(
        "repositories:\n"
        "  - name: moved\n    path: backend\n"
        "  - name: backend\n    path: frontend\n",
        encoding="utf-8",
    )
    with pytest.raises(RuntimeError, match="no write claim"):
        release_stale_claim(
            workspace=tmp_path, repository="backend",
            claim_id="turn:original", worker_termination_confirmed=True,
        )
    assert release_stale_claim(
        workspace=tmp_path, claim_repository="backend",
        claim_id="turn:original", worker_termination_confirmed=True,
    )["released"]
