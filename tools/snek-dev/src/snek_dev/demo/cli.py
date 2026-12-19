"""The `snek-dev demo` commands."""

import json
import os
import shlex
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, replace
from typing import Annotated, override

import typer
from rich.console import Console
from rich.progress import Progress
from rich.table import Table

from snek.config import validate_dimensions
from snek.demo import STRATEGIES
from snek.game_rules import GameRules, Position
from snek.modes import DEFAULT_MODE, MODES, apply_mode, default_settings

from . import bench

app = typer.Typer(
    help="Tools for the demo-play strategies.",
    no_args_is_help=True,
    add_completion=False,
)

MODES_BY_KEY = {mode.key: mode for mode in MODES}

# Fields of a game or summary left out of --json, so that identical runs print identical JSON.
_TIMINGS = frozenset({"seconds"})


@dataclass(frozen=True)
class Grid:
    """A board size, written WIDTHxHEIGHT."""

    width: int
    height: int

    @override
    def __str__(self) -> str:
        return f"{self.width}x{self.height}"


@dataclass(frozen=True)
class StartChoice:
    """Where games start: the game's own cell (`default`), every cell (`all`), or one cell."""

    text: str
    cell: Position | None = None


DEFAULT_START = StartChoice("default")


def _parse_mode(value: str) -> str:
    if value not in MODES_BY_KEY:
        raise typer.BadParameter(f"{value!r} is not one of {', '.join(MODES_BY_KEY)}")
    return value


def _parse_grid(value: str) -> Grid:
    """Parse WIDTHxHEIGHT, checked only against the game's own rules."""
    try:
        width, height = (int(part) for part in value.lower().split("x"))
    except ValueError:
        raise typer.BadParameter(f"{value!r} is not WIDTHxHEIGHT, e.g. 7x3") from None
    try:
        validate_dimensions(width, height)
    except ValueError as error:
        raise typer.BadParameter(str(error)) from error
    return Grid(width, height)


def _parse_start(value: str | StartChoice) -> StartChoice:
    """Parse `default`, `all` or a cell written X,Y."""
    if isinstance(value, StartChoice):
        return value  # the default, which needs no parsing
    if value in {"default", "all"}:
        return StartChoice(value)
    try:
        x, y = (int(part) for part in value.split(","))
    except ValueError:
        raise typer.BadParameter(
            f"{value!r} is not default, all or X,Y, e.g. 5,1"
        ) from None
    return StartChoice(value, (x, y))


def _check_strategies(value: list[str] | None) -> list[str]:
    """The named strategies, once each, or all of them when none are named."""
    unknown = [name for name in value or [] if name not in STRATEGIES]
    if unknown:
        raise typer.BadParameter(
            f"unknown {', '.join(unknown)}; choose from {', '.join(STRATEGIES)}"
        )
    return list(dict.fromkeys(value or STRATEGIES))


@dataclass(frozen=True)
class BenchSettings:
    """A bench run's settings, resolved: the source of its JSON, caption and replays."""

    mode: str
    grid: Grid
    walls: bool
    start_length: int
    start: StartChoice
    seeds: int
    first_seed: int
    max_steps: int

    def as_dict(self) -> dict[str, object]:
        """The settings as plain values, for JSON and the table's caption."""
        return {
            "mode": self.mode,
            "grid": str(self.grid),
            "walls": self.walls,
            "start_length": self.start_length,
            "start": self.start.text,
            "seeds": self.seeds,
            "first_seed": self.first_seed,
            "max_steps": self.max_steps,
        }

    def replay_command(self, game: bench.GameRecord) -> str:
        """The command that plays `game` again, alone."""
        x, y = game.start
        return shlex.join([
            "snek-dev", "demo", "bench", game.strategy,
            "--mode", self.mode,
            "--grid", str(self.grid),
            "--walls" if self.walls else "--no-walls",
            "--start-length", str(self.start_length),
            "--max-steps", str(self.max_steps),
            "--start", f"{x},{y}",
            "--seeds", "1", "--first-seed", str(game.seed),
        ])  # fmt: skip


@app.command(name="bench", no_args_is_help=False)  # all strategies when none are named
def bench_command(
    strategies: Annotated[
        list[str] | None,
        typer.Argument(
            help=f"Strategies to play: any of {', '.join(STRATEGIES)} (default: all).",
            callback=_check_strategies,
            show_default=False,
        ),
    ] = None,
    mode: Annotated[
        str,
        typer.Option(
            callback=_parse_mode,
            help=f"The mode whose board and rules to play: {', '.join(MODES_BY_KEY)}.",
        ),
    ] = DEFAULT_MODE.key,
    grid: Annotated[
        Grid | None,
        typer.Option(
            parser=_parse_grid,
            metavar="WIDTHxHEIGHT",
            help="The board, any size the game allows (default: the mode's grid).",
            show_default=False,
        ),
    ] = None,
    walls: Annotated[
        bool | None,
        typer.Option(
            "--walls/--no-walls",
            help="Solid edges, or wrapping (default: the mode's).",
            show_default=False,
        ),
    ] = None,
    start_length: Annotated[
        int | None,
        typer.Option(
            min=1,
            help="The length the snake grows in to (default: the mode's).",
            show_default=False,
        ),
    ] = None,
    start: Annotated[
        StartChoice,
        typer.Option(
            parser=_parse_start,
            metavar="default|all|X,Y",
            help="Start from the game's own cell, every cell, or one cell; always heading right.",
            show_default="default",
        ),
    ] = DEFAULT_START,
    seeds: Annotated[
        int, typer.Option(min=1, help="Seeds to play from each start.")
    ] = 40,
    first_seed: Annotated[int, typer.Option(help="The first seed.")] = 0,
    max_steps: Annotated[
        int, typer.Option(min=1, help="Steps before a game counts as a timeout.")
    ] = bench.DEFAULT_MAX_STEPS,
    jobs: Annotated[
        int | None,
        typer.Option(
            min=1, help="Worker processes (default: every core).", show_default=False
        ),
    ] = None,
    as_json: Annotated[
        bool,
        typer.Option("--json", help="Print JSON with every game, not a table."),
    ] = False,
) -> None:
    """Play seeded headless games with each strategy and compare how far they get."""
    names = strategies or list(STRATEGIES)  # the callback fills in the default
    config = apply_mode(default_settings(), MODES_BY_KEY[mode].name).to_config()
    config = replace(
        config,
        walls=config.walls if walls is None else walls,
        start_length=config.start_length if start_length is None else start_length,
    )
    settings = BenchSettings(
        mode=mode,
        grid=grid or Grid(config.max_grid_width, config.max_grid_height),
        walls=config.walls,
        start_length=config.start_length,
        start=start,
        seeds=seeds,
        first_seed=first_seed,
        max_steps=max_steps,
    )
    board = bench.Board(config, settings.grid.width, settings.grid.height)
    starts = _starts(start, board)
    workers = jobs or os.process_cpu_count() or 1
    games_each = len(starts) * seeds

    err = Console(stderr=True)
    err.print(
        f"{len(names)} strategies x {games_each} games on {settings.grid} "
        f"({'walls' if config.walls else 'wrapping'}), {workers} workers"
    )
    with Progress(console=err, transient=True) as progress:
        tasks = {name: progress.add_task(name, total=games_each) for name in names}
        played: Counter[str] = Counter()
        seconds: defaultdict[str, float] = defaultdict(float)

        def game_done(game: bench.GameRecord) -> None:
            progress.advance(tasks[game.strategy])
            played[game.strategy] += 1
            seconds[game.strategy] += game.seconds
            if played[game.strategy] == games_each:
                progress.console.print(
                    f"  {game.strategy}: {games_each} games, "
                    f"{seconds[game.strategy]:.1f}s of play"
                )

        records = bench.run(
            names,
            board,
            range(first_seed, first_seed + seeds),
            starts,
            max_steps,
            workers,
            game_done,
        )
    summaries = bench.summarise(records)
    if as_json:
        typer.echo(json.dumps(_json(settings, summaries, records), indent=2))
        return
    out = Console()
    out.print(_table(summaries, settings))
    _print_deaths(out, bench.deaths(records), settings)


def _starts(start: StartChoice, board: bench.Board) -> list[Position | None]:
    if start.cell is None:
        return list(bench.all_cells(board)) if start.text == "all" else [None]
    if not GameRules.on_board(start.cell, board.width, board.height):
        raise typer.BadParameter(
            f"{start.text} is outside the {board.width}x{board.height} board",
            param_hint="'--start'",
        )
    return [start.cell]


def _json(
    settings: BenchSettings,
    summaries: list[bench.Summary],
    records: list[bench.GameRecord],
) -> dict[str, object]:
    def untimed(item: bench.Summary | bench.GameRecord) -> dict[str, object]:
        return {
            key: value for key, value in asdict(item).items() if key not in _TIMINGS
        }

    return {
        "settings": settings.as_dict(),
        "summaries": [untimed(summary) for summary in summaries],
        "games": [untimed(record) for record in records],
    }


def _table(summaries: list[bench.Summary], settings: BenchSettings) -> Table:
    caption = ", ".join(f"{key}={value}" for key, value in settings.as_dict().items())
    table = Table(
        title="Demo strategies, best first (food eaten: mean, median, p90, max)",
        caption=caption,
        box=None,
        header_style="bold underline",
        pad_edge=False,
    )
    table.add_column("strategy", no_wrap=True)
    for heading in (
        "games", "solved", "died", "timeout", "food", "med", "p90", "max", "steps", "secs"
    ):  # fmt: skip
        table.add_column(heading, justify="right", no_wrap=True)
    for summary in summaries:
        table.add_row(
            summary.strategy,
            str(summary.games),
            str(summary.solves),
            str(summary.deaths),
            str(summary.timeouts),
            f"{summary.foods_mean:.1f}",
            f"{summary.foods_median:g}",
            str(summary.foods_p90),
            str(summary.foods_max),
            f"{summary.steps_mean:.0f}",
            f"{summary.seconds:.1f}",
        )
    return table


def _print_deaths(
    out: Console, deaths: list[bench.GameRecord], settings: BenchSettings
) -> None:
    """For each strategy that died, how often, and the command replaying its first death."""
    by_strategy: dict[str, list[bench.GameRecord]] = {}
    for death in deaths:
        by_strategy.setdefault(death.strategy, []).append(death)
    for strategy, games in by_strategy.items():
        first = games[0]
        x, y = first.start
        out.print(
            f"{strategy} died {len(games)} times; the first, seed {first.seed} from {x},{y}:",
            highlight=False,
        )
        out.print(
            f"  {settings.replay_command(first)}", highlight=False, soft_wrap=True
        )
