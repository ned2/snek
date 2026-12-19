"""The `snek-dev` command: development tools for Snek, grouped by area."""

import typer

from .demo.cli import app as demo_app

app = typer.Typer(
    help="Development tools for Snek. Not part of the game.",
    no_args_is_help=True,
    add_completion=False,
)
app.add_typer(demo_app, name="demo")


def main() -> None:
    """Run the `snek-dev` command."""
    app()
