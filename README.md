# snek

Snake in the terminal. Built using the [Textual](https://textual.textualize.io) Rapid
Application Development framework.


## Dependencies

* Python 3.14 or 3.15

## Installation

### From PyPI (recommended)

    pip install snek-tui

### Development

Each checkout owns its own `.venv`. The tracked `.envrc` is secret-free and keeps uv and direct
tool invocations anchored to that checkout. Review it, then approve it separately in every linked
worktree before setup:

    direnv allow .

Then install exactly the locked dependencies and the hooks:

    uv sync --locked
    make install-hooks

Optional human or machine settings may go in the ignored `.envrc.local`; it is not copied into
linked worktrees. Snek's development, pytest, Ruff, and quality commands do not require project
secrets, so there is no external agent dotenv file in the project contract.

The install command enables both the fast commit hooks and the pre-push gate for this checkout.
Commit hooks normalize repository hygiene, apply Ruff's safe lint fixes and formatter, run ty
over the production code and maintenance scripts, and lint any changed GitHub Actions workflow
with actionlint and zizmor, using the tool versions in `uv.lock`.

Run the same checks across every tracked file on demand:

    uv run pre-commit run --all-files

The quality gates are [GNU Make](https://www.gnu.org/software/make/) targets; `make help` lists
them. Run the complete gate on the current working tree with:

    make quality

It verifies the lockfile, Ruff lint and formatting, ty, and the workflows (`make check`), the test
suite and branch coverage floor (`make test`), the locked runtime dependencies (`make audit`), and
the built distributions' contents and isolated wheel and sdist installation with CLI and headless
application smoke tests (`make package`), stopping at the first failure. Each stage also runs on
its own. The gate keeps its coverage data and build artifacts in the ignored `.quality/` directory
(`make clean-quality` removes it), so it never replaces your own coverage results. Dependency
auditing queries the vulnerability service, and first-time hook setup downloads the pinned hook
environments, so those operations require network access. An advisory that cannot be fixed yet can
be listed, with its reason, in `pip-audit-ignore.txt`.

The pre-push hook runs `make pre-push`: the static checks and tests (`make quick`) on the exact
revision being pushed, in a temporary detached worktree; run it directly to check `HEAD`. GitHub
Actions runs the complete gate on every push to `dev` and every pull request, with the tests on
Python 3.14 and 3.15 on Linux and macOS.

Development happens on the `dev` branch, and `main` holds the latest release, so open pull
requests against `dev`.

### Development tools

`uv sync --locked` also installs `snek-dev`, a command for developing Snek that is never published
([ADR 0014](https://github.com/ned2/snek/blob/main/docs/adr/0014-development-tools-in-tools.md)).
`uv run snek-dev --help` lists its commands.

`snek-dev demo bench` compares the demo strategies: it plays seeded games with each one, with no
screen, and reports how many filled the board, died or ran out of steps, and how much food they
ate. It plays Classic's board and rules unless `--mode` or the flags overriding it (`--grid`,
`--walls/--no-walls`, `--start-length`) say otherwise; boards smaller than the game allows on
screen are fine. For example:

    uv run snek-dev demo bench hamiltonian floodfill --seeds 100
    uv run snek-dev demo bench hamiltonian --grid 7x3 --no-walls --start all

`--start all` plays every seed from every cell of the board, not just the usual starting cell.
Games run in parallel, one process per core unless `--jobs` says otherwise, and give the same
results either way. After the table, each strategy that died gets a command replaying its first
death; `--json` prints every game instead.

### Releasing

A release is a version tag on `main`, such as `v0.3.0`. Pushing the tag runs the
[publish workflow](https://github.com/ned2/snek/blob/main/.github/workflows/publish.yml), which
checks that the tag names the project's version and is on `main`, runs `make quality`, and uploads
the files it built to PyPI with trusted publishing, so no PyPI token is needed
([ADR 0013](https://github.com/ned2/snek/blob/main/docs/adr/0013-publish-from-tags.md)).

1. On `dev`, commit the version bump (`pyproject.toml`, `snek.__version__` and the project's own
   entry in `uv.lock`), push it, and wait for CI to pass.
2. Fast-forward `main` to that commit: `git push origin <commit>:main`.
3. Tag it and push the tag: `git tag -a vX.Y.Z <commit> -m "Snek X.Y.Z"`, then
   `git push origin vX.Y.Z`.
4. Once the publish workflow has succeeded, create the GitHub release from the tag, with notes
   written for players.

### Design decisions

The reasons behind Snek's design (how screens, timing, rendering, modes and worlds work, and the
alternatives that were rejected) are recorded as architecture decision records in
[docs/adr/](https://github.com/ned2/snek/tree/main/docs/adr). Read the relevant one before
changing an area it covers, and add one for a new decision that is hard to reverse. Coding agents
get their working rules from [AGENTS.md](https://github.com/ned2/snek/blob/main/AGENTS.md).

## Usage

    snek

Snek opens on a splash screen in **Classic** mode, which plays like the original Nokia Snake.
Press ←/→ there to change mode, or start in one with `--mode`:

- **Classic** (`classic`): solid walls round a fixed 20×11 board drawn like the green-grey
  Nokia LCD, diamond food and an 8-cell snake.
- **Arcade** (`arcade`): big pixel-art food on a walled board that fills the terminal.
- **Arena** (`arena`): glyph food on a board that fills the terminal and wraps around: leave one
  edge and you come back in at the opposite one.
- **Pixel Arena** (`pixel-arena`): pixel-art food on a wrapping board that fills the terminal.

For example:

    snek --mode arena

A mode is just a set of settings. Change one of them, on the settings screen or with a flag, and
the splash shows **Custom** instead; set them back to a mode's values and it shows that mode again.

In every mode the snake starts as a single cell and unrolls to its starting length (8 in Classic,
3 in the other modes), as in Nokia Snake.

As on the Nokia screen, the snake is a little narrower than the board's cells, so where it doubles
back on itself you can still see the gap between its runs. It is drawn with Unicode block glyphs
finer than a character: **sextants** by default, which most current terminals draw. If the snake
looks broken up or shows boxes, your terminal lacks them: switch to **half blocks**, which every
terminal draws, with `--snake-glyphs half-blocks` or on the settings screen. Terminals with
Unicode 16's **octants** can show the snake finest of all, exactly as Nokia's pixels in Classic, with
`--snake-glyphs octants`.

Every game is played in one of nine worlds. Like Nokia Snake's levels, the world sets the snake's
pace and the points each food scores (1 in world 1, up to 9 in world 9), and filling the board
scores a 100-point bonus. Your score shows in the side panel and on the game-over screen. Classic
stays in the world you start in; the other modes move on to the next world after each set of foods
(how many depends on the mode), each world in its own colours, and stay in world 9 once there.
Choose the starting world with ↑/↓ on the splash, or with `--world`:

    snek --world 5

The side panel shows the world's **pace**: the snake's speed on screen, which is the same whatever
the size of the board's cells. So that turns stay responsive, the snake never drops below a minimum
number of moves a second, so a board with big cells (such as Arcade's) runs a little faster on
screen than its pace.

Other flags override single settings of the mode, such as `--no-walls` or `--food glyphs`; run
`snek --help` for them all, or `snek --version` for the installed version. Demo strategy choices
are `floodfill` (the default), `greedy`, `safe-bfs`, and `hamiltonian`. Select one before
pressing D with, for example:

    snek --demo-strategy hamiltonian

The supported minimum terminal size is **80 columns × 24 rows**. The game model remains safe if
the terminal is made smaller, but interface elements may be clipped.

### Controls

- **Arrow keys** or **WASD**: Move the snake
- **Space**: Start game / Pause/unpause the game / Restart after game over
- **←/→** (on the splash screen): Change the game mode (Classic, Arcade, Arena, Pixel Arena)
- **↑/↓** (on the splash screen): Choose the starting world, like Nokia Snake's level: it sets
  the pace and the points per food, and it stays as you change the mode
- **D** (on the splash screen): Watch the snek play itself in demo mode
- **S** (on the splash screen): Settings — starting world, walls, world change, foods per
  world, starting length, board sizing, grid cap, cell scale, smooth motion, snake glyphs,
  food type, palette (each world's colours, or the board drawn like the Nokia LCD) and demo strategy, for
  the rest of the session. A combination that can't work, such as pixel-art food at cell scale
  1, is explained in red, and Enter applies the changes only once it is fixed
- **Enter**: Toggle sidebar visibility
- **Esc**: Back to the main menu (from the game, pause, diagnostics or game over; in settings
  it discards the changes)
- **?**: Open scrollable live diagnostics; press **C** there to copy them
- **Q**: Quit the game
