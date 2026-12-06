import pytest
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
        """Deploy the application."""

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
