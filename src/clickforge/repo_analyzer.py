"""Stage 1: Repository Analyzer & AST Subsystem Discovery for pallets/click."""

from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from .models import ModuleProfile, RepoProfile


def ensure_repo_checkout(repo_url: str, dest_dir: Path, ref: str) -> tuple[Path, str]:
    """Clone repository if absent and checkout the requested stable ref/commit."""
    dest_dir.parent.mkdir(parents=True, exist_ok=True)
    if not (dest_dir / ".git").exists():
        subprocess.run(
            ["git", "clone", "--quiet", repo_url, str(dest_dir)],
            check=True,
        )
    subprocess.run(
        ["git", "-c", "advice.detachedHead=false", "checkout", "--quiet", ref],
        cwd=dest_dir,
        check=True,
    )
    commit_sha = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=dest_dir, text=True
    ).strip()
    if len(commit_sha) != 40:
        raise RuntimeError(f"Expected 40-char commit hash, got: {commit_sha}")
    return dest_dir, commit_sha


def parse_ast_modules(repo_dir: Path) -> tuple[list[ModuleProfile], list[str]]:
    """Build an AST symbol and subsystem map of src/click/*.py without external vector DBs."""
    src_root = repo_dir / "src" / "click"
    modules: list[ModuleProfile] = []
    symbols: set[str] = set()

    for py_file in sorted(src_root.glob("*.py")):
        source = py_file.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(py_file))
        classes: list[str] = []
        functions: list[str] = []
        methods: dict[str, list[str]] = {}

        for node in tree.body:
            if isinstance(node, ast.ClassDef):
                classes.append(node.name)
                symbols.add(node.name)
                cls_methods: list[str] = []
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        cls_methods.append(item.name)
                        symbols.add(f"{node.name}.{item.name}")
                        for arg in (
                            item.args.args
                            + item.args.kwonlyargs
                            + item.args.posonlyargs
                        ):
                            symbols.add(f"{node.name}.{item.name}:{arg.arg}")
                methods[node.name] = cls_methods
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                functions.append(node.name)
                symbols.add(node.name)

        modules.append(
            ModuleProfile(
                path=str(py_file.relative_to(repo_dir)),
                classes=classes,
                functions=functions,
                methods=methods,
                line_count=len(source.splitlines()),
            )
        )

    return modules, sorted(symbols)


def run_baseline_pytest(repo_dir: Path, python_exe: str | None = None) -> tuple[int, int, int, float]:
    """Run Click's baseline test suite and verify zero failures at base_commit."""
    py = python_exe or sys.executable
    env = os.environ.copy()
    env["PYTHONPATH"] = str(repo_dir / "src")
    start = time.perf_counter()
    proc = subprocess.run(
        [py, "-m", "pytest", "-q", "--tb=no"],
        cwd=repo_dir,
        env=env,
        capture_output=True,
        text=True,
    )
    elapsed = round(time.perf_counter() - start, 2)
    summary = proc.stdout + "\n" + proc.stderr
    passed = _extract_count(summary, "passed")
    skipped = _extract_count(summary, "skipped")
    failed = _extract_count(summary, "failed") + _extract_count(summary, "error")
    if proc.returncode != 0 or failed > 0:
        raise RuntimeError(
            f"Baseline pytest failed at base_commit (rc={proc.returncode}):\n{summary[-800:]}"
        )
    return passed, skipped, failed, elapsed


def _extract_count(text: str, label: str) -> int:
    m = re.search(rf"(\d+)\s+{label}", text)
    return int(m.group(1)) if m else 0


def analyze_repository(
    repo_dir: Path,
    repo_slug: str = "pallets/click",
    repo_url: str = "https://github.com/pallets/click",
    ref: str = "8.5.1",
    python_exe: str | None = None,
) -> RepoProfile:
    """Perform full baseline verification and AST profiling."""
    checked_dir, commit_sha = ensure_repo_checkout(repo_url, repo_dir, ref)
    modules, all_symbols = parse_ast_modules(checked_dir)
    passed, skipped, failed, duration = run_baseline_pytest(checked_dir, python_exe)

    test_files = sorted(
        str(p.relative_to(checked_dir))
        for p in (checked_dir / "tests").glob("test_*.py")
    )

    return RepoProfile(
        repo_slug=repo_slug,
        repo_url=repo_url,
        license_id="BSD-3-Clause",
        tag=ref,
        base_commit=commit_sha,
        baseline_passed=passed,
        baseline_skipped=skipped,
        baseline_failed=failed,
        baseline_duration_sec=duration,
        modules=modules,
        regression_test_files=test_files,
        all_symbols=all_symbols,
    )
