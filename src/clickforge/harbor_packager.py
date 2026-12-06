"""Stage 5: Harbor v0.25.x Standardized Task Packager."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import tomli_w

from .models import RepoProfile, TaskArtifactBundle


def build_task_toml(bundle: TaskArtifactBundle, profile: RepoProfile) -> str:
    """Render a Harbor v0.25.0 (schema_version 1.4) compliant task.toml."""
    config = {
        "schema_version": "1.4",
        "artifacts": [
            {
                "source": "/app/src",
                "exclude": ["**/__pycache__", "**/*.pyc"],
            }
        ],
        "metadata": {
            "task_id": bundle.task_id,
            "title": bundle.title,
            "repository": profile.repo_slug,
            "repo_url": profile.repo_url,
            "base_commit": profile.base_commit,
            "release_tag": profile.tag,
            "license": profile.license_id,
            "subsystem": bundle.subsystem,
            "variation_axis": bundle.variation_axis,
            "difficulty": bundle.difficulty,
            "category": "feature-development",
            "tags": [
                "python",
                "click",
                "feature-development",
                bundle.subsystem.lower().replace(" ", "-"),
            ],
            "author_name": "TechVoyager (ClickForge Factory)",
            "author_email": "adk0110112@gmail.com",
            "generated_by": "clickforge==1.0.0",
        },
        "verifier": {
            "timeout_sec": 300.0,
            "environment_mode": "separate",
            "collect": [],
            "env": {},
        },
        "agent": {
            "timeout_sec": 600.0,
        },
        "environment": {
            "network_mode": "public",
            "build_timeout_sec": 600.0,
            "cpus": 2,
            "memory_mb": 4096,
            "storage_mb": 10240,
            "os": "linux",
            "mcp_servers": [],
            "env": {
                "PYTHONUNBUFFERED": "1",
                "PYTHONDONTWRITEBYTECODE": "1",
            },
        },
        "solution": {
            "env": {},
        },
    }
    return tomli_w.dumps(config)


def build_dockerfile(profile: RepoProfile) -> str:
    """Generate a reproducible Dockerfile pinned to the exact 40-char base_commit."""
    return f"""FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \\
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \\
        git \\
        patch \\
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

RUN git clone {profile.repo_url}.git /app \\
    && git checkout {profile.base_commit}

RUN pip install --no-cache-dir -e . pytest==9.2.0

CMD ["bash"]
"""


def build_solve_sh() -> str:
    """Generate Harbor oracle solution/solve.sh that applies reference.patch cleanly."""
    return """#!/bin/bash
set -euo pipefail

cd /app
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
git apply --whitespace=nowarn "${SCRIPT_DIR}/reference.patch"
pip install --no-cache-dir --no-deps -e . >/dev/null 2>&1 || true
"""


def build_test_sh() -> str:
    """Generate Harbor tests/test.sh implementing the exact Innodata reward matrix.

    Reward rules (per Innodata AI Hackathon Specification):
    - If ANY regression test in pass_to_pass fails -> reward = 0.0
    - Else if ALL feature tests in fail_to_pass pass -> reward = 1.0
    - Else -> reward = passing_feature_tests / total_feature_tests
    """
    return r"""#!/bin/bash
set -uo pipefail

mkdir -p /logs/verifier
cd /app

TESTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

python3 - "${TESTS_DIR}" <<'PYEOF'
import json
import os
import subprocess
import sys
from pathlib import Path

tests_dir = Path(sys.argv[1])
fail_to_pass = json.loads((tests_dir / "fail_to_pass.json").read_text())
pass_to_pass = json.loads((tests_dir / "pass_to_pass.json").read_text())

env = os.environ.copy()
env["PYTHONPATH"] = "/app/src"

# 1. Run regression tests (pass_to_pass)
reg_cmd = [sys.executable, "-m", "pytest", "-q", "--tb=short", *pass_to_pass]
reg_proc = subprocess.run(reg_cmd, cwd="/app", env=env, capture_output=True, text=True)
print("=== REGRESSION TESTS (pass_to_pass) ===")
print(reg_proc.stdout)
if reg_proc.stderr:
    print(reg_proc.stderr, file=sys.stderr)

if reg_proc.returncode != 0:
    Path("/logs/verifier/reward.txt").write_text("0.0\n")
    print("REWARD: 0.0 (regression failure)")
    sys.exit(0)

# 2. Run new feature tests individually to compute exact fractional/binary reward
feature_file = tests_dir / "test_feature.py"
passed = 0
total = len(fail_to_pass)
print("=== FEATURE TESTS (fail_to_pass) ===")
for node_id in fail_to_pass:
    target = f"{feature_file}::{node_id.split('::', 1)[1]}" if "::" in node_id else str(feature_file)
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--tb=short", target],
        cwd="/app",
        env=env,
        capture_output=True,
        text=True,
    )
    status = "PASS" if proc.returncode == 0 else "FAIL"
    print(f"  [{status}] {node_id}")
    if proc.returncode == 0:
        passed += 1

reward = 1.0 if (total > 0 and passed == total) else (round(passed / total, 4) if total else 0.0)
Path("/logs/verifier/reward.txt").write_text(f"{reward}\n")
print(f"REWARD: {reward} ({passed}/{total} feature tests passed)")
PYEOF
"""


def package_harbor_task(
    output_root: Path,
    bundle: TaskArtifactBundle,
    profile: RepoProfile,
) -> Path:
    """Write a complete Harbor v0.25.x task package directory."""
    task_dir = output_root / bundle.task_id
    env_dir = task_dir / "environment"
    sol_dir = task_dir / "solution"
    tests_dir = task_dir / "tests"

    for d in (task_dir, env_dir, sol_dir, tests_dir):
        d.mkdir(parents=True, exist_ok=True)

    (task_dir / "task.toml").write_text(build_task_toml(bundle, profile), encoding="utf-8")
    (task_dir / "instruction.md").write_text(bundle.instruction_md.strip() + "\n", encoding="utf-8")
    (env_dir / "Dockerfile").write_text(build_dockerfile(profile), encoding="utf-8")

    (sol_dir / "reference.patch").write_text(bundle.patch_diff, encoding="utf-8")
    solve_path = sol_dir / "solve.sh"
    solve_path.write_text(build_solve_sh(), encoding="utf-8")
    _make_executable(solve_path)

    (tests_dir / "Dockerfile").write_text(
        f"""FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \\
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \\
        git \\
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

RUN git clone {profile.repo_url}.git /app \\
    && git checkout {profile.base_commit}

RUN pip install --no-cache-dir -e . pytest==9.2.0

COPY . /tests/
""",
        encoding="utf-8",
    )
    (tests_dir / "test_feature.py").write_text(bundle.feature_test_code, encoding="utf-8")
    (tests_dir / "fail_to_pass.json").write_text(
        json.dumps(bundle.fail_to_pass, indent=2) + "\n", encoding="utf-8"
    )
    (tests_dir / "pass_to_pass.json").write_text(
        json.dumps(bundle.pass_to_pass, indent=2) + "\n", encoding="utf-8"
    )
    test_sh_path = tests_dir / "test.sh"
    test_sh_path.write_text(build_test_sh(), encoding="utf-8")
    _make_executable(test_sh_path)

    return task_dir


def _make_executable(path: Path) -> None:
    mode = os.stat(path).st_mode
    os.chmod(path, mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
