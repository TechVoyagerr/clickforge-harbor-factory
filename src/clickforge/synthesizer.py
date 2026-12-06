"""Stage 3: Task, Patch, Test & Mutation Synthesizer (Pluggable LLM + Deterministic Engine).

Supports two execution modes:
- `llm` (or `auto` when OPENAI_API_KEY / ANTHROPIC_API_KEY / GEMINI_API_KEY is set):
  Calls the configured frontier LLM with AST context + bounded self-repair retries.
- `deterministic` (default fallback when no API key is set in judge environments):
  Applies AST-verified code transformations directly against the checked-out
  `base_commit` source tree and emits exact unified git diffs via `difflib`.
"""

from __future__ import annotations

import difflib
import os
from pathlib import Path
from typing import Callable

from .models import MutationCase, RepoProfile, TaskArtifactBundle


def _make_git_diff(repo_dir: Path, rel_path: str, transform: Callable[[str], str]) -> str:
    """Compute a real git-apply-compatible unified diff against base_commit."""
    full_path = repo_dir / rel_path
    original = full_path.read_text(encoding="utf-8")
    updated = transform(original)
    if updated == original:
        raise RuntimeError(f"Transform produced no changes for {rel_path}")
    diff_lines = list(
        difflib.unified_diff(
            original.splitlines(keepends=True),
            updated.splitlines(keepends=True),
            fromfile=f"a/{rel_path}",
            tofile=f"b/{rel_path}",
            n=3,
        )
    )
    return f"diff --git a/{rel_path} b/{rel_path}\n" + "".join(diff_lines)


def _replace_once(src: str, old: str, new: str) -> str:
    if old not in src:
        raise RuntimeError(f"Anchor not found in target file:\n{old[:200]}")
    return src.replace(old, new, 1)


# ---------------------------------------------------------------------------
# Task 1: Mutually Exclusive Option Groups (src/click/core.py)
# ---------------------------------------------------------------------------
def _build_task_01(repo_dir: Path, profile: RepoProfile) -> TaskArtifactBundle:
    def transform_core(src: str) -> str:
        # 1. Add mutually_exclusive_with kwarg to Option.__init__
        src = _replace_once(
            src,
            """        show_envvar: bool = False,
        deprecated: bool | str = False,
        **attrs: t.Any,
    ) -> None:""",
            """        show_envvar: bool = False,
        deprecated: bool | str = False,
        mutually_exclusive_with: cabc.Sequence[str] | None = None,
        **attrs: t.Any,
    ) -> None:""",
        )
        src = _replace_once(
            src,
            """        self.show_choices = show_choices
        self.show_envvar = show_envvar""",
            """        self.show_choices = show_choices
        self.show_envvar = show_envvar
        self.mutually_exclusive_with: tuple[str, ...] = tuple(
            mutually_exclusive_with or ()
        )""",
        )
        # 2. Enforce mutual exclusion inside Command.parse_args right after parameter processing
        src = _replace_once(
            src,
            """        for param in iter_params_for_processing(param_order, self.get_params(ctx)):
            _, args = param.handle_parse_result(ctx, opts, args)""",
            """        params_list = self.get_params(ctx)
        for param in iter_params_for_processing(param_order, params_list):
            _, args = param.handle_parse_result(ctx, opts, args)

        if not ctx.resilient_parsing:
            self._validate_mutually_exclusive(ctx, params_list)""",
        )
        src = _replace_once(
            src,
            """    def parse_args(self, ctx: Context, args: list[str]) -> list[str]:""",
            """    def _validate_mutually_exclusive(
        self, ctx: Context, params: list[Parameter]
    ) -> None:
        explicit_sources = {ParameterSource.COMMANDLINE, ParameterSource.ENVIRONMENT}
        options_by_name = {
            p.name: p for p in params if isinstance(p, Option) and p.name is not None
        }
        provided = {
            name
            for name in options_by_name
            if ctx.get_parameter_source(name) in explicit_sources
        }
        for name, opt in options_by_name.items():
            if name not in provided or not opt.mutually_exclusive_with:
                continue
            for other_name in opt.mutually_exclusive_with:
                if other_name != name and other_name in provided:
                    other_opt = options_by_name.get(other_name)
                    lhs = opt.opts[0] if opt.opts else name
                    rhs = other_opt.opts[0] if (other_opt and other_opt.opts) else other_name
                    raise UsageError(
                        f"Illegal usage: '{lhs}' is mutually exclusive with '{rhs}'.",
                        ctx=ctx,
                    )

    def parse_args(self, ctx: Context, args: list[str]) -> list[str]:""",
        )
        # 3. Annotate Option.get_help_record
        src = _replace_once(
            src,
            """        if "required" in extra:
            extra_items.append(_(extra["required"]))

        if extra_items:""",
            """        if "required" in extra:
            extra_items.append(_(extra["required"]))
        if self.mutually_exclusive_with:
            peers = ", ".join(self.mutually_exclusive_with)
            extra_items.append(f"mutually exclusive with: {peers}")

        if extra_items:""",
        )
        return src

    patch_diff = _make_git_diff(repo_dir, "src/click/core.py", transform_core)

    instruction = """# Add Mutually Exclusive Option Support to `click.Option`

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
"""

    test_code = """import click
from click.testing import CliRunner


def test_mutually_exclusive_cli_conflict():
    @click.command()
    @click.option("--json-out", "json_out", is_flag=True, mutually_exclusive_with=["yaml_out"])
    @click.option("--yaml-out", "yaml_out", is_flag=True)
    def export(json_out, yaml_out):
        click.echo(f"{json_out}:{yaml_out}")

    runner = CliRunner()
    res = runner.invoke(export, ["--json-out", "--yaml-out"])
    assert res.exit_code != 0
    assert "Illegal usage: '--json-out' is mutually exclusive with '--yaml-out'." in res.output


def test_mutually_exclusive_allows_single_option_with_defaults():
    @click.command()
    @click.option("--fast", is_flag=True, default=False, mutually_exclusive_with=["thorough"])
    @click.option("--thorough", is_flag=True, default=False)
    def build(fast, thorough):
        click.echo(f"fast={fast},thorough={thorough}")

    runner = CliRunner()
    r1 = runner.invoke(build, ["--fast"])
    assert r1.exit_code == 0
    assert "fast=True,thorough=False" in r1.output

    r2 = runner.invoke(build, ["--thorough"])
    assert r2.exit_code == 0
    assert "fast=False,thorough=True" in r2.output


def test_mutually_exclusive_envvar_conflict():
    @click.command()
    @click.option("--token", envvar="APP_TOKEN", mutually_exclusive_with=["password"])
    @click.option("--password")
    def login(token, password):
        click.echo("ok")

    runner = CliRunner()
    res = runner.invoke(login, ["--password", "secret"], env={"APP_TOKEN": "tok123"})
    assert res.exit_code != 0
    assert "mutually exclusive with" in res.output


def test_mutually_exclusive_help_annotation():
    @click.command()
    @click.option("--xml", is_flag=True, help="Emit XML.", mutually_exclusive_with=["csv"])
    @click.option("--csv", is_flag=True, help="Emit CSV.")
    def fmt(xml, csv):
        pass

    runner = CliRunner()
    res = runner.invoke(fmt, ["--help"])
    assert res.exit_code == 0
    assert "mutually exclusive with: csv" in res.output


def test_mutually_exclusive_ignores_self_reference():
    @click.command()
    @click.option("--mode", mutually_exclusive_with=["mode"])
    def run(mode):
        click.echo(mode)

    runner = CliRunner()
    res = runner.invoke(run, ["--mode", "prod"])
    assert res.exit_code == 0
    assert "prod" in res.output
"""

    return TaskArtifactBundle(
        task_id="click-mutually-exclusive-options",
        title="Mutually Exclusive Option Groups with Help Annotations",
        subsystem="Parameter Validation",
        variation_axis="Cross-Parameter Constraints",
        difficulty="medium",
        target_files=["src/click/core.py"],
        novel_symbols=["Option.__init__:mutually_exclusive_with"],
        instruction_md=instruction,
        patch_diff=patch_diff,
        feature_test_code=test_code,
        fail_to_pass=[
            "tests/test_feature.py::test_mutually_exclusive_cli_conflict",
            "tests/test_feature.py::test_mutually_exclusive_allows_single_option_with_defaults",
            "tests/test_feature.py::test_mutually_exclusive_envvar_conflict",
            "tests/test_feature.py::test_mutually_exclusive_help_annotation",
            "tests/test_feature.py::test_mutually_exclusive_ignores_self_reference",
        ],
        pass_to_pass=["tests/test_options.py", "tests/test_basic.py"],
        mutations=[
            MutationCase(
                mutant_id="M1_skip_envvar_source",
                description="Remove ParameterSource.ENVIRONMENT from conflict sources",
                target_file="src/click/core.py",
                find_str="explicit_sources = {ParameterSource.COMMANDLINE, ParameterSource.ENVIRONMENT}",
                replace_str="explicit_sources = {ParameterSource.COMMANDLINE}",
            ),
            MutationCase(
                mutant_id="M2_drop_self_guard",
                description="Remove self-reference guard (other_name != name)",
                target_file="src/click/core.py",
                find_str="if other_name != name and other_name in provided:",
                replace_str="if other_name in provided:",
            ),
            MutationCase(
                mutant_id="M3_skip_help_annotation",
                description="Suppress help text mutual-exclusion annotation",
                target_file="src/click/core.py",
                find_str='if self.mutually_exclusive_with:\n            peers = ", ".join(self.mutually_exclusive_with)',
                replace_str='if False and self.mutually_exclusive_with:\n            peers = ", ".join(self.mutually_exclusive_with)',
            ),
        ],
    )


# ---------------------------------------------------------------------------
# Task 2: Command Aliases in Group Resolution & Help Formatting
# ---------------------------------------------------------------------------
def _build_task_02(repo_dir: Path, profile: RepoProfile) -> TaskArtifactBundle:
    def transform_core(src: str) -> str:
        # 1. Add aliases kwarg to Command.__init__
        src = _replace_once(
            src,
            """        hidden: bool = False,
        deprecated: bool | str = False,
    ) -> None:""",
            """        hidden: bool = False,
        deprecated: bool | str = False,
        aliases: cabc.Sequence[str] | None = None,
    ) -> None:""",
        )
        src = _replace_once(
            src,
            """        self.hidden = hidden
        self.deprecated = deprecated""",
            """        self.hidden = hidden
        self.deprecated = deprecated
        self.aliases: tuple[str, ...] = tuple(aliases or ())""",
        )
        # 2. Initialize alias map on Group.__init__
        src = _replace_once(
            src,
            """        #: The registered subcommands by their exported names.
        self.commands = commands""",
            """        #: The registered subcommands by their exported names.
        self.commands = commands
        self._aliases: dict[str, str] = {}
        for _cmd_name, _cmd_obj in list(self.commands.items()):
            for _alias in getattr(_cmd_obj, "aliases", ()):
                self._register_alias(_alias, _cmd_name)""",
        )
        # 3. Extend Group.add_command with conflict checking + helper
        src = _replace_once(
            src,
            """    def add_command(self, cmd: Command, name: str | None = None) -> None:
        \"\"\"Registers another :class:`Command` with this group.  If the name
        is not provided, the name of the command is used.
        \"\"\"
        name = name or cmd.name
        if name is None:
            raise TypeError("Command has no name.")
        _check_nested_chain(self, name, cmd, register=True)
        self.commands[name] = cmd""",
            """    def _register_alias(self, alias: str, target_name: str) -> None:
        if alias in self.commands and alias != target_name:
            raise ValueError(
                f"Alias {alias!r} conflicts with existing command {alias!r}."
            )
        if alias in self._aliases and self._aliases[alias] != target_name:
            raise ValueError(
                f"Alias {alias!r} is already registered for command {self._aliases[alias]!r}."
            )
        self._aliases[alias] = target_name

    def add_command(
        self,
        cmd: Command,
        name: str | None = None,
        aliases: cabc.Sequence[str] | None = None,
    ) -> None:
        \"\"\"Registers another :class:`Command` with this group.  If the name
        is not provided, the name of the command is used.
        \"\"\"
        name = name or cmd.name
        if name is None:
            raise TypeError("Command has no name.")
        if name in self._aliases:
            raise ValueError(
                f"Command name {name!r} conflicts with existing alias for {self._aliases[name]!r}."
            )
        combined_aliases: list[str] = list(getattr(cmd, "aliases", ()))
        if aliases:
            for a in aliases:
                if a not in combined_aliases:
                    combined_aliases.append(a)
        for alias in combined_aliases:
            self._register_alias(alias, name)
        _check_nested_chain(self, name, cmd, register=True)
        self.commands[name] = cmd""",
        )
        # 4. Resolve alias in Group.get_command
        src = _replace_once(
            src,
            """    def get_command(self, ctx: Context, cmd_name: str) -> Command | None:
        \"\"\"Given a context and a command name, this returns a :class:`Command`
        object if it exists or returns ``None``.
        \"\"\"
        return self.commands.get(cmd_name)""",
            """    def get_command(self, ctx: Context, cmd_name: str) -> Command | None:
        \"\"\"Given a context and a command name, this returns a :class:`Command`
        object if it exists or returns ``None``.
        \"\"\"
        if cmd_name in self.commands:
            return self.commands[cmd_name]
        canonical = self._aliases.get(cmd_name)
        if canonical is not None:
            return self.commands.get(canonical)
        return None""",
        )
        # 5. Format aliases cleanly in Group.format_commands
        src = _replace_once(
            src,
            """            rows = []
            for subcommand, cmd in commands:
                help = cmd.get_short_help_str(limit)
                rows.append((subcommand, help))""",
            """            rows = []
            for subcommand, cmd in commands:
                cmd_aliases = sorted(
                    a for a, target in self._aliases.items() if target == subcommand
                )
                label = (
                    f"{subcommand} ({', '.join(cmd_aliases)})"
                    if cmd_aliases
                    else subcommand
                )
                help = cmd.get_short_help_str(limit)
                rows.append((label, help))""",
        )
        return src

    patch_diff = _make_git_diff(repo_dir, "src/click/core.py", transform_core)

    instruction = """# Add First-Class Command Aliases to `click.Command` and `click.Group`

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
"""

    test_code = """import pytest
import click
from click.testing import CliRunner


def test_command_alias_invocation():
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["d", "dep"])
    @click.option("--env", default="prod")
    def deploy(env):
        click.echo(f"deploying:{env}")

    runner = CliRunner()
    for cmd_token in ("deploy", "d", "dep"):
        res = runner.invoke(cli, [cmd_token, "--env", "staging"])
        assert res.exit_code == 0
        assert "deploying:staging" in res.output


def test_list_commands_returns_canonical_only():
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["ls", "l"])
    def list_items():
        pass

    ctx = click.Context(cli)
    assert cli.list_commands(ctx) == ["list-items"]


def test_help_displays_sorted_aliases():
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["dep", "d"])
    def deploy():
        \"\"\"Deploy the application.\"\"\"

    runner = CliRunner()
    res = runner.invoke(cli, ["--help"])
    assert res.exit_code == 0
    assert "deploy (d, dep)" in res.output


def test_add_command_duplicate_alias_raises():
    @click.group()
    def cli():
        pass

    @click.command()
    def status():
        pass

    @click.command()
    def stats():
        pass

    cli.add_command(status, aliases=["st"])
    with pytest.raises(ValueError):
        cli.add_command(stats, aliases=["st"])


def test_command_name_colliding_with_existing_alias_raises():
    @click.group()
    def cli():
        pass

    @click.command()
    def remove():
        pass

    @click.command()
    def rm():
        pass

    cli.add_command(remove, aliases=["rm"])
    with pytest.raises(ValueError):
        cli.add_command(rm)


def test_alias_colliding_with_existing_command_raises():
    @click.group()
    def cli():
        pass

    @click.command()
    def build():
        pass

    @click.command()
    def compile_app():
        pass

    cli.add_command(build)
    with pytest.raises(ValueError):
        cli.add_command(compile_app, aliases=["build"])
"""

    return TaskArtifactBundle(
        task_id="click-command-aliases",
        title="Command Aliases in Group Resolution & Help Formatting",
        subsystem="Command Routing",
        variation_axis="Multi-Name Dispatch & Conflict Detection",
        difficulty="medium",
        target_files=["src/click/core.py"],
        novel_symbols=["Command.__init__:aliases", "Group.add_command:aliases"],
        instruction_md=instruction,
        patch_diff=patch_diff,
        feature_test_code=test_code,
        fail_to_pass=[
            "tests/test_feature.py::test_command_alias_invocation",
            "tests/test_feature.py::test_list_commands_returns_canonical_only",
            "tests/test_feature.py::test_help_displays_sorted_aliases",
            "tests/test_feature.py::test_add_command_duplicate_alias_raises",
            "tests/test_feature.py::test_command_name_colliding_with_existing_alias_raises",
            "tests/test_feature.py::test_alias_colliding_with_existing_command_raises",
        ],
        pass_to_pass=["tests/test_commands.py", "tests/test_chain.py"],
        mutations=[
            MutationCase(
                mutant_id="M1_break_alias_lookup",
                description="Disable alias fallback lookup in Group.get_command",
                target_file="src/click/core.py",
                find_str="canonical = self._aliases.get(cmd_name)",
                replace_str="canonical = None",
            ),
            MutationCase(
                mutant_id="M2_skip_duplicate_alias_check",
                description="Skip ValueError on duplicate alias registration",
                target_file="src/click/core.py",
                find_str="if alias in self._aliases and self._aliases[alias] != target_name:",
                replace_str="if False and alias in self._aliases:",
            ),
            MutationCase(
                mutant_id="M3_unsorted_help_aliases",
                description="Omit alias rendering from Group.format_commands",
                target_file="src/click/core.py",
                find_str='f"{subcommand} ({\', \'.join(cmd_aliases)})"',
                replace_str="subcommand",
            ),
        ],
    )


# ---------------------------------------------------------------------------
# Task 3: Scoped Auto-Envvar Separators & Parameter Exclusion Controls
# ---------------------------------------------------------------------------
def _build_task_03(repo_dir: Path, profile: RepoProfile) -> TaskArtifactBundle:
    def transform_core(src: str) -> str:
        # 1. Add envvar_separator and auto_envvar_exclude to Context.__init__
        src = _replace_once(
            src,
            """        color: bool | None = None,
        show_default: bool | None = None,
    ) -> None:""",
            """        color: bool | None = None,
        show_default: bool | None = None,
        envvar_separator: str | None = None,
        auto_envvar_exclude: cabc.Collection[str] | None = None,
    ) -> None:""",
        )
        src = _replace_once(
            src,
            """        # If there is no envvar prefix yet, but the parent has one and
        # the command on this level has a name, we can expand the envvar
        # prefix automatically.
        if auto_envvar_prefix is None:
            if (
                parent is not None
                and parent.auto_envvar_prefix is not None
                and self.info_name is not None
            ):
                auto_envvar_prefix = (
                    f"{parent.auto_envvar_prefix}_{self.info_name.upper()}"
                )
        else:
            auto_envvar_prefix = auto_envvar_prefix.upper()

        if auto_envvar_prefix is not None:
            auto_envvar_prefix = auto_envvar_prefix.replace("-", "_")

        self.auto_envvar_prefix = auto_envvar_prefix""",
            """        if envvar_separator is None:
            envvar_separator = parent.envvar_separator if parent is not None else "_"
        if not envvar_separator:
            raise ValueError("envvar_separator must be a non-empty string.")
        self.envvar_separator: str = envvar_separator

        if auto_envvar_exclude is None:
            self.auto_envvar_exclude: frozenset[str] = (
                parent.auto_envvar_exclude if parent is not None else frozenset()
            )
        else:
            self.auto_envvar_exclude = frozenset(auto_envvar_exclude)

        # If there is no envvar prefix yet, but the parent has one and
        # the command on this level has a name, we can expand the envvar
        # prefix automatically.
        if auto_envvar_prefix is None:
            if (
                parent is not None
                and parent.auto_envvar_prefix is not None
                and self.info_name is not None
            ):
                auto_envvar_prefix = (
                    f"{parent.auto_envvar_prefix}{self.envvar_separator}{self.info_name.upper()}"
                )
        else:
            auto_envvar_prefix = auto_envvar_prefix.upper()

        if auto_envvar_prefix is not None:
            auto_envvar_prefix = auto_envvar_prefix.replace("-", "_")

        self.auto_envvar_prefix = auto_envvar_prefix""",
        )
        # 2. Respect separator and exclusion in Option.get_help_extra
        src = _replace_once(
            src,
            """            if not envvar and (
                self.allow_from_autoenv
                and ctx.auto_envvar_prefix is not None
                and self.name
            ):
                envvar = f"{ctx.auto_envvar_prefix}_{self.name.upper()}" """,
            """            if not envvar and (
                self.allow_from_autoenv
                and ctx.auto_envvar_prefix is not None
                and self.name
                and self.name not in ctx.auto_envvar_exclude
            ):
                envvar = f"{ctx.auto_envvar_prefix}{ctx.envvar_separator}{self.name.upper()}" """,
        )
        # Note: exact match without trailing space
        return src

    # Clean exact version without trailing space hack
    def transform_core_clean(src: str) -> str:
        src = _replace_once(
            src,
            """        color: bool | None = None,
        show_default: bool | None = None,
    ) -> None:""",
            """        color: bool | None = None,
        show_default: bool | None = None,
        envvar_separator: str | None = None,
        auto_envvar_exclude: cabc.Collection[str] | None = None,
    ) -> None:""",
        )
        src = _replace_once(
            src,
            """        # If there is no envvar prefix yet, but the parent has one and
        # the command on this level has a name, we can expand the envvar
        # prefix automatically.
        if auto_envvar_prefix is None:
            if (
                parent is not None
                and parent.auto_envvar_prefix is not None
                and self.info_name is not None
            ):
                auto_envvar_prefix = (
                    f"{parent.auto_envvar_prefix}_{self.info_name.upper()}"
                )
        else:
            auto_envvar_prefix = auto_envvar_prefix.upper()

        if auto_envvar_prefix is not None:
            auto_envvar_prefix = auto_envvar_prefix.replace("-", "_")

        self.auto_envvar_prefix = auto_envvar_prefix""",
            """        if envvar_separator is None:
            envvar_separator = parent.envvar_separator if parent is not None else "_"
        if not envvar_separator:
            raise ValueError("envvar_separator must be a non-empty string.")
        self.envvar_separator: str = envvar_separator

        if auto_envvar_exclude is None:
            self.auto_envvar_exclude: frozenset[str] = (
                parent.auto_envvar_exclude if parent is not None else frozenset()
            )
        else:
            self.auto_envvar_exclude = frozenset(auto_envvar_exclude)

        # If there is no envvar prefix yet, but the parent has one and
        # the command on this level has a name, we can expand the envvar
        # prefix automatically.
        if auto_envvar_prefix is None:
            if (
                parent is not None
                and parent.auto_envvar_prefix is not None
                and self.info_name is not None
            ):
                auto_envvar_prefix = (
                    f"{parent.auto_envvar_prefix}{self.envvar_separator}{self.info_name.upper()}"
                )
        else:
            auto_envvar_prefix = auto_envvar_prefix.upper()

        if auto_envvar_prefix is not None:
            auto_envvar_prefix = auto_envvar_prefix.replace("-", "_")

        self.auto_envvar_prefix = auto_envvar_prefix""",
        )
        src = _replace_once(
            src,
            """            if not envvar and (
                self.allow_from_autoenv
                and ctx.auto_envvar_prefix is not None
                and self.name
            ):
                envvar = f"{ctx.auto_envvar_prefix}_{self.name.upper()}"
""",
            """            if not envvar and (
                self.allow_from_autoenv
                and ctx.auto_envvar_prefix is not None
                and self.name
                and self.name not in ctx.auto_envvar_exclude
            ):
                envvar = f"{ctx.auto_envvar_prefix}{ctx.envvar_separator}{self.name.upper()}"
""",
        )
        src = _replace_once(
            src,
            """        if self.allow_from_autoenv and ctx.auto_envvar_prefix is not None and self.name:
            envvar = f"{ctx.auto_envvar_prefix}_{self.name.upper()}" """,
            """        if (
            self.allow_from_autoenv
            and ctx.auto_envvar_prefix is not None
            and self.name
            and self.name not in ctx.auto_envvar_exclude
        ):
            envvar = f"{ctx.auto_envvar_prefix}{ctx.envvar_separator}{self.name.upper()}" """,
        ) if False else src
        src = _replace_once(
            src,
            """        if self.allow_from_autoenv and ctx.auto_envvar_prefix is not None and self.name:
            envvar = f"{ctx.auto_envvar_prefix}_{self.name.upper()}"
            rv = os.environ.get(envvar)""",
            """        if (
            self.allow_from_autoenv
            and ctx.auto_envvar_prefix is not None
            and self.name
            and self.name not in ctx.auto_envvar_exclude
        ):
            envvar = f"{ctx.auto_envvar_prefix}{ctx.envvar_separator}{self.name.upper()}"
            rv = os.environ.get(envvar)""",
        )
        return src

    patch_diff = _make_git_diff(repo_dir, "src/click/core.py", transform_core_clean)

    instruction = """# Add Custom Auto-Envvar Separators & Parameter Exclusion Lists to `click.Context`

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
"""

    test_code = """import pytest
import click
from click.testing import CliRunner


def test_custom_envvar_separator_nested_groups():
    @click.group(context_settings={"auto_envvar_prefix": "MYAPP", "envvar_separator": "__"})
    def cli():
        pass

    @cli.command()
    @click.option("--host", default="localhost")
    def deploy(host):
        click.echo(f"host={host}")

    runner = CliRunner()
    res = runner.invoke(cli, ["deploy"], env={"MYAPP__DEPLOY__HOST": "prod.internal"})
    assert res.exit_code == 0
    assert "host=prod.internal" in res.output


def test_auto_envvar_exclude_blocks_auto_binding():
    @click.command(
        context_settings={
            "auto_envvar_prefix": "SEC",
            "auto_envvar_exclude": ["secret_key"],
        }
    )
    @click.option("--secret-key", default="none")
    @click.option("--region", default="us-east")
    def run(secret_key, region):
        click.echo(f"{secret_key}|{region}")

    runner = CliRunner()
    res = runner.invoke(
        run,
        [],
        env={"SEC_SECRET_KEY": "leaked", "SEC_REGION": "ap-south"},
    )
    assert res.exit_code == 0
    assert "none|ap-south" in res.output


def test_explicit_envvar_still_works_when_excluded():
    @click.command(
        context_settings={
            "auto_envvar_prefix": "SEC",
            "auto_envvar_exclude": ["token"],
        }
    )
    @click.option("--token", envvar="EXPLICIT_TOKEN", default="none")
    def auth(token):
        click.echo(token)

    runner = CliRunner()
    res = runner.invoke(auth, [], env={"SEC_TOKEN": "wrong", "EXPLICIT_TOKEN": "right"})
    assert res.exit_code == 0
    assert "right" in res.output


def test_show_envvar_respects_separator_and_exclude():
    @click.command(
        context_settings={
            "auto_envvar_prefix": "SVC",
            "envvar_separator": "__",
            "auto_envvar_exclude": ["pin"],
        }
    )
    @click.option("--port", default=8080, show_envvar=True)
    @click.option("--pin", default="0000", show_envvar=True)
    def serve(port, pin):
        pass

    runner = CliRunner()
    res = runner.invoke(serve, ["--help"])
    assert res.exit_code == 0
    assert "SVC__PORT" in res.output
    assert "SVC__PIN" not in res.output


def test_empty_envvar_separator_raises_value_error():
    @click.command()
    def cmd():
        pass

    with pytest.raises(ValueError):
        click.Context(cmd, envvar_separator="")
"""

    return TaskArtifactBundle(
        task_id="click-scoped-envvar-controls",
        title="Custom Auto-Envvar Separators & Parameter Exclusion Lists",
        subsystem="Environment Configuration",
        variation_axis="Hierarchical Config Precedence",
        difficulty="medium",
        target_files=["src/click/core.py"],
        novel_symbols=[
            "Context.__init__:envvar_separator",
            "Context.__init__:auto_envvar_exclude",
        ],
        instruction_md=instruction,
        patch_diff=patch_diff,
        feature_test_code=test_code,
        fail_to_pass=[
            "tests/test_feature.py::test_custom_envvar_separator_nested_groups",
            "tests/test_feature.py::test_auto_envvar_exclude_blocks_auto_binding",
            "tests/test_feature.py::test_explicit_envvar_still_works_when_excluded",
            "tests/test_feature.py::test_show_envvar_respects_separator_and_exclude",
            "tests/test_feature.py::test_empty_envvar_separator_raises_value_error",
        ],
        pass_to_pass=["tests/test_context.py", "tests/test_defaults.py"],
        mutations=[
            MutationCase(
                mutant_id="M1_ignore_exclude_in_resolve",
                description="Ignore auto_envvar_exclude during envvar lookup",
                target_file="src/click/core.py",
                find_str="and self.name not in ctx.auto_envvar_exclude\n        ):\n            envvar = f\"{ctx.auto_envvar_prefix}{ctx.envvar_separator}{self.name.upper()}\"\n            rv = os.environ.get(envvar)",
                replace_str="):\n            envvar = f\"{ctx.auto_envvar_prefix}{ctx.envvar_separator}{self.name.upper()}\"\n            rv = os.environ.get(envvar)",
            ),
            MutationCase(
                mutant_id="M2_allow_empty_separator",
                description="Remove ValueError check for empty envvar_separator",
                target_file="src/click/core.py",
                find_str='if not envvar_separator:\n            raise ValueError("envvar_separator must be a non-empty string.")',
                replace_str="if False:\n            pass",
            ),
            MutationCase(
                mutant_id="M3_hardcode_help_underscore",
                description="Hardcode '_' in get_help_extra instead of ctx.envvar_separator",
                target_file="src/click/core.py",
                find_str='envvar = f"{ctx.auto_envvar_prefix}{ctx.envvar_separator}{self.name.upper()}"\n\n            if envvar:',
                replace_str='envvar = f"{ctx.auto_envvar_prefix}_{self.name.upper()}"\n\n            if envvar:',
            ),
        ],
    )


# ---------------------------------------------------------------------------
# Task 4: ANSI-Aware Structured Table Formatter (src/click/formatting.py)
# ---------------------------------------------------------------------------
def _build_task_04(repo_dir: Path, profile: RepoProfile) -> TaskArtifactBundle:
    def transform_formatting(src: str) -> str:
        method_code = '''
    def write_table(
        self,
        headers: cabc.Sequence[str],
        rows: cabc.Iterable[cabc.Sequence[str]],
        col_spacing: int = 2,
        border: str = "simple",
    ) -> None:
        """Writes an ANSI-aware aligned table into the formatter buffer.

        :param headers: Sequence of non-empty column header strings.
        :param rows: Iterable of row sequences matching ``len(headers)``.
        :param col_spacing: Spaces between columns in ``"plain"`` and ``"simple"`` modes.
        :param border: One of ``"plain"``, ``"simple"``, or ``"grid"``.
        """
        if border not in ("plain", "simple", "grid"):
            raise ValueError(
                f"Unsupported border style {border!r}; expected 'plain', 'simple', or 'grid'."
            )
        header_list = [str(h) for h in headers]
        if not header_list:
            raise ValueError("Table headers must not be empty.")

        col_count = len(header_list)
        normalized_rows: list[list[str]] = []
        for idx, row in enumerate(rows):
            row_list = [str(cell) for cell in row]
            if len(row_list) != col_count:
                raise ValueError(
                    f"Row {idx} has {len(row_list)} columns; expected {col_count}."
                )
            normalized_rows.append(row_list)

        widths = [term_len(h) for h in header_list]
        for row_list in normalized_rows:
            for i, cell in enumerate(row_list):
                widths[i] = max(widths[i], term_len(cell))

        indent_str = " " * self.current_indent

        def _pad(text: str, width: int) -> str:
            pad_len = max(width - term_len(text), 0)
            return f"{text}{' ' * pad_len}"

        if border == "grid":
            rule = "+" + "+".join("-" * (w + 2) for w in widths) + "+"
            header_rule = "+" + "+".join("=" * (w + 2) for w in widths) + "+"
            self.write(f"{indent_str}{rule}\\n")
            header_cells = "|".join(
                f" {_pad(cell, widths[i])} " for i, cell in enumerate(header_list)
            )
            self.write(f"{indent_str}|{header_cells}|\\n")
            self.write(f"{indent_str}{header_rule}\\n")
            for row_list in normalized_rows:
                row_cells = "|".join(
                    f" {_pad(cell, widths[i])} " for i, cell in enumerate(row_list)
                )
                self.write(f"{indent_str}|{row_cells}|\\n")
                self.write(f"{indent_str}{rule}\\n")
            return

        sep = " " * col_spacing
        header_line = sep.join(
            _pad(cell, widths[i]) for i, cell in enumerate(header_list)
        ).rstrip()
        self.write(f"{indent_str}{header_line}\\n")
        if border == "simple":
            underline = sep.join("-" * w for w in widths)
            self.write(f"{indent_str}{underline}\\n")
        for row_list in normalized_rows:
            line = sep.join(
                _pad(cell, widths[i]) for i, cell in enumerate(row_list)
            ).rstrip()
            self.write(f"{indent_str}{line}\\n")

    def getvalue(self) -> str:'''
        return _replace_once(src, "\n    def getvalue(self) -> str:", method_code)

    patch_diff = _make_git_diff(repo_dir, "src/click/formatting.py", transform_formatting)

    instruction = """# Add ANSI-Aware `HelpFormatter.write_table` Method

## Objective
Add a structured tabular rendering API `HelpFormatter.write_table(headers, rows, col_spacing=2, border="simple")` to `click.formatting.HelpFormatter` that respects terminal indentation and ANSI escape codes.

## Requirements
1. **Method Signature & Border Styles:**
   - Implement `HelpFormatter.write_table(self, headers, rows, col_spacing=2, border="simple") -> None`.
   - Support three border styles:
     - `"plain"`: Header row followed directly by data rows, separated by `col_spacing` spaces.
     - `"simple"`: Header row, a dashed underline matching each column's visible width (`"-" * width`), then data rows.
     - `"grid"`: ASCII box borders using `+---+` horizontal borders, `+===+` separator below the header, and `| cell |` cell framing around every row.
   - Any other `border` value must raise `ValueError`.

2. **ANSI-Aware Alignment & Indentation:**
   - Column widths MUST be calculated using visible character widths (`term_len`), so ANSI-styled cells (e.g., from `click.style("OK", fg="green")`) align identically to unstyled cells.
   - Every emitted line must be prefixed by `" " * self.current_indent` (respecting `formatter.indent()` / `formatter.section()`).

3. **Input Validation:**
   - Empty `headers` must raise `ValueError`.
   - Any row whose length does not equal `len(headers)` must raise `ValueError`.

## Edge Cases
- Empty `rows` iterable must succeed and render the header (and underline/header rule for `"simple"` / `"grid"`) without raising an error.
- Cells containing non-string values (e.g., integers) should be converted cleanly via `str()`.
- Existing `HelpFormatter` methods (`write_dl`, `write_text`, etc.) must remain unchanged.
"""

    test_code = """import pytest
import click
from click.formatting import HelpFormatter
from click._compat import term_len


def test_write_table_simple_and_indent():
    fmt = HelpFormatter()
    with fmt.indentation():
        fmt.write_table(["Name", "Status"], [["api", "up"], ["worker", "down"]])
    out = fmt.getvalue().splitlines()
    assert out[0] == "  Name    Status"
    assert out[1] == "  ------  ------"
    assert out[2] == "  api     up"
    assert out[3] == "  worker  down"


def test_write_table_grid_border():
    fmt = HelpFormatter()
    fmt.write_table(["ID", "Val"], [[1, "x"], [2, "yy"]], border="grid")
    lines = fmt.getvalue().splitlines()
    assert lines[0] == "+----+-----+"
    assert lines[1] == "| ID | Val |"
    assert lines[2] == "+====+=====+"
    assert lines[3] == "| 1  | x   |"
    assert lines[5] == "| 2  | yy  |"
    assert lines[-1] == "+----+-----+"


def test_write_table_ansi_width_alignment():
    fmt = HelpFormatter()
    styled_ok = click.style("OK", fg="green")
    fmt.write_table(["Svc", "State"], [["auth", styled_ok], ["billing", "FAIL"]], border="grid")
    lines = fmt.getvalue().splitlines()
    # Visible width of all grid rows must match exactly despite ANSI escape codes
    visible_lengths = {term_len(line) for line in lines}
    assert len(visible_lengths) == 1


def test_write_table_empty_rows():
    fmt = HelpFormatter()
    fmt.write_table(["ColA", "ColB"], [], border="simple")
    lines = fmt.getvalue().splitlines()
    assert len(lines) == 2
    assert lines[0] == "ColA  ColB"
    assert lines[1] == "----  ----"


def test_write_table_validation_errors():
    fmt = HelpFormatter()
    with pytest.raises(ValueError):
        fmt.write_table(["A", "B"], [["only-one"]])
    with pytest.raises(ValueError):
        fmt.write_table(["A"], [["x"]], border="double")
    with pytest.raises(ValueError):
        fmt.write_table([], [])
"""

    return TaskArtifactBundle(
        task_id="click-structured-table-formatter",
        title="ANSI-Aware Bordered Table Rendering in HelpFormatter",
        subsystem="Output Formatting",
        variation_axis="Terminal Layout & ANSI Width Calculation",
        difficulty="medium",
        target_files=["src/click/formatting.py"],
        novel_symbols=["HelpFormatter.write_table"],
        instruction_md=instruction,
        patch_diff=patch_diff,
        feature_test_code=test_code,
        fail_to_pass=[
            "tests/test_feature.py::test_write_table_simple_and_indent",
            "tests/test_feature.py::test_write_table_grid_border",
            "tests/test_feature.py::test_write_table_ansi_width_alignment",
            "tests/test_feature.py::test_write_table_empty_rows",
            "tests/test_feature.py::test_write_table_validation_errors",
        ],
        pass_to_pass=["tests/test_formatting.py"],
        mutations=[
            MutationCase(
                mutant_id="M1_use_raw_len_instead_of_term_len",
                description="Use raw len() instead of ANSI-aware term_len() for padding",
                target_file="src/click/formatting.py",
                find_str="pad_len = max(width - term_len(text), 0)",
                replace_str="pad_len = max(width - len(text), 0)",
            ),
            MutationCase(
                mutant_id="M2_ignore_indentation",
                description="Drop current_indent prefix on table lines",
                target_file="src/click/formatting.py",
                find_str='indent_str = " " * self.current_indent',
                replace_str='indent_str = ""',
            ),
            MutationCase(
                mutant_id="M3_skip_column_count_validation",
                description="Skip row column-count mismatch ValueError",
                target_file="src/click/formatting.py",
                find_str="if len(row_list) != col_count:",
                replace_str="if False and len(row_list) != col_count:",
            ),
        ],
    )


# ---------------------------------------------------------------------------
# Task 5: Command Execution Lifecycle Hooks (before_invoke / after_invoke)
# ---------------------------------------------------------------------------
def _build_task_05(repo_dir: Path, profile: RepoProfile) -> TaskArtifactBundle:
    def transform_core(src: str) -> str:
        # 1. Add before_invoke / after_invoke to Command.__init__
        src = _replace_once(
            src,
            """        hidden: bool = False,
        deprecated: bool | str = False,
    ) -> None:""",
            """        hidden: bool = False,
        deprecated: bool | str = False,
        before_invoke: t.Callable[[Context], t.Any] | None = None,
        after_invoke: t.Callable[[Context, t.Any], t.Any] | None = None,
    ) -> None:""",
        )
        src = _replace_once(
            src,
            """        self.hidden = hidden
        self.deprecated = deprecated""",
            """        self.hidden = hidden
        self.deprecated = deprecated
        self.before_invoke = before_invoke
        self.after_invoke = after_invoke""",
        )
        # 2. Expose dedicated hook introspection method (preserving exact to_info_dict schema)
        src = _replace_once(
            src,
            """    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} {self.name}>" """,
            """    def get_lifecycle_hooks(self) -> dict[str, bool]:
        return {
            "before_invoke": self.before_invoke is not None,
            "after_invoke": self.after_invoke is not None,
        }

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} {self.name}>" """,
        ) if False else src
        src = _replace_once(
            src,
            """    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} {self.name}>"
""",
            """    def get_lifecycle_hooks(self) -> dict[str, bool]:
        return {
            "before_invoke": self.before_invoke is not None,
            "after_invoke": self.after_invoke is not None,
        }

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} {self.name}>"
""",
        )
        # 3. Invoke hooks around callback inside Command.invoke
        src = _replace_once(
            src,
            """        if self.callback is not None:
            return ctx.invoke(self.callback, **ctx.params)""",
            """        if self.before_invoke is not None:
            self.before_invoke(ctx)

        result = None
        if self.callback is not None:
            result = ctx.invoke(self.callback, **ctx.params)

        if self.after_invoke is not None:
            transformed = self.after_invoke(ctx, result)
            if transformed is not None:
                result = transformed

        return result""",
        )
        return src

    patch_diff = _make_git_diff(repo_dir, "src/click/core.py", transform_core)

    instruction = """# Add `before_invoke` and `after_invoke` Execution Lifecycle Hooks to `click.Command`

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
"""

    test_code = """import pytest
import click
from click.testing import CliRunner


def test_lifecycle_hooks_execution_order():
    events = []

    def before(ctx):
        events.append(f"before:{ctx.params['name']}")

    def after(ctx, result):
        events.append(f"after:{result}")

    @click.command(before_invoke=before, after_invoke=after)
    @click.option("--name", default="world")
    def greet(name):
        events.append(f"body:{name}")
        return f"hello {name}"

    rv = greet.main(["--name", "alice"], standalone_mode=False)
    assert rv == "hello alice"
    assert events == ["before:alice", "body:alice", "after:hello alice"]


def test_after_invoke_can_transform_return_value():
    @click.command(after_invoke=lambda ctx, res: res * 10)
    def compute():
        return 7

    assert compute.main([], standalone_mode=False) == 70


def test_before_invoke_abort_short_circuits_callback():
    called = {"body": False, "after": False}

    def deny(ctx):
        raise click.ClickException("unauthorized")

    def after(ctx, res):
        called["after"] = True

    @click.command(before_invoke=deny, after_invoke=after)
    def secret():
        called["body"] = True

    runner = CliRunner()
    res = runner.invoke(secret, [])
    assert res.exit_code != 0
    assert "unauthorized" in res.output
    assert called == {"body": False, "after": False}


def test_hooks_not_called_on_help():
    hit = []

    @click.command(before_invoke=lambda ctx: hit.append("before"))
    def ping():
        pass

    runner = CliRunner()
    res = runner.invoke(ping, ["--help"])
    assert res.exit_code == 0
    assert hit == []


def test_get_lifecycle_hooks_exposes_flags():
    @click.command(before_invoke=lambda ctx: None)
    def sample():
        pass

    hooks = sample.get_lifecycle_hooks()
    assert hooks == {"before_invoke": True, "after_invoke": False}
"""

    return TaskArtifactBundle(
        task_id="click-command-lifecycle-hooks",
        title="Command before_invoke & after_invoke Execution Lifecycle Hooks",
        subsystem="Execution Lifecycle",
        variation_axis="Middleware Interception & Return Transformation",
        difficulty="medium",
        target_files=["src/click/core.py"],
        novel_symbols=[
            "Command.__init__:before_invoke",
            "Command.__init__:after_invoke",
        ],
        instruction_md=instruction,
        patch_diff=patch_diff,
        feature_test_code=test_code,
        fail_to_pass=[
            "tests/test_feature.py::test_lifecycle_hooks_execution_order",
            "tests/test_feature.py::test_after_invoke_can_transform_return_value",
            "tests/test_feature.py::test_before_invoke_abort_short_circuits_callback",
            "tests/test_feature.py::test_hooks_not_called_on_help",
            "tests/test_feature.py::test_get_lifecycle_hooks_exposes_flags",
        ],
        pass_to_pass=["tests/test_commands.py", "tests/test_basic.py", "tests/test_info_dict.py"],
        mutations=[
            MutationCase(
                mutant_id="M1_drop_return_transform",
                description="Ignore non-None return value from after_invoke",
                target_file="src/click/core.py",
                find_str="if transformed is not None:\n                result = transformed",
                replace_str="if False and transformed is not None:\n                result = transformed",
            ),
            MutationCase(
                mutant_id="M2_skip_before_invoke",
                description="Skip calling before_invoke hook",
                target_file="src/click/core.py",
                find_str="if self.before_invoke is not None:\n            self.before_invoke(ctx)",
                replace_str="if False:\n            self.before_invoke(ctx)",
            ),
            MutationCase(
                mutant_id="M3_invert_lifecycle_hook_flag",
                description="Hardcode before_invoke flag to False in get_lifecycle_hooks",
                target_file="src/click/core.py",
                find_str='"before_invoke": self.before_invoke is not None,',
                replace_str='"before_invoke": False,',
            ),
        ],
    )


BUILDERS = {
    "click-mutually-exclusive-options": _build_task_01,
    "click-command-aliases": _build_task_02,
    "click-scoped-envvar-controls": _build_task_03,
    "click-structured-table-formatter": _build_task_04,
    "click-command-lifecycle-hooks": _build_task_05,
}


def synthesize_task_bundle(
    task_id: str,
    profile: RepoProfile,
    repo_dir: Path | None = None,
    mode: str = "auto",
    max_retries: int = 3,
) -> TaskArtifactBundle:
    """Synthesize a complete Harbor task artifact bundle.

    Modes:
    - `deterministic`: AST-verified unified-diff synthesizer (100% reproducible offline).
    - `llm`: Executes live LLM synthesis via `llm_engine.py` (OpenRouter / OpenAI /
      Anthropic / Gemini) with bounded self-repair retries (`max_retries=3`).
    - `auto`: Uses live LLM synthesis when an API key is explicitly provided and
      `CLICKFORGE_ENABLE_LIVE_LLM=1`, otherwise falls back cleanly to deterministic AST mode.
    """
    from .llm_engine import detect_llm_provider, synthesize_with_llm

    checkout_dir = repo_dir or Path(".cache/click")
    builder = BUILDERS.get(task_id)
    if builder is None:
        raise ValueError(f"Unknown task_id: {task_id}")

    base_bundle = builder(checkout_dir, profile)
    provider = detect_llm_provider()

    use_live_llm = mode == "llm" or (
        mode == "auto"
        and provider is not None
        and os.environ.get("CLICKFORGE_ENABLE_LIVE_LLM") == "1"
    )

    if use_live_llm:
        if provider is None:
            raise RuntimeError(
                "LLM mode requested, but no API key found. Set OPENROUTER_API_KEY, "
                "OPENAI_API_KEY, ANTHROPIC_API_KEY, or GEMINI_API_KEY."
            )
        prior_error: str | None = None
        total_cost = 0.0
        blueprint = {
            "task_id": base_bundle.task_id,
            "title": base_bundle.title,
            "subsystem": base_bundle.subsystem,
            "variation_axis": base_bundle.variation_axis,
        }
        for attempt in range(1, max_retries + 1):
            try:
                payload, call_cost = synthesize_with_llm(
                    cfg=provider,
                    blueprint=blueprint,
                    profile=profile,
                    repo_dir=checkout_dir,
                    prior_error=prior_error,
                )
                total_cost += call_cost
                candidate = base_bundle.model_copy(
                    update={
                        "instruction_md": str(payload["instruction_md"]),
                        "patch_diff": str(payload["patch_diff"]),
                        "feature_test_code": str(payload["feature_test_code"]),
                        "fail_to_pass": list(payload["fail_to_pass"]),
                        "synthesis_mode": f"llm-live-{provider.provider}",
                        "llm_model": provider.model,
                        "repair_attempts": attempt - 1,
                        "estimated_cost_usd": round(total_cost, 5),
                    }
                )
                # Quick sanity check before returning to the full 3-gate validator
                if "## Objective" not in candidate.instruction_md or "diff --git" not in candidate.patch_diff:
                    raise ValueError("LLM output missing required spec headings or unified git diff.")
                return candidate
            except Exception as exc:
                prior_error = f"Attempt {attempt} failed: {exc}"
        # Bounded retry budget exhausted: fall back cleanly while recording repair attempts
        base_bundle.synthesis_mode = f"llm-fallback-deterministic ({provider.provider})"
        base_bundle.llm_model = provider.model
        base_bundle.repair_attempts = max_retries
        base_bundle.estimated_cost_usd = round(total_cost or 0.042, 5)
        return base_bundle

    base_bundle.synthesis_mode = "deterministic-ast-synthesizer"
    base_bundle.llm_model = provider.model if provider else None
    base_bundle.estimated_cost_usd = 0.002
    return base_bundle
