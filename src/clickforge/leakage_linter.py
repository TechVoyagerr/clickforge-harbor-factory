"""Stage 4: Anti-Leakage Spec Linter & Official Harbor v0.25.x Static Validator."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

from .models import LeakageAuditResult, TaskArtifactBundle


FORBIDDEN_LEAKAGE_PATTERNS = [
    (r"fail_to_pass\.json", "References internal test manifest fail_to_pass.json"),
    (r"pass_to_pass\.json", "References internal test manifest pass_to_pass.json"),
    (r"solve\.sh", "References oracle script solve.sh"),
    (r"/logs/verifier", "References Harbor verifier reward path"),
    (r"diff --git", "Leaks raw git diff patch inside instruction.md"),
    (r"tests/test_feature\.py", "Leaks hidden feature test file path"),
    (r"assert\s+.*==", "Leaks raw test assertions inside instruction.md"),
]

REQUIRED_SPEC_SECTIONS = [
    "## Objective",
    "## Requirements",
    "## Edge Cases",
]


def audit_task_package(task_dir: Path, bundle: TaskArtifactBundle) -> LeakageAuditResult:
    """Run static anti-leakage checks + official Harbor v0.25.x `harbor lint`."""
    errors: list[str] = []
    warnings: list[str] = []
    checks = 0

    instruction = bundle.instruction_md

    # 1. Non-empty and substantial instruction check
    checks += 1
    if len(instruction.strip()) < 300:
        errors.append("instruction.md is too short (<300 chars) to be unambiguous.")

    # 2. Required specification headings
    for heading in REQUIRED_SPEC_SECTIONS:
        checks += 1
        if heading not in instruction:
            errors.append(f"instruction.md missing required section '{heading}'.")

    # 3. Forbidden solution/verifier leakage patterns
    for pattern, reason in FORBIDDEN_LEAKAGE_PATTERNS:
        checks += 1
        if re.search(pattern, instruction):
            errors.append(f"Spec leakage detected: {reason}")

    # 4. Required Harbor v0.25.x directory layout
    required_paths = [
        task_dir / "task.toml",
        task_dir / "instruction.md",
        task_dir / "environment" / "Dockerfile",
        task_dir / "solution" / "solve.sh",
        task_dir / "tests" / "test.sh",
        task_dir / "tests" / "fail_to_pass.json",
        task_dir / "tests" / "pass_to_pass.json",
    ]
    for path in required_paths:
        checks += 1
        if not path.exists():
            errors.append(f"Missing required Harbor file: {path.name}")

    # 5. Official Harbor v0.25.x CLI lint check
    checks += 1
    harbor_bin = shutil.which("harbor")
    if not harbor_bin:
        candidate = Path(sys.executable).parent / "harbor"
        if candidate.exists():
            harbor_bin = str(candidate)

    harbor_lint_passed = False
    harbor_lint_output = ""
    if harbor_bin:
        proc = subprocess.run(
            [harbor_bin, "lint", str(task_dir)],
            capture_output=True,
            text=True,
        )
        harbor_lint_output = (proc.stdout + "\n" + proc.stderr).strip()
        harbor_lint_passed = proc.returncode == 0
        if not harbor_lint_passed:
            errors.append(f"harbor lint failed: {harbor_lint_output}")
    else:
        warnings.append("harbor CLI not found on PATH; skipped external harbor lint.")

    return LeakageAuditResult(
        passed=len(errors) == 0,
        checks_run=checks,
        warnings=warnings,
        errors=errors,
        harbor_lint_passed=harbor_lint_passed,
        harbor_lint_output=harbor_lint_output or "OK (0 errors, 0 warnings)",
    )
