"""The `tool` group (singular, as `module`): its Typer object; `cli.py` registers its commands."""

import typer

app = typer.Typer(name="tool", help="Install, pin and remove TLA+ tools builds (tla2tools.jar).", no_args_is_help=True)
