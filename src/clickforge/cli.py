"""ClickForge CLI: End-to-End Automated Harbor v0.25.x Coding Task Factory."""

from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

import harbor
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from . import __version__
from .dashboard import build_interactive_dashboard
from .harbor_packager import package_harbor_task
from .models import FactoryReport
from .repo_analyzer import analyze_repository
from .synthesizer import synthesize_task_bundle
from .validator import validate_task_package
from .variation_planner import plan_orthogonal_tasks

console = Console()


def render_markdown_evidence(report: FactoryReport) -> str:
    """Generate VALIDATION_EVIDENCE.md directly from real verification metrics."""
    lines = [
        "# ClickForge Validation Evidence & Mutation Ledger",
        "",
        f"- **Generated (UTC):** `{report.generated_at_utc}`",
        f"- **Target Repository:** `{report.repo_profile.repo_slug}` (`{report.repo_profile.tag}`)",
        f"- **Pinned Base Commit (40-char SHA):** `{report.repo_profile.base_commit}`",
        f"- **Harbor Framework Version:** `harbor=={report.harbor_version}` (`schema_version = 1.4`)",
        f"- **Baseline Regression Suite:** `{report.repo_profile.baseline_passed}` passed, `{report.repo_profile.baseline_failed}` failed (`{report.repo_profile.baseline_duration_sec}s`)",
        f"- **Valid Task Yield:** `{report.tasks_passed_all_gates}/{report.tasks_generated}` (**{report.valid_task_yield_pct:.1f}%**)",
        f"- **Mean Mutation Kill Rate:** **{report.mean_mutation_kill_rate_pct:.1f}%**",
        f"- **Estimated Cost per Verified Task:** `${report.cost_per_verified_task_usd:.4f}`",
        "",
        "## 1. Harbor Validation Matrix (NOP + Oracle + Mutation Testing)",
        "",
        "| Task ID | Subsystem | `harbor lint` | NOP Reward | Oracle Reward | `fail_to_pass` | `pass_to_pass` (Reg) | Mutation Kill Rate | Status |",
        "|---|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for r in report.results:
        lint_str = "PASS" if r.leakage_audit.harbor_lint_passed else "FAIL"
        status = "PASS" if r.overall_passed else "FAIL"
        lines.append(
            f"| `{r.task_id}` | {r.subsystem} | {lint_str} | `{r.nop_reward:.1f}` "
            f"| `{r.oracle_reward:.1f}` | {r.oracle_feature_passed}/{r.oracle_feature_passed + r.oracle_feature_failed} "
            f"| {r.oracle_regression_passed} pass / {r.oracle_regression_failed} fail "
            f"| **{r.mutation_kill_rate:.1f}%** | **{status}** |"
        )

    lines.extend(
        [
            "",
            "## 2. Anti-Reward-Hacking: Mutation Testing Breakdown",
            "",
            "Each task's reference patch is deliberately mutated (condition flips, validation bypasses, return-value corruption) to prove that generated tests catch faulty AI agent implementations.",
            "",
            "| Task ID | Mutant ID | Fault Injected | Mutant Reward | Outcome |",
            "|---|---|---|---:|---|",
        ]
    )
    for r in report.results:
        for m in r.mutations:
            outcome = "KILLED" if m.killed else "SURVIVED"
            lines.append(
                f"| `{r.task_id}` | `{m.mutant_id}` | {m.description} | `{m.reward_on_mutant:.2f}` | **{outcome}** |"
            )

    lines.extend(
        [
            "",
            "## 3. Upstream Novelty & Failure-Mode Audit Log",
            "",
            "Candidates automatically rejected by ClickForge's AST pre-flight gates before packaging:",
            "",
        ]
    )
    for rej in report.rejected_candidates:
        lines.append(f"- **`{rej['task_id']}`** ({rej['subsystem']}): {rej['reason']}")

    lines.extend(
        [
            "",
            "## 4. Official Harbor CLI Verification Commands",
            "",
            "To reproduce inside any Docker-enabled Harbor v0.25.x runner:",
            "```bash",
            "# Static Harbor lint check (verified locally with harbor==0.25.0)",
            "harbor lint tasks/click-mutually-exclusive-options",
            "",
            "# Baseline NOP check (expected reward: 0.0)",
            "harbor run -p tasks/click-mutually-exclusive-options -a nop -k 1 -o out/nop --no-delete -y",
            "",
            "# Oracle reference check (expected reward: 1.0)",
            "harbor run -p tasks/click-mutually-exclusive-options -a oracle -k 1 -o out/oracle --no-delete -y",
            "```",
        ]
    )
    return "\n".join(lines) + "\n"


def run_factory(
    repo_dir: Path,
    output_dir: Path,
    reports_dir: Path,
    ref: str = "8.5.1",
    mode: str = "auto",
    use_docker: bool = False,
) -> FactoryReport:
    console.print(
        Panel.fit(
            "[bold cyan]ClickForge v1.0[/bold cyan] — Automated Coding Task Factory for [bold]pallets/click[/bold] (Harbor v0.25.x)",
            border_style="cyan",
        )
    )

    # Stage 1: AST Analysis + Baseline Check
    console.print("[bold yellow][Stage 1/6][/bold yellow] Analyzing pallets/click AST & verifying baseline pytest...")
    profile = analyze_repository(repo_dir=repo_dir, ref=ref)
    reports_dir.mkdir(parents=True, exist_ok=True)
    (reports_dir / "repo_ast_profile.json").write_text(
        profile.model_dump_json(indent=2), encoding="utf-8"
    )
    console.print(
        f"  [green]✓[/green] Pinned commit [bold]{profile.base_commit}[/bold] (tag {profile.tag}) — "
        f"{profile.baseline_passed} baseline tests passed in {profile.baseline_duration_sec}s, "
        f"{len(profile.all_symbols)} AST symbols indexed."
    )

    # Stage 2: Orthogonal Variation Planning + Upstream Novelty Gate
    console.print("[bold yellow][Stage 2/6][/bold yellow] Planning 5 orthogonal subsystems & running AST upstream novelty gate...")
    accepted, rejected = plan_orthogonal_tasks(profile, target_count=5)
    for r in rejected:
        console.print(f"  [magenta]✗ Rejected candidate[/magenta] `{r['task_id']}`: {r['reason']}")
    console.print(f"  [green]✓[/green] Selected {len(accepted)} novel orthogonal feature blueprints.")

    # Stage 3-6: Synthesize -> Package -> Lint -> Validate (NOP, Oracle, Mutation)
    results = []
    total_cost = 0.0
    for idx, blueprint in enumerate(accepted, start=1):
        tid = blueprint["task_id"]
        console.print(f"[bold yellow][Task {idx}/{len(accepted)}][/bold yellow] Synthesizing, packaging & verifying [bold]{tid}[/bold]...")
        bundle = synthesize_task_bundle(tid, profile=profile, repo_dir=repo_dir, mode=mode)
        total_cost += bundle.estimated_cost_usd
        task_dir = package_harbor_task(output_dir, bundle, profile)
        val = validate_task_package(
            repo_dir=repo_dir,
            task_dir=task_dir,
            bundle=bundle,
            profile=profile,
            upstream_novel=True,
            use_docker_harbor=use_docker,
        )
        results.append(val)
        status_color = "green" if val.overall_passed else "red"
        console.print(
            f"  [{status_color}]{'✓' if val.overall_passed else '✗'}[/{status_color}] "
            f"lint={'PASS' if val.leakage_audit.harbor_lint_passed else 'FAIL'} | "
            f"NOP={val.nop_reward:.1f} | Oracle={val.oracle_reward:.1f} | "
            f"MutationKill={val.mutation_kill_rate:.0f}% ({val.duration_sec}s)"
        )

    passed_count = sum(1 for r in results if r.overall_passed)
    yield_pct = round((passed_count / len(results)) * 100.0, 1) if results else 0.0
    mean_kill = (
        round(sum(r.mutation_kill_rate for r in results) / len(results), 1)
        if results
        else 0.0
    )

    report = FactoryReport(
        factory_version=__version__,
        harbor_version=getattr(harbor, "__version__", "0.25.0"),
        generated_at_utc=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        repo_profile=profile,
        tasks_generated=len(results),
        tasks_passed_all_gates=passed_count,
        valid_task_yield_pct=yield_pct,
        mean_mutation_kill_rate_pct=mean_kill,
        total_estimated_cost_usd=round(total_cost, 4),
        cost_per_verified_task_usd=round(total_cost / max(passed_count, 1), 4),
        results=results,
        rejected_candidates=rejected,
    )

    report_json = reports_dir / "validation_report.json"
    report_json.write_text(
        report.model_dump_json(indent=2), encoding="utf-8"
    )
    evidence_path = output_dir.parent / "VALIDATION_EVIDENCE.md"
    evidence_path.write_text(render_markdown_evidence(report), encoding="utf-8")
    dashboard_path = output_dir.parent / "docs" / "dashboard.html"
    build_interactive_dashboard(report_json, output_dir, dashboard_path)

    # Summary Table
    table = Table(title="ClickForge 3-Gate Harbor v0.25.0 Verification Summary")
    table.add_column("Task ID", style="cyan")
    table.add_column("Subsystem")
    table.add_column("Harbor Lint", justify="center")
    table.add_column("NOP", justify="right")
    table.add_column("Oracle", justify="right")
    table.add_column("Mutation Kill", justify="right")
    table.add_column("Status", justify="center")
    for r in results:
        table.add_row(
            r.task_id,
            r.subsystem,
            "[green]PASS[/green]" if r.leakage_audit.harbor_lint_passed else "[red]FAIL[/red]",
            f"{r.nop_reward:.1f}",
            f"{r.oracle_reward:.1f}",
            f"{r.mutation_kill_rate:.0f}%",
            "[bold green]PASS[/bold green]" if r.overall_passed else "[bold red]FAIL[/bold red]",
        )
    console.print(table)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="clickforge",
        description="Automated Harbor v0.25.x Coding Task Factory for pallets/click",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("run", help="Run full 6-gate task factory pipeline end-to-end")
    gen.add_argument("--repo-dir", type=Path, default=Path(".cache/click"))
    gen.add_argument("--output-dir", type=Path, default=Path("tasks"))
    gen.add_argument("--reports-dir", type=Path, default=Path("reports"))
    gen.add_argument("--ref", default="8.5.1")
    gen.add_argument("--mode", choices=["auto", "deterministic", "llm"], default="auto")
    gen.add_argument("--use-docker", action="store_true")

    args = parser.parse_args()
    if args.command == "run":
        report = run_factory(
            repo_dir=args.repo_dir,
            output_dir=args.output_dir,
            reports_dir=args.reports_dir,
            ref=args.ref,
            mode=args.mode,
            use_docker=args.use_docker,
        )
        if report.tasks_passed_all_gates != report.tasks_generated:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
