"""Unit & integration test suite for the ClickForge Harbor v0.25.0 Coding Task Factory."""

from __future__ import annotations

import json
from pathlib import Path
import tomllib

import pytest
from harbor.models.task.config import TaskConfig

from clickforge.leakage_linter import audit_task_package
from clickforge.models import RepoProfile, TaskArtifactBundle
from clickforge.mutator import generate_ast_mutants, parse_diff_added_lines
from clickforge.variation_planner import plan_orthogonal_tasks


ROOT = Path(__file__).resolve().parent.parent
TASKS_DIR = ROOT / "tasks"


def _dummy_profile(symbols: list[str]) -> RepoProfile:
    return RepoProfile(
        repo_slug="pallets/click",
        repo_url="https://github.com/pallets/click",
        license_id="BSD-3-Clause",
        tag="8.5.1",
        base_commit="cf19179e8e2fd54c601378cec9e0d21bb12b6fb1",
        baseline_passed=2433,
        baseline_skipped=25,
        baseline_failed=0,
        baseline_duration_sec=3.0,
        all_symbols=symbols,
    )


def test_upstream_novelty_gate_rejects_existing_symbols():
    profile = _dummy_profile(["NoSuchCommand", "Command", "Group", "Option"])
    accepted, rejected = plan_orthogonal_tasks(profile, target_count=5)
    assert len(accepted) == 5
    rejected_ids = [r["task_id"] for r in rejected]
    assert "click-did-you-mean-suggestions" in rejected_ids
    # Ensure all 5 accepted tasks cover 5 distinct subsystems
    subsystems = {t["subsystem"] for t in accepted}
    assert len(subsystems) == 5


def test_leakage_linter_catches_spoiled_instruction(tmp_path: Path):
    task_dir = tmp_path / "leaky-task"
    (task_dir / "environment").mkdir(parents=True)
    (task_dir / "solution").mkdir(parents=True)
    (task_dir / "tests").mkdir(parents=True)
    for rel in [
        "task.toml",
        "instruction.md",
        "environment/Dockerfile",
        "solution/solve.sh",
        "tests/test.sh",
        "tests/fail_to_pass.json",
        "tests/pass_to_pass.json",
    ]:
        (task_dir / rel).write_text("placeholder", encoding="utf-8")

    leaky_bundle = TaskArtifactBundle(
        task_id="leaky-task",
        title="Leaky",
        subsystem="Test",
        variation_axis="Test",
        difficulty="easy",
        target_files=["src/click/core.py"],
        novel_symbols=[],
        instruction_md=(
            "# Title\n## Objective\nCheck solve.sh and fail_to_pass.json.\n"
            "## Requirements\nassert result == 42\n## Edge Cases\nNone.\n" + "x" * 260
        ),
        patch_diff="",
        feature_test_code="",
        fail_to_pass=[],
        pass_to_pass=[],
        mutations=[],
    )
    audit = audit_task_package(task_dir, leaky_bundle)
    assert audit.passed is False
    assert any("solve.sh" in e for e in audit.errors)
    assert any("fail_to_pass.json" in e for e in audit.errors)
    assert any("assert" in e for e in audit.errors)


def test_diff_scoped_ast_mutator_discovers_mutants(tmp_path: Path):
    src_file = tmp_path / "sample.py"
    src_file.write_text(
        "def check(a, b):\n"
        "    if a == b and a is not None:\n"
        "        raise ValueError('conflict')\n"
        "    return True\n",
        encoding="utf-8",
    )
    fake_patch = (
        "diff --git a/sample.py b/sample.py\n"
        "--- a/sample.py\n"
        "+++ b/sample.py\n"
        "@@ -1,1 +1,4 @@\n"
        "+def check(a, b):\n"
        "+    if a == b and a is not None:\n"
        "+        raise ValueError('conflict')\n"
        "+    return True\n"
    )
    touched = parse_diff_added_lines(fake_patch)
    assert touched == {"sample.py": {1, 2, 3, 4}}
    mutants = generate_ast_mutants(tmp_path, fake_patch, max_mutants=5)
    assert len(mutants) >= 3
    categories = {m.category for m in mutants}
    assert "raise_suppress" in categories
    assert "compare_flip" in categories or "boolop_flip" in categories


@pytest.mark.parametrize(
    "task_id",
    [
        "click-mutually-exclusive-options",
        "click-command-aliases",
        "click-scoped-envvar-controls",
        "click-structured-table-formatter",
        "click-command-lifecycle-hooks",
    ],
)
def test_packaged_harbor_tasks_conform_to_v025_schema(task_id: str):
    task_dir = TASKS_DIR / task_id
    assert task_dir.is_dir(), f"Missing generated task directory: {task_dir}"

    toml_data = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8"))
    cfg = TaskConfig.model_validate(toml_data)
    assert cfg.schema_version == "1.4"
    assert cfg.verifier.environment_mode.value == "separate"
    assert len(cfg.artifacts) >= 1
    assert toml_data["metadata"]["base_commit"] == "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"

    fail_to_pass = json.loads((task_dir / "tests" / "fail_to_pass.json").read_text())
    pass_to_pass = json.loads((task_dir / "tests" / "pass_to_pass.json").read_text())
    assert len(fail_to_pass) >= 5
    assert len(pass_to_pass) >= 1
    assert (task_dir / "environment" / "Dockerfile").exists()
    assert (task_dir / "tests" / "Dockerfile").exists()
    assert (task_dir / "solution" / "solve.sh").exists()
    assert (task_dir / "solution" / "reference.patch").exists()

    # Verify embedded Python inside tests/test.sh compiles cleanly (prevents heredoc SyntaxError)
    import ast as _ast

    test_sh = (task_dir / "tests" / "test.sh").read_text(encoding="utf-8")
    assert "<<'PYEOF'" in test_sh
    embedded_py = test_sh.split("<<'PYEOF'\n", 1)[1].rsplit("\nPYEOF", 1)[0]
    _ast.parse(embedded_py)
