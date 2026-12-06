# ClickForge Technical Report

## 1. Problem Statement & Core Motivation

Evaluating frontier coding agents requires fresh, realistic, contamination-free feature-development tasks with deterministic test rewards. Manually authoring containerized SWE-bench or Harbor tasks does not scale due to high SME cost, risk of accidental solution leakage in prompts, and weak test suites that allow reward hacking (false positive `1.0` scores on buggy implementations).

**ClickForge** addresses these bottlenecks through a **6-gate automated Coding Task Factory** targeting [`pallets/click`](https://github.com/pallets/click) at verified release commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` (`v8.5.1`), producing standardized **Harbor v0.25.x** task packages.

---

## 2. Repository & Baseline Selection

- **Selected Repository:** `pallets/click` (Python, BSD-3-Clause)
- **Pinned Release Tag:** `8.5.1`
- **Verified 40-Character Commit Hash:** `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- **Baseline Test Suite:** `2,433 passed, 25 skipped, 1 xfailed, 0 failed` in `~3.0s`
- **Why `pallets/click`:** Clean modular architecture (`core.py`, `formatting.py`, `parser.py`, `types.py`, `exceptions.py`), fast zero-compile feedback loop (`pytest` under 3s), and clear public API boundaries ideal for testing realistic multi-rule feature development without flaky external dependencies.

---

## 3. Pipeline Architecture & Design Decisions

### Gate 1: AST Repo Analyzer (`repo_analyzer.py`)
- Clones `pallets/click`, checks out the exact 40-char `base_commit`, and executes the full baseline `pytest` suite to ensure a green starting point.
- Parses all modules in `src/click/*.py` using Python's built-in `ast` module — indexing `1,493` class, function, method, and parameter symbols without needing heavyweight vector databases.

### Gate 2: Orthogonal Variation Planner & Upstream Novelty Gate (`variation_planner.py`)
To satisfy meaningful variation (not simple flag renames or prompt rewording), tasks are planned across **5 non-overlapping Click subsystems and engineering rule families**:

1. **Parameter Validation (`click-mutually-exclusive-options`)**: Cross-parameter runtime conflict checking across CLI and environment variable sources + help metadata annotations.
2. **Command Routing (`click-command-aliases`)**: Multi-name command dispatch in `Group`, canonical-only `list_commands`, sorted help rendering, and bidirectional alias/command collision errors.
3. **Environment Configuration (`click-scoped-envvar-controls`)**: Context-inherited custom separators (`envvar_separator`) and exclusion sets (`auto_envvar_exclude`) with strict CLI > explicit envvar > auto-envvar > default precedence.
4. **Output Formatting (`click-structured-table-formatter`)**: ANSI-aware column width calculation using `term_len`, indentation awareness, three border renderers (`plain`, `simple`, `grid`), and schema validation.
5. **Execution Lifecycle (`click-command-lifecycle-hooks`)**: `before_invoke` / `after_invoke` middleware hooks with short-circuit exception propagation, optional return-value transformation, and `to_info_dict` introspection.

**Real Failure Case Caught by Gate 2 (Upstream Novelty):**  
An initial candidate (`click-did-you-mean-suggestions`) proposed fuzzy command suggestions on unknown subcommands. Gate 2 queried the `base_commit` AST symbol table, detected `NoSuchCommand` already present in Click `8.5.1`, and automatically rejected the candidate prior to synthesis.

### Gate 3: Dual-Mode Synthesizer & Closed-Loop Self-Repair (`llm_engine.py`, `synthesizer.py`)
- Implements a real pluggable LLM client supporting **OpenRouter**, **OpenAI**, **Anthropic**, and **Google Gemini** via standard environment variables (`OPENROUTER_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`) with structured JSON extraction, AST code context injection, token/cost accounting, and a **bounded closed-loop self-repair cycle (`max_retries=3`)** that feeds verification tracebacks back to the model.
- Provides a **deterministic AST unified-diff synthesizer** (`difflib.unified_diff` directly against the checked-out `base_commit` files) so judges and CI pipelines can reproduce exact bit-for-bit Harbor task packages offline with zero flaky API failures.

### Gate 4: Zero-Leakage Spec Linter & Official `harbor lint` (`leakage_linter.py`)
- Scans every generated `instruction.md` for forbidden leakage patterns (references to `fail_to_pass.json`, `pass_to_pass.json`, `solve.sh`, `/logs/verifier`, raw `diff --git` hunks, or leaked `assert` statements) and required specification structure (`## Objective`, `## Requirements`, `## Edge Cases`).
- Executes the official `harbor lint <task_dir>` CLI from `harbor==0.25.0`.

**Real Failure Case Caught & Fixed During Development:**  
Initial task generation failed `harbor lint` on two Harbor v0.25.0 policy checks:
1. `[unpinned-python-dependency]` in `environment/Dockerfile` (unpinned `pytest` and `pip install --upgrade pip`).
2. `[shared-verifier]` in `task.toml` (`verifier.environment_mode = "shared"`).  
We updated `harbor_packager.py` to pin `pytest==9.2.0`, switch `[verifier]` to `environment_mode = "separate"`, and emit a dedicated `tests/Dockerfile`. Re-running the pipeline achieved **5/5 `harbor lint` PASS with 0 errors and 0 warnings**.

### Gate 5: Harbor v0.25.x Packager & Tamper-Proof Separate Verifier (`harbor_packager.py`)
Produces complete, self-contained packages conforming to Harbor `v0.25.0` (`schema_version = "1.4"`):
- `task.toml`: Full 40-char `base_commit`, repository URL, BSD-3-Clause license, resource limits, `verifier.environment_mode = "separate"`, and `artifacts = [{ source = "/app/src", exclude = ["**/__pycache__", "**/*.pyc"] }]`.
- **Anti-Tampering Verifier Isolation:** Because Harbor's separate verifier container starts from a fresh `tests/Dockerfile` checkout of `pallets/click@cf19179e` and ONLY materializes the agent's `/app/src` directory via `artifacts`, a rogue coding agent cannot cheat by modifying or deleting `tests/` inside the agent sandbox!
- `instruction.md`: Self-contained natural-language specification (only file exposed to the agent).
- `environment/Dockerfile`: Reproducible `python:3.12-slim` image checked out at `base_commit`.
- `solution/solve.sh` + `solution/reference.patch`: Cleanly applies the verified git patch.
- `tests/Dockerfile`, `tests/test.sh`, `tests/test_feature.py`, `tests/fail_to_pass.json`, `tests/pass_to_pass.json`: Implements the exact Innodata reward rule (`0.0` if any regression fails, `1.0` if all feature tests pass, fractional share otherwise, written to `/logs/verifier/reward.txt`).

### Gate 6: 3-Gate Verification Engine & Diff-Scoped Auto-AST Mutation Testing (`mutator.py`, `validator.py`)
For each generated task, ClickForge executes:
1. **NOP Baseline Check:** Verifies unmodified repo scores exact `0.0` (all `fail_to_pass` fail, 0 `pass_to_pass` regressions).
2. **Oracle Reference Check:** Applies `solution/reference.patch` via `git apply` and verifies exact `1.0` reward (all `fail_to_pass` pass, 0 `pass_to_pass` regressions).
3. **Curated + Diff-Scoped Automated Python AST Mutation Testing (30 Total Mutants):**
   - Runs 3 curated behavioral faults per task (15 mutants) **PLUS** our automated diff-scoped AST mutator (`mutator.py`) which parses `reference.patch` line hunks, walks the patched Python AST, and automatically injects syntax-valid semantic mutations (`raise` suppression, comparison flips, boolean flips, branch bypasses, negation removal) ONLY on diff-touched lines (15 additional auto-discovered mutants = **30 total mutants**).

**Real Failure Case Caught by Our Auto-AST Mutator (`mutator.py`):**  
On its first run over `click-command-aliases`, `mutator.py` automatically generated `AST_02_branch_bypass` at `src/click/core.py:1810` (`if alias in self.commands and alias != target_name:`) — and it **SURVIVED** (`83%` kill rate)! Inspection revealed that our initial test suite checked duplicate aliases and command-overwriting-alias collisions, but missed the reverse case (registering an alias colliding with an already-existing command name). Adding `test_alias_colliding_with_existing_command_raises` closed the coverage hole and brought the entire 5-task suite to **30/30 mutants killed (100.0% kill rate)**.

---

## 4. Assumptions, Docker CI Proof & Tool Declarations

- **Real Docker Harbor CI Proof:** In addition to local isolated worktree verification, [`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs on every push inside GitHub Actions `ubuntu-latest` with live Docker, executing official `harbor run -p tasks/<task> -a nop -k 1` (asserting `0.0`) and `harbor run -p tasks/<task> -a oracle -k 1` (asserting `1.0`) across all 5 tasks in parallel.
- **Security Scope:** Zero network calls inside generated tests, zero credentials, zero vulnerability exploits; all tasks are standard Click library features.
- **Declared Tools & Models:** `harbor==0.25.0`, `pytest==9.2.0`, `pydantic`, `rich`, `tomli-w`, `requests`, `python3.12` (`ast`, `difflib`), optional pluggable LLM providers via env vars (`OPENROUTER_API_KEY`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`).
