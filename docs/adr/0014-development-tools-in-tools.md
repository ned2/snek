# Development tools live in `tools/`, apart from the game

Decided 2026-12-20 (issue 0049).

Tools for developing Snek used to live in the git-ignored issue tracker, where nothing tested
them: the demo-strategy benchmark broke when a `Game` attribute it read was renamed, and nobody
noticed. More such tools are expected, so they now live in the repository, under `tools/`, in two
deliberately separate parts.

`tools/snek-dev/` is the `snek-dev` command, a package of its own (`snek_dev`) that is a member
of a uv workspace with the game. The root project's `dev` dependency group installs it, so
`uv sync --locked` puts `snek-dev` on the path of every checkout's `.venv`, and `uv run snek-dev`
works. Commands are grouped by area (`snek-dev demo bench`), and the logic for each sits apart
from its command-line layer, so tests and other tools can reuse it. It uses Typer, a dependency
of `snek-dev` alone; the game's own `snek` command still uses argparse. The package is never
published: its version is 0.0.0, and its `Private :: Do Not Upload` classifier makes PyPI refuse
an upload. It is linted, type-checked, tested and counted towards the coverage floor like the
game.

`tools/gate/` holds the scripts that `make` and the git hooks run as part of the quality gate
([ADR 0011](0011-make-lifecycle-interface.md)), moved from `scripts/`. They use only the standard
library and never import `snek_dev`. `smoke_installed.py` in particular must not: it checks that
the built wheel works in an environment holding nothing else, and `snek-dev` depends on the game
installed from the checkout, which would hide a broken wheel.

## Considered options

- **A `snek-dev` entry in the game's `[project.scripts]`:** every listed command is installed with
  the published package, so players would get a command whose code is not in the wheel.
- **Subcommands of `snek`:** mixes tools that only make sense in a checkout into the player's
  command and its help.
- **Scripts run as `uv run scripts/dev.py ...`:** no command name or packaging, and the scripts
  directory would mix gate plumbing with tools people run.
- **Moving the gate scripts into `snek-dev`:** breaks the isolated smoke test, and makes every
  push depend on the dev package being installed and current.

## Consequences

- snek-dev's tests live with it, in `tools/snek-dev/tests/`, so the package carries its own
  tests. The gate scripts are tested in `tests/repo/` instead, with the Makefile and build
  settings they serve: they are not a package, and most of what those tests cover is outside
  `tools/gate/`.
- The game's wheel must hold only `snek`; `tests/repo/test_distribution_safety.py` checks this.
  The sdist carries the whole repository, `tools/` included, as it already carried the tests.
- Adding a dependency to `snek-dev` changes `uv.lock` but not what players install.
