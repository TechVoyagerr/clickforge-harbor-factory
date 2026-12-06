# Add Custom Auto-Envvar Separators & Parameter Exclusion Lists to `click.Context`

## Objective
Enhance `click.Context` and `click.Option` environment variable auto-resolution so enterprise CLIs can configure custom namespace separators (such as `__`) and exclude sensitive parameters from automatic environment variable binding.

## Requirements
1. **Context Parameters & Inheritance:**
   - Add `envvar_separator: str | None = None` to `click.Context.__init__`. When omitted, inherit from `parent.envvar_separator` or default to `"_"`. Passing an empty string `""` must raise `ValueError`.
   - Add `auto_envvar_exclude: Collection[str] | None = None` to `click.Context.__init__`, stored as a `frozenset[str]`. When omitted, inherit from `parent.auto_envvar_exclude` or default to `frozenset()`.

2. **Separator Formatting:**
   - When expanding `auto_envvar_prefix` across parent/child subcommands, join segments with `ctx.envvar_separator` instead of a hardcoded `"_"` (e.g., `APP__DEPLOY__HOST` when `envvar_separator="__"`).
   - When resolving auto-envvar names in `Option.resolve_envvar_value` and displaying them in `Option.get_help_extra` (`show_envvar=True`), use `ctx.envvar_separator`.

3. **Exclusion Filtering & Precedence:**
   - If an option's parameter `name` is in `ctx.auto_envvar_exclude`, automatic envvar lookup MUST NOT read from `os.environ` and `show_envvar=True` MUST NOT display an auto-generated envvar name.
   - Explicit `envvar="EXPLICIT_VAR"` on an `Option` MUST still work even if the parameter name is in `auto_envvar_exclude`.
   - CLI arguments must continue taking precedence over environment variables.

## Edge Cases
- Child subcommands must inherit both `envvar_separator` and `auto_envvar_exclude` automatically from parent contexts unless explicitly overridden.
- Empty `envvar_separator=""` must fail fast with `ValueError`.
- Existing `auto_envvar_prefix` behavior with default `"_"` must remain 100% backwards-compatible.
