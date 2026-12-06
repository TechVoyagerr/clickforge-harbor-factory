import pytest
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
