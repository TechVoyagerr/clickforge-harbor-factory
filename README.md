# ClickForge — Automated Coding Task Factory for `pallets/click` (Harbor v0.25.x)

[![Harbor v0.25.0 Docker CI](https://github.com/TechVoyagerr/clickforge-harbor-factory/actions/workflows/ci.yml/badge.svg)](https://github.com/TechVoyagerr/clickforge-harbor-factory/actions/workflows/ci.yml)

> **Innodata AI Hackathon (Track 1: Coding Task Factory)**  
> **Team:** TechVoyager  
> **Target Repository:** [`pallets/click`](https://github.com/pallets/click) @ release tag `8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`)  
> **Task Specification:** Harbor `v0.25.0` (`schema_version = "1.4"`, tamper-proof separate verifier containers)

ClickForge is an automated, closed-loop, **zero-leakage and mutation-verified** Coding Task Factory that ingests a verified baseline commit of `pallets/click`, discovers orthogonal subsystems via Python AST analysis, rejects features that already exist upstream, synthesizes realistic feature-development tasks, packages them to Harbor `v0.25.x` standards, and verifies every package across **Harbor Lint + NOP (`0.0`) + Oracle (`1.0`) + Automated Mutation Testing (`100%` Kill Rate)**.

---

## Key Results (Verified End-to-End)

- **Pinned Baseline Commit:** `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` (`pallets/click` tag `8.5.1`, BSD-3-Clause)
- **Baseline Regression Check:** `2,433 passed, 0 failed` (`~3.0s`)
- **AST Symbols Indexed:** `1,493` across `src/click/*.py`
- **Upstream Novelty Gate:** Automatically rejected `click-did-you-mean-suggestions` upon detecting `NoSuchCommand` already exists at `base_commit`
- **Valid Task Yield:** `5 / 5` (**100.0%**) passing every gate
- **Official `harbor lint` (`harbor==0.25.0`):** `5 / 5` **PASS** (0 errors, 0 warnings)
- **NOP Baseline Check:** `5 / 5` exact `0.0` reward (0 regression failures)
- **Oracle Reference Check:** `5 / 5` exact `1.0` reward (`26/26` feature tests pass, `0` regression failures)
- **Anti-Reward-Hacking Mutation Testing (Curated + Automated Diff-Scoped AST Mutator):** `30 / 30` deliberate faults caught (**100.0% Mean Mutation Kill Rate**)
- **Tamper-Proof Separate Verifier Isolation:** `task.toml` exports only `artifacts = [{ source = "/app/src" }]` into an isolated `tests/Dockerfile` container — coding agents cannot tamper with Click's baseline regression suite!
- **Interactive Task & Mutation Inspector:** Self-contained HTML dashboard at [`docs/dashboard.html`](docs/dashboard.html)
- **Live Docker CI Verification:** Every push runs real Docker `harbor run -a nop` (`0.0`) and `harbor run -a oracle` (`1.0`) across all 5 tasks in [`.github/workflows/ci.yml`](.github/workflows/ci.yml) — verified **6/6 jobs GREEN** in [Live GitHub Actions Run #47687194138](https://github.com/TechVoyagerr/clickforge-harbor-factory/actions/runs/47687194138)
- **Full `pallets/click` Regression Compatibility:** Independently verified **2,433 / 2,433** upstream Click tests pass with zero failures on EVERY ONE of the 5 patched tasks!

| Task Package | Click Subsystem | Variation Axis | `harbor lint` | NOP | Oracle | Mutation Kill (Curated + Auto-AST) |
|---|---|---|---:|---:|---:|---:|
| `tasks/click-mutually-exclusive-options` | Parameter Validation | Cross-Parameter Constraints | PASS | `0.0` | `1.0` | **100% (6/6)** |
| `tasks/click-command-aliases` | Command Routing | Multi-Name Dispatch & Conflicts | PASS | `0.0` | `1.0` | **100% (6/6)** |
| `tasks/click-scoped-envvar-controls` | Environment Config | Hierarchical Config Precedence | PASS | `0.0` | `1.0` | **100% (6/6)** |
| `tasks/click-structured-table-formatter` | Output Formatting | ANSI-Aware Terminal Layout | PASS | `0.0` | `1.0` | **100% (6/6)** |
| `tasks/click-command-lifecycle-hooks` | Execution Lifecycle | Middleware & Result Hooks | PASS | `0.0` | `1.0` | **100% (6/6)** |

---

## 6-Gate Factory Architecture

```text
pallets/click @ cf19179e (8.5.1)
  │
  ▼ [Gate 1] AST Repo Analyzer & Baseline Verification (2,433 pytest pass, 1,493 symbols)
  ▼ [Gate 2] Orthogonal Variation Planner + Upstream Novelty Gate (rejects existing symbols)
  ▼ [Gate 3] Task, Patch & Test Synthesizer (pluggable LLM via env + deterministic AST diff mode)
  ▼ [Gate 4] Zero-Leakage Spec Linter + Official `harbor lint` (Harbor v0.25.0)
  ▼ [Gate 5] Harbor v0.25.x Packager (task.toml, instruction.md, Dockerfile, solve.sh, tests/)
  ▼ [Gate 6] 3-Gate Verification Engine: NOP (0.0) + Oracle (1.0) + Mutation Testing (100% Kill)
```

---

## Quickstart & Reproduction

### 1. Install Dependencies
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install "harbor==0.25.*" pytest rich pydantic tomli-w
pip install --no-deps -e .
```

### 2. Run the Full Automated Factory Pipeline
```bash
clickforge run --repo-dir .cache/click --output-dir tasks --reports-dir reports --ref 8.5.1
```
Optional LLM-assisted synthesis mode (set any one API key in your environment):
```bash
export GEMINI_API_KEY=...    # or ANTHROPIC_API_KEY / OPENAI_API_KEY
clickforge run --mode llm
```
Optional live Docker Harbor runner mode (when Docker daemon is running):
```bash
clickforge run --use-docker
```

### 3. Verify Any Generated Task with Official Harbor v0.25.x CLI
```bash
# Static Harbor v0.25.0 lint check
harbor lint tasks/click-mutually-exclusive-options

# Baseline NOP validation (expected reward: 0.0)
harbor run -p tasks/click-mutually-exclusive-options -a nop -k 1 -o out/nop --no-delete -y

# Reference Oracle validation (expected reward: 1.0)
harbor run -p tasks/click-mutually-exclusive-options -a oracle -k 1 -o out/oracle --no-delete -y
```

---

## Repository Structure

```text
clickforge-harbor-factory/
├── .github/workflows/ci.yml   # Real Docker `harbor run` NOP/Oracle CI matrix across all 5 tasks
├── src/clickforge/
│   ├── models.py              # Pydantic schemas for profiles, bundles, and validation reports
│   ├── repo_analyzer.py       # Git checkout, baseline pytest check, and Python AST indexer
│   ├── variation_planner.py   # Subsystem diversity planner and upstream novelty gate
│   ├── llm_engine.py          # Real pluggable LLM client (OpenRouter/OpenAI/Anthropic/Gemini) + self-repair
│   ├── synthesizer.py         # Dual-mode LLM self-repair + deterministic AST unified-diff synthesizer
│   ├── mutator.py             # Automated diff-scoped Python AST mutation engine (zero hardcoding)
│   ├── leakage_linter.py      # Anti-leakage spec linter + official `harbor lint` runner
│   ├── harbor_packager.py     # Harbor v0.25.0 (schema 1.4) packager + tamper-proof separate verifier
│   ├── validator.py           # 3-Gate verifier: NOP (0.0), Oracle (1.0), Curated + Auto-AST Mutation
│   ├── dashboard.py           # Self-contained interactive HTML Task & Mutation Inspector generator
│   └── cli.py                 # End-to-end CLI and Markdown/JSON evidence report generator
├── tests/test_clickforge.py   # Unit & Harbor v0.25.0 schema test suite for ClickForge itself
├── tasks/                     # 5 inspectable, Harbor v0.25.0 verified task packages
├── reports/                   # Machine-readable validation_report.json & repo_ast_profile.json
├── docs/                      # Solution Deck PDF, Demo Walkthrough Video, and Interactive dashboard.html
├── TECHNICAL_REPORT.md        # Architecture, real failure cases caught, tool disclosure
└── VALIDATION_EVIDENCE.md     # Full NOP/Oracle/30-Mutant verification ledger
```

---

## Tools & Models Disclosure

In compliance with the Innodata AI Hackathon Administrative Rules:
- **Evaluation Harness:** `harbor==0.25.0`, `pytest==9.2.0`, Docker (`python:3.12-slim`)
- **Static Analysis & Packaging:** Python 3.12 `ast`, `difflib`, `pydantic`, `tomli-w`, `rich`
- **Pluggable LLM Synthesis Interfaces:** Supports `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, and `OPENAI_API_KEY` via environment variables with a fully deterministic AST synthesis mode for offline reproducibility.
- **Development Assistance:** Built with AI-assisted coding workflows and verified deterministically via `harbor lint` and isolated git-worktree test execution.
