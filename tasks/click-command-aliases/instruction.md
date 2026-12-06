# Add First-Class Command Aliases to `click.Command` and `click.Group`

## Objective
Add native support for subcommand aliases in `click.Command` and `click.Group` so CLI tools can expose ergonomic short aliases (e.g., `d`, `dep` for `deploy`) with conflict detection and clean help formatting.

## Requirements
1. **Alias Declaration:**
   - Accept `aliases: Sequence[str] | None = None` on `click.Command.__init__` (available via `@click.command(aliases=[...])` and `@group.command(aliases=[...])`), stored as `Command.aliases: tuple[str, ...]`.
   - Accept an optional `aliases: Sequence[str] | None = None` parameter on `Group.add_command(cmd, name=None, aliases=None)` that merges with any aliases declared on `cmd`.

2. **Alias Dispatch & Canonical Listing:**
   - `Group.get_command(ctx, cmd_name)` must resolve both canonical command names and registered aliases to the target `Command`.
   - `Group.list_commands(ctx)` must continue returning ONLY canonical command names (aliases must not appear as separate duplicate commands).

3. **Help Formatting:**
   - In `Group.format_commands(ctx, formatter)`, commands with registered aliases must be displayed in the Commands section as `<name> (<alias1>, <alias2>)` with aliases sorted alphabetically (e.g., `deploy (d, dep)`).
   - Commands without aliases must render identically to existing Click behavior.

4. **Conflict Detection:**
   - Registering an alias that collides with an already-registered command name or another command's alias must raise `ValueError`.
   - Registering a new command whose canonical name collides with an existing alias must raise `ValueError`.

## Edge Cases
- Commands passed directly to `Group(commands=[cmd])` must have their `cmd.aliases` registered automatically.
- Invoking a command via an alias must still pass arguments and options identically to invoking it by canonical name.
- All existing Click group and command tests must continue passing without regression.
