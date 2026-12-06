# Add `before_invoke` and `after_invoke` Execution Lifecycle Hooks to `click.Command`

## Objective
Add structured pre- and post-execution lifecycle hooks (`before_invoke` and `after_invoke`) to `click.Command` so CLI applications can attach telemetry, authorization checks, or result post-processing cleanly without wrapping every command callback.

## Requirements
1. **Command Initialization & Attributes:**
   - Accept optional keyword arguments `before_invoke: Callable[[Context], Any] | None = None` and `after_invoke: Callable[[Context, Any], Any] | None = None` on `click.Command.__init__` (and consequently `@click.command(...)`).
   - Store them on `self.before_invoke` and `self.after_invoke`.

2. **Execution Semantics in `Command.invoke(ctx)`:**
   - If `self.before_invoke` is set, call `self.before_invoke(ctx)` immediately BEFORE invoking `self.callback`.
   - Execute `self.callback` (if present) and capture its return value `result`.
   - If `self.after_invoke` is set, call `self.after_invoke(ctx, result)` AFTER `self.callback` completes.
   - If `self.after_invoke` returns a non-`None` value, replace `result` with that transformed value; if it returns `None`, preserve the original callback return value.

3. **Introspection:**
   - Add `Command.get_lifecycle_hooks(self) -> dict[str, bool]` returning `{"before_invoke": self.before_invoke is not None, "after_invoke": self.after_invoke is not None}` without altering the existing `to_info_dict()` schema.

## Edge Cases
- When `--help` is passed or argument parsing fails, neither `before_invoke` nor `after_invoke` must execute.
- If `before_invoke` raises `click.Abort` or `click.ClickException`, `self.callback` and `self.after_invoke` must NOT execute.
- Works cleanly with `standalone_mode=False` so callers receive transformed return values.
