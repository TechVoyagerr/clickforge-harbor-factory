import click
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
