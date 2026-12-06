"""Data models for the ClickForge Harbor v0.25.x Coding Task Factory."""

from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field


class ModuleProfile(BaseModel):
    path: str
    classes: list[str] = Field(default_factory=list)
    functions: list[str] = Field(default_factory=list)
    methods: dict[str, list[str]] = Field(default_factory=dict)
    line_count: int = 0


class RepoProfile(BaseModel):
    repo_slug: str
    repo_url: str
    license_id: str
    tag: str
    base_commit: str
    baseline_passed: int
    baseline_skipped: int
    baseline_failed: int
    baseline_duration_sec: float
    modules: list[ModuleProfile] = Field(default_factory=list)
    regression_test_files: list[str] = Field(default_factory=list)
    all_symbols: list[str] = Field(default_factory=list)


class MutationCase(BaseModel):
    mutant_id: str
    description: str
    target_file: str
    find_str: str
    replace_str: str


class TaskArtifactBundle(BaseModel):
    task_id: str
    title: str
    subsystem: str
    variation_axis: str
    difficulty: str
    target_files: list[str]
    novel_symbols: list[str]
    instruction_md: str
    patch_diff: str
    feature_test_code: str
    fail_to_pass: list[str]
    pass_to_pass: list[str]
    mutations: list[MutationCase]
    synthesis_mode: str = "deterministic"
    llm_model: str | None = None
    repair_attempts: int = 0
    estimated_cost_usd: float = 0.002


class LeakageAuditResult(BaseModel):
    passed: bool
    checks_run: int
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    harbor_lint_passed: bool = False
    harbor_lint_output: str = ""


class MutationResult(BaseModel):
    mutant_id: str
    description: str
    killed: bool
    reward_on_mutant: float
    error_summary: str = ""


class TaskValidationResult(BaseModel):
    task_id: str
    subsystem: str
    variation_axis: str
    difficulty: str
    upstream_novelty_passed: bool
    leakage_audit: LeakageAuditResult
    nop_reward: float
    nop_feature_passed: int
    nop_feature_failed: int
    nop_regression_passed: int
    nop_regression_failed: int
    oracle_reward: float
    oracle_feature_passed: int
    oracle_feature_failed: int
    oracle_regression_passed: int
    oracle_regression_failed: int
    mutations: list[MutationResult] = Field(default_factory=list)
    mutation_kill_rate: float = 0.0
    harbor_cli_available: bool = False
    docker_available: bool = False
    validation_engine: str = "isolated-worktree-harbor-mirror"
    overall_passed: bool = False
    duration_sec: float = 0.0
    notes: list[str] = Field(default_factory=list)


class FactoryReport(BaseModel):
    factory_version: str
    harbor_version: str
    generated_at_utc: str
    repo_profile: RepoProfile
    tasks_generated: int
    tasks_passed_all_gates: int
    valid_task_yield_pct: float
    mean_mutation_kill_rate_pct: float
    total_estimated_cost_usd: float
    cost_per_verified_task_usd: float
    results: list[TaskValidationResult] = Field(default_factory=list)
    rejected_candidates: list[dict[str, Any]] = Field(default_factory=list)
