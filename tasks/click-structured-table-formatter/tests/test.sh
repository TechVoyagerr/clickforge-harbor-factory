#!/bin/bash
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
