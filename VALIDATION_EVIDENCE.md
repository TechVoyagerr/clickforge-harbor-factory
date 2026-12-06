# ClickForge Validation Evidence & Mutation Ledger

- **Generated (UTC):** `2026-12-06T18:45:16Z`
- **Target Repository:** `pallets/click` (`8.5.1`)
- **Pinned Base Commit (40-char SHA):** `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- **Harbor Framework Version:** `harbor==0.25.0` (`schema_version = 1.4`)
- **Baseline Regression Suite:** `2433` passed, `0` failed (`3.19s`)
- **Valid Task Yield:** `5/5` (**100.0%**)
- **Mean Mutation Kill Rate:** **100.0%**
- **Estimated Cost per Verified Task:** `$0.0020`

## 1. Harbor Validation Matrix (NOP + Oracle + Mutation Testing)

| Task ID | Subsystem | `harbor lint` | NOP Reward | Oracle Reward | `fail_to_pass` | `pass_to_pass` (Reg) | Mutation Kill Rate | Status |
|---|---|---:|---:|---:|---:|---:|---:|---|
| `click-mutually-exclusive-options` | Parameter Validation | PASS | `0.0` | `1.0` | 5/5 | 785 pass / 0 fail | **100.0%** | **PASS** |
| `click-command-aliases` | Command Routing | PASS | `0.0` | `1.0` | 6/6 | 119 pass / 0 fail | **100.0%** | **PASS** |
| `click-scoped-envvar-controls` | Environment Configuration | PASS | `0.0` | `1.0` | 5/5 | 76 pass / 0 fail | **100.0%** | **PASS** |
| `click-structured-table-formatter` | Output Formatting | PASS | `0.0` | `1.0` | 5/5 | 37 pass / 0 fail | **100.0%** | **PASS** |
| `click-command-lifecycle-hooks` | Execution Lifecycle | PASS | `0.0` | `1.0` | 5/5 | 251 pass / 0 fail | **100.0%** | **PASS** |

## 2. Anti-Reward-Hacking: Mutation Testing Breakdown

Each task's reference patch is deliberately mutated (condition flips, validation bypasses, return-value corruption) to prove that generated tests catch faulty AI agent implementations.

| Task ID | Mutant ID | Fault Injected | Mutant Reward | Outcome |
|---|---|---|---:|---|
| `click-mutually-exclusive-options` | `M1_skip_envvar_source` | Remove ParameterSource.ENVIRONMENT from conflict sources | `0.80` | **KILLED** |
| `click-mutually-exclusive-options` | `M2_drop_self_guard` | Remove self-reference guard (other_name != name) | `0.80` | **KILLED** |
| `click-mutually-exclusive-options` | `M3_skip_help_annotation` | Suppress help text mutual-exclusion annotation | `0.80` | **KILLED** |
| `click-mutually-exclusive-options` | `AST_01_compare_flip` | [Auto-AST] Flip comparison (in -> not in) at src/click/core.py:1377 | `0.60` | **KILLED** |
| `click-mutually-exclusive-options` | `AST_02_branch_bypass` | [Auto-AST] Bypass conditional branch (if -> False) at src/click/core.py:1403 | `0.60` | **KILLED** |
| `click-mutually-exclusive-options` | `AST_03_boolop_flip` | [Auto-AST] Flip boolean 'or' -> 'and' at src/click/core.py:1380 | `0.80` | **KILLED** |
| `click-command-aliases` | `M1_break_alias_lookup` | Disable alias fallback lookup in Group.get_command | `0.83` | **KILLED** |
| `click-command-aliases` | `M2_skip_duplicate_alias_check` | Skip ValueError on duplicate alias registration | `0.83` | **KILLED** |
| `click-command-aliases` | `M3_unsorted_help_aliases` | Omit alias rendering from Group.format_commands | `0.83` | **KILLED** |
| `click-command-aliases` | `AST_01_compare_flip` | [Auto-AST] Flip comparison (in -> not in) at src/click/core.py:1832 | `0.00` | **KILLED** |
| `click-command-aliases` | `AST_02_branch_bypass` | [Auto-AST] Bypass conditional branch (if -> False) at src/click/core.py:1810 | `0.83` | **KILLED** |
| `click-command-aliases` | `AST_03_boolop_flip` | [Auto-AST] Flip boolean 'and' -> 'or' at src/click/core.py:1810 | `0.17` | **KILLED** |
| `click-scoped-envvar-controls` | `M1_ignore_exclude_in_resolve` | Ignore auto_envvar_exclude during envvar lookup | `0.80` | **KILLED** |
| `click-scoped-envvar-controls` | `M2_allow_empty_separator` | Remove ValueError check for empty envvar_separator | `0.80` | **KILLED** |
| `click-scoped-envvar-controls` | `M3_hardcode_help_underscore` | Hardcode '_' in get_help_extra instead of ctx.envvar_separator | `0.80` | **KILLED** |
| `click-scoped-envvar-controls` | `AST_01_raise_suppress` | [Auto-AST] Suppress exception raise at src/click/core.py:483 | `0.80` | **KILLED** |
| `click-scoped-envvar-controls` | `AST_02_compare_flip` | [Auto-AST] Flip comparison (is -> is not) at src/click/core.py:480 | `0.00` | **KILLED** |
| `click-scoped-envvar-controls` | `AST_03_branch_bypass` | [Auto-AST] Bypass conditional branch (if -> False) at src/click/core.py:480 | `0.00` | **KILLED** |
| `click-structured-table-formatter` | `M1_use_raw_len_instead_of_term_len` | Use raw len() instead of ANSI-aware term_len() for padding | `0.80` | **KILLED** |
| `click-structured-table-formatter` | `M2_ignore_indentation` | Drop current_indent prefix on table lines | `0.80` | **KILLED** |
| `click-structured-table-formatter` | `M3_skip_column_count_validation` | Skip row column-count mismatch ValueError | `0.80` | **KILLED** |
| `click-structured-table-formatter` | `AST_01_raise_suppress` | [Auto-AST] Suppress exception raise at src/click/formatting.py:317 | `0.80` | **KILLED** |
| `click-structured-table-formatter` | `AST_02_compare_flip` | [Auto-AST] Flip comparison (not in -> in) at src/click/formatting.py:311 | `0.00` | **KILLED** |
| `click-structured-table-formatter` | `AST_03_branch_bypass` | [Auto-AST] Bypass conditional branch (if -> False) at src/click/formatting.py:311 | `0.80` | **KILLED** |
| `click-command-lifecycle-hooks` | `M1_drop_return_transform` | Ignore non-None return value from after_invoke | `0.80` | **KILLED** |
| `click-command-lifecycle-hooks` | `M2_skip_before_invoke` | Skip calling before_invoke hook | `0.60` | **KILLED** |
| `click-command-lifecycle-hooks` | `M3_invert_lifecycle_hook_flag` | Hardcode before_invoke flag to False in get_lifecycle_hooks | `0.80` | **KILLED** |
| `click-command-lifecycle-hooks` | `AST_01_compare_flip` | [Auto-AST] Flip comparison (is not -> is) at src/click/core.py:1423 | `0.00` | **KILLED** |
| `click-command-lifecycle-hooks` | `AST_02_branch_bypass` | [Auto-AST] Bypass conditional branch (if -> False) at src/click/core.py:1423 | `0.60` | **KILLED** |
| `click-command-lifecycle-hooks` | `AST_03_compare_flip` | [Auto-AST] Flip comparison (is not -> is) at src/click/core.py:1430 | `0.00` | **KILLED** |

## 3. Upstream Novelty & Failure-Mode Audit Log

Candidates automatically rejected by ClickForge's AST pre-flight gates before packaging:

- **`click-did-you-mean-suggestions`** (Error Recovery): Upstream novelty gate rejected: symbol(s) already exist at base_commit (NoSuchCommand)

## 4. Official Harbor CLI Verification Commands

To reproduce inside any Docker-enabled Harbor v0.25.x runner:
```bash
# Static Harbor lint check (verified locally with harbor==0.25.0)
harbor lint tasks/click-mutually-exclusive-options

# Baseline NOP check (expected reward: 0.0)
harbor run -p tasks/click-mutually-exclusive-options -a nop -k 1 -o out/nop --no-delete -y

# Oracle reference check (expected reward: 1.0)
harbor run -p tasks/click-mutually-exclusive-options -a oracle -k 1 -o out/oracle --no-delete -y
```
