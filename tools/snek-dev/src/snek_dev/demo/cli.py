"""The `snek-dev demo` commands."""

import json
import os
import shlex
from dataclasses import asdict, replace
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from snek.config import validate_dimensions
from snek.demo import STRATEGIES
from snek.game_rules import Position
from snek.modes import MODES, apply_mode, default_settings

from . import bench

app = typer.Typer(
    help="Tools for the demo-play strategies.",
    no_args_is_help=True,
    add_completion=False,
)

MODE_KEYS = [mode.key for mode in MODES]


def _grid(value: str) -> tuple[int, int]:
    """Parse WIDTHxHEIGHT, checked only against the game's own rules."""
    try:
        width, height = (int(part) for part in value.lower().split("x"))
    except ValueError:
        raise typer.BadParameter(f"{value!r} is not WIDTHxHEIGHT, e.g. 7x3") from None
    try:
        validate_dimensions(width, height)
    except ValueError as error:
        raise typer.BadParameter(str(error)) from error
    return width, height


def _check_mode(value: str) -> str:
    if value not in MODE_KEYS:
        raise typer.BadParameter(f"{value!r} is not one of {', '.join(MODE_KEYS)}")
    return value


def _check_grid(value: str | None) -> str | None:
    if value is not None:
        _grid(value)
    return value


def _check_start(value: str) -> str:
    """Accept `default`, `all` or a cell written X,Y."""
    if value not in {"default", "all"}:
        _cell(value)
    return value


def _cell(value: str) -> Position:
    try:
        x, y = (int(part) for part in value.split(","))
    except ValueError:
        raise typer.BadParameter(
            f"{value!r} is not default, all or X,Y, e.g. 5,1"
        ) from None
    return x, y


def _strategy_names(value: list[str] | None) -> list[str]:
    unknown = [name for name in value or [] if name not in STRATEGIES]
    if unknown:
        raise typer.BadParameter(
            f"unknown {', '.join(unknown)}; choose from {', '.join(STRATEGIES)}"
        )
    return list(dict.fromkeys(value or STRATEGIES))


@app.command(name="bench", no_args_is_help=False)
def bench_command(
    strategies: Annotated[
        list[str] | None,
        typer.Argument(
            help=f"Strategies to play: any of {', '.join(STRATEGIES)} (default: all).",
            callback=_strategy_names,
            show_default=False,
        ),
    ] = None,
    mode: Annotated[
        str,
        typer.Option(
            callback=_check_mode,
            help=f"The mode whose board and rules to play: {', '.join(MODE_KEYS)}.",
        ),
    ] = MODE_KEYS[0],
    grid: Annotated[
        str | None,
        typer.Option(
            callback=_check_grid,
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
        str,
        typer.Option(
            callback=_check_start,
            metavar="default|all|X,Y",
            help="Start from the game's own cell, every cell, or one cell; always heading right.",
        ),
    ] = "default",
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
        bool, typer.Option("--json", help="Print JSON with every game, not a table.")
    ] = False,
) -> None:
    """Play seeded headless games with each strategy and compare how far they get."""
    names = strategies or list(STRATEGIES)  # the callback fills in the default
    config = apply_mode(default_settings(), _mode_name(mode)).to_config()
    config = replace(
        config,
        walls=config.walls if walls is None else walls,
        start_length=config.start_length if start_length is None else start_length,
    )
    width, height = (
        _grid(grid) if grid else (config.max_grid_width, config.max_grid_height)
    )
    board = bench.Board(config, width, height)
    starts = _starts(start, board)
    seed_list = list(range(first_seed, first_seed + seeds))
    workers = jobs or os.process_cpu_count() or 1
    settings: dict[str, object] = {
        "mode": mode,
        "grid": f"{width}x{height}",
        "walls": config.walls,
        "start_length": config.start_length,
        "start": start,
        "seeds": seeds,
        "first_seed": first_seed,
        "max_steps": max_steps,
    }

    err = Console(stderr=True)
    err.print(
        f"{len(names)} strategies x {len(starts) * seeds} games on {width}x{height} "
        f"({'walls' if config.walls else 'wrapping'}), {workers} workers"
    )

    def progress(strategy: str, games: list[bench.GameRecord]) -> None:
        seconds = sum(game.seconds for game in games)
        err.print(f"  {strategy}: {len(games)} games, {seconds:.1f}s of play")

    records = bench.run(names, board, seed_list, starts, max_steps, workers, progress)
    summaries = bench.summarise(records)
    if as_json:
        typer.echo(
            json.dumps(
                {
                    "settings": settings,
                    "summaries": [asdict(summary) for summary in summaries],
                    "games": [asdict(record) for record in records],
                },
                indent=2,
            )
        )
        return
    out = Console()
    out.print(_table(summaries, settings))
    _print_deaths(out, bench.deaths(records), settings)


def _mode_name(key: str) -> str:
    return next(mode.name for mode in MODES if mode.key == key)


def _starts(start: str, board: bench.Board) -> list[Position | None]:
    if start == "default":
        return [None]
    if start == "all":
        return list(bench.all_cells(board))
    cell = _cell(start)
    if not (0 <= cell[0] < board.width and 0 <= cell[1] < board.height):
        raise typer.BadParameter(
            f"{start} is outside the {board.width}x{board.height} board",
            param_hint="--start",
        )
    return [cell]


def _table(summaries: list[bench.Summary], settings: dict[str, object]) -> Table:
    caption = ", ".join(f"{key}={value}" for key, value in settings.items())
    table = Table(
        title="Demo strategies, best first (food eaten: mean, median, p90, max)",
        caption=caption,
        box=None,
        header_style="bold underline",
        pad_edge=False,
    )
    table.add_column("strategy", no_wrap=True)
    for heading in ("games", "solved", "died", "timeout", "food", "med", "p90", "max"):
        table.add_column(heading, justify="right", no_wrap=True)
    table.add_column("steps", justify="right", no_wrap=True)
    table.add_column("secs", justify="right", no_wrap=True)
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
    out: Console, deaths: list[bench.GameRecord], settings: dict[str, object]
) -> None:
    """For each strategy that died, how often, and the command replaying its first death."""
    by_strategy: dict[str, list[bench.GameRecord]] = {}
    for death in deaths:
        by_strategy.setdefault(death.strategy, []).append(death)
    for strategy, games in by_strategy.items():
        first = games[0]
        cell = f"{first.start[0]},{first.start[1]}"
        replay = [
            "snek-dev", "demo", "bench", strategy,
            "--mode", str(settings["mode"]),
            "--grid", str(settings["grid"]),
            "--walls" if settings["walls"] else "--no-walls",
            "--start-length", str(settings["start_length"]),
            "--max-steps", str(settings["max_steps"]),
            "--start", cell,
            "--seeds", "1", "--first-seed", str(first.seed),
        ]  # fmt: skip
        out.print(
            f"{strategy} died {len(games)} times; the first, seed {first.seed} from {cell}:",
            highlight=False,
        )
        out.print(f"  {shlex.join(replay)}", highlight=False, soft_wrap=True)
