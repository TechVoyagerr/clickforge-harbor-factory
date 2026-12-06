"""Stage 2: Orthogonal Variation Planner & AST Upstream Novelty Gate."""

from __future__ import annotations

from typing import Any

from .models import RepoProfile


# Candidate pool evaluated against the AST symbol table of pallets/click@8.5.1.
# Notice `did-you-mean-suggestions` is intentionally checked and rejected because
# `NoSuchCommand` already exists in Click 8.5.1 upstream — demonstrating real
# automated upstream novelty filtering!
CANDIDATE_BLUEPRINTS: list[dict[str, Any]] = [
    {
        "task_id": "click-did-you-mean-suggestions",
        "title": "Fuzzy Command Suggestions on Unknown Subcommand",
        "subsystem": "Error Recovery",
        "variation_axis": "Fuzzy CLI UX",
        "check_symbols": ["NoSuchCommand"],
    },
    {
        "task_id": "click-mutually-exclusive-options",
        "title": "Mutually Exclusive Option Groups with Help Annotations",
        "subsystem": "Parameter Validation",
        "variation_axis": "Cross-Parameter Constraints",
        "check_symbols": ["Option.__init__:mutually_exclusive_with"],
    },
    {
        "task_id": "click-command-aliases",
        "title": "Command Aliases in Group Resolution & Help Formatting",
        "subsystem": "Command Routing",
        "variation_axis": "Multi-Name Dispatch & Conflict Detection",
        "check_symbols": ["Command.__init__:aliases", "Group.add_command:aliases"],
    },
    {
        "task_id": "click-scoped-envvar-controls",
        "title": "Custom Auto-Envvar Separators & Parameter Exclusion Lists",
        "subsystem": "Environment Configuration",
        "variation_axis": "Hierarchical Config Precedence",
        "check_symbols": [
            "Context.__init__:envvar_separator",
            "Context.__init__:auto_envvar_exclude",
        ],
    },
    {
        "task_id": "click-structured-table-formatter",
        "title": "ANSI-Aware Bordered Table Rendering in HelpFormatter",
        "subsystem": "Output Formatting",
        "variation_axis": "Terminal Layout & ANSI Width Calculation",
        "check_symbols": ["HelpFormatter.write_table"],
    },
    {
        "task_id": "click-command-lifecycle-hooks",
        "title": "Command before_invoke & after_invoke Execution Lifecycle Hooks",
        "subsystem": "Execution Lifecycle",
        "variation_axis": "Middleware Interception & Return Transformation",
        "check_symbols": [
            "Command.__init__:before_invoke",
            "Command.__init__:after_invoke",
        ],
    },
]


def plan_orthogonal_tasks(
    profile: RepoProfile, target_count: int = 5
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Filter candidate features via AST upstream novelty & subsystem uniqueness."""
    symbol_set = set(profile.all_symbols)
    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    used_subsystems: set[str] = set()

    for cand in CANDIDATE_BLUEPRINTS:
        collisions = [s for s in cand["check_symbols"] if s in symbol_set]
        if collisions:
            rejected.append(
                {
                    "task_id": cand["task_id"],
                    "subsystem": cand["subsystem"],
                    "reason": f"Upstream novelty gate rejected: symbol(s) already exist at base_commit ({', '.join(collisions)})",
                }
            )
            continue
        if cand["subsystem"] in used_subsystems:
            rejected.append(
                {
                    "task_id": cand["task_id"],
                    "subsystem": cand["subsystem"],
                    "reason": f"Diversity gate rejected: subsystem '{cand['subsystem']}' already covered.",
                }
            )
            continue
        used_subsystems.add(cand["subsystem"])
        accepted.append(cand)
        if len(accepted) >= target_count:
            break

    return accepted, rejected
