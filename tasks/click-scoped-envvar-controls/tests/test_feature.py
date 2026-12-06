import pytest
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
