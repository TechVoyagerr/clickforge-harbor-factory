# Add Mutually Exclusive Option Support to `click.Option`

## Objective
Extend `click.Option` and `click.Command` in `pallets/click` so CLI authors can declare mutually exclusive options natively without writing custom `Option` subclasses.

## Requirements
1. **Option Parameter Declaration:**
   - Accept an optional keyword argument `mutually_exclusive_with: Sequence[str] | None = None` on `click.Option.__init__` (which also works through `@click.option(..., mutually_exclusive_with=[...])`).
   - Store the normalized names as a tuple on `Option.mutually_exclusive_with` (empty tuple `()` when unset).

2. **Runtime Conflict Enforcement:**
   - During `Command.parse_args`, after parameter parsing completes (and when `ctx.resilient_parsing` is `False`), check all `Option` instances that declare `mutually_exclusive_with`.
   - A parameter counts as explicitly supplied when `ctx.get_parameter_source(name)` is `ParameterSource.COMMANDLINE` or `ParameterSource.ENVIRONMENT`.
   - If an explicitly supplied option conflicts with another explicitly supplied option listed in `mutually_exclusive_with`, raise `click.UsageError` with the message:
     `Illegal usage: '<opt_a>' is mutually exclusive with '<opt_b>'.`
     where `<opt_a>` and `<opt_b>` are the primary option strings (e.g., `--json`, `--yaml`).

3. **Help Output Annotation:**
   - In `Option.get_help_record(ctx)`, if `mutually_exclusive_with` is non-empty, include `mutually exclusive with: <comma-separated names>` inside the bracketed help metadata (e.g., `[mutually exclusive with: yaml]`).

## Edge Cases
- Default values (`ParameterSource.DEFAULT`) MUST NOT trigger a mutual exclusion error when the conflicting option is passed explicitly.
- Symmetric conflict detection: if option `a` declares `mutually_exclusive_with=["b"]` and option `b` does not declare `a`, supplying both `--a` and `--b` must still raise `UsageError`.
- Environment variable values (`ParameterSource.ENVIRONMENT`) combined with a conflicting CLI option MUST raise `UsageError`.
- Self-references (an option listing its own parameter name) must be ignored and not cause false conflicts.
- All existing `click` behavior and tests must remain unaffected.
