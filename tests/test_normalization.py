import click

CONTEXT_SETTINGS = dict(token_normalize_func=lambda x: x.lower())


def test_option_normalization(runner):
    @click.command(context_settings=CONTEXT_SETTINGS)
    @click.option("--foo")
    @click.option("-x")
    def cli(foo, x):
        click.echo(foo)
        click.echo(x)

    result = runner.invoke(cli, ["--FOO", "42", "-X", 23])
    assert result.output == "42\n23\n"


def test_choice_normalization(runner):
    @click.command(context_settings=CONTEXT_SETTINGS)
    @click.option(
        "--method",
        type=click.Choice(
            ["SCREAMING_SNAKE_CASE", "snake_case", "PascalCase", "kebab-case"],
            case_sensitive=False,
        ),
    )
    def cli(method):
        click.echo(method)

    result = runner.invoke(cli, ["--METHOD=snake_case"])
    assert not result.exception, result.output
    assert result.output == "snake_case\n"

    # Even though it's case sensitive, the choice's original value is preserved
    result = runner.invoke(cli, ["--method=pascalcase"])
    assert not result.exception, result.output
    assert result.output == "PascalCase\n"

    result = runner.invoke(cli, ["--method=meh"])
    assert result.exit_code == 2
    assert (
        "Invalid value for '--method': 'meh' is not one of "
        "'screaming_snake_case', 'snake_case', 'pascalcase', 'kebab-case'."
    ) in result.output

    result = runner.invoke(cli, ["--help"])
    assert (
        "--method [screaming_snake_case|snake_case|pascalcase|kebab-case]"
        in result.output
    )


def test_command_normalization(runner):
    @click.group(context_settings=CONTEXT_SETTINGS)
    def cli():
        pass

    @cli.command()
    def foo():
        click.echo("here!")

    result = runner.invoke(cli, ["FOO"])
    assert result.output == "here!\n"


def test_shared_choice_uses_each_context_normalizer(runner):
    region = click.Choice(["North", "South"])

    @click.group()
    @click.option("--region", type=region)
    def cli(region):
        click.echo(f"group={region}")

    @cli.command(context_settings=CONTEXT_SETTINGS)
    @click.option("--region", type=region)
    def child(region):
        click.echo(f"child={region}")

    result = runner.invoke(cli, ["--region", "North", "child", "--region", "SOUTH"])
    assert not result.exception, result.output
    assert result.output == "group=North\nchild=South\n"


def test_choice_normalize_choice_override_uses_current_context(runner):
    class PrefixedChoice(click.Choice):
        def normalize_choice(self, choice, ctx):
            normed = super().normalize_choice(choice, ctx)
            prefix = ctx.obj if ctx is not None and ctx.obj else ""
            return normed.removeprefix(prefix)

    @click.command()
    @click.option("--env", type=PrefixedChoice(["prod-a", "prod-b"]))
    def cli(env):
        click.echo(env)

    result = runner.invoke(cli, ["--env", "prod-a"])
    assert not result.exception, result.output
    assert result.output == "prod-a\n"

    result = runner.invoke(cli, ["--env", "b"], obj="prod-")
    assert not result.exception, result.output
    assert result.output == "prod-b\n"


def test_choice_option_pickles_after_normalized_invocation(runner):
    import pickle

    option = click.Option(["--region"], type=click.Choice(["North", "South"]))
    cli = click.Command(
        "cli",
        params=[option],
        callback=lambda region: click.echo(region),
        context_settings={"token_normalize_func": lambda s: s.lower()},
    )

    result = runner.invoke(cli, ["--region", "SOUTH"])
    assert not result.exception, result.output
    assert result.output == "South\n"

    restored = pickle.loads(pickle.dumps(option))
    assert restored.type.choices == ("North", "South")


def test_slotted_choice_subclass_survives_pickle_and_deepcopy(runner):
    import copy
    import pickle

    option = click.Option(["--env"], type=SlottedPrefixChoice(["prod-a", "prod-b"]))

    for restored in (pickle.loads(pickle.dumps(option)), copy.deepcopy(option)):
        cli = click.Command(
            "cli", params=[restored], callback=lambda env: click.echo(env)
        )
        result = runner.invoke(cli, ["--env", "a"])
        assert not result.exception, result.output
        assert result.output == "prod-a\n"


class SlottedPrefixChoice(click.Choice):
    __slots__ = ("prefix",)

    def __init__(self, choices, prefix="prod-"):
        super().__init__(choices)
        self.prefix = prefix

    def normalize_choice(self, choice, ctx):
        return super().normalize_choice(choice, ctx).removeprefix(self.prefix)
