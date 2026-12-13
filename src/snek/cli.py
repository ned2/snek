"""Console entry point for the Snek game."""

import argparse
from dataclasses import replace

from . import __version__
from .app import SnakeApp
from .config import (
    FOOD_TYPES,
    MIN_SPRITE_SCALE,
    PALETTES,
    SNAKE_GLYPHS,
    WORLD_CHANGES,
    default_config,
    validate_dimensions,
)
from .demo import STRATEGIES
from .modes import DEFAULT_MODE, MODES, apply_mode, default_settings
from .settings import FOODS_PER_WORLD, START_LENGTHS, START_WORLDS
from .worlds import WORLD_PACES


def _positive_int(value: str) -> int:
    """Parse `--scale` as a positive integer (argparse type)."""
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{value!r} is not an integer") from None
    if number < 1:
        raise argparse.ArgumentTypeError("scale must be at least 1")
    return number


def _grid_dims(value: str) -> tuple[int, int]:
    """Parse `--grid`, applying model rules and the UI's layout floor."""
    parts = value.lower().split("x")
    try:
        width, height = (int(part) for part in parts)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"{value!r} must be WIDTHxHEIGHT, e.g. 36x20"
        ) from None
    try:
        validate_dimensions(width, height)
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from error
    if width < default_config.min_game_width or height < default_config.min_game_height:
        raise argparse.ArgumentTypeError(
            "grid must be at least "
            f"{default_config.min_game_width}x{default_config.min_game_height}"
        )
    return width, height


def _build_parser() -> argparse.ArgumentParser:
    """Build the `snek` argument parser (factored out so it can be unit-tested)."""
    parser = argparse.ArgumentParser(
        prog="snek",
        description="Snek — a terminal Snake game with progressive Unicode worlds.",
        # Python 3.15's default; set so 3.14 also suggests a near-miss choice.
        suggest_on_error=True,
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {__version__}"
    )
    parser.add_argument(
        "--mode",
        choices=[mode.key for mode in MODES],
        default=DEFAULT_MODE.key,
        help=(
            "a designed mix of every option below, which override it. "
            + " ".join(f"{mode.key}: {mode.description}" for mode in MODES)
            + " (default: %(default)s)"
        ),
    )
    parser.add_argument(
        "--world",
        type=int,
        choices=START_WORLDS,
        default=None,
        metavar="N",
        help=(
            f"the world, {START_WORLDS[0]} to {START_WORLDS[-1]}, to start in: "
            f"it sets the pace ({WORLD_PACES[0]:g} to {WORLD_PACES[-1]:g}, the "
            "snake's speed on screen) and the points per food, like Nokia Snake's "
            f"level; any --mode plays in any world (default: {START_WORLDS[0]})"
        ),
    )
    parser.add_argument(
        "--world-change",
        choices=WORLD_CHANGES,
        default=None,
        help=(
            "'fixed' stays in the starting world; 'progress' moves on to the next "
            "world after each --foods-per-world foods (default: from --mode)"
        ),
    )
    parser.add_argument(
        "--foods-per-world",
        type=int,
        choices=FOODS_PER_WORLD,
        default=None,
        metavar="N",
        help=(
            "foods eaten before moving to the next world, one of "
            f"{', '.join(map(str, FOODS_PER_WORLD))}; ignored when the world is "
            "fixed (default: from --mode)"
        ),
    )
    parser.add_argument(
        "--palette",
        choices=PALETTES,
        default=None,
        help=(
            "the board's colours: 'worlds' gives each world its own; 'lcd' is "
            "the Nokia green-grey screen, while the rest keeps the world's "
            "colours (default: from --mode)"
        ),
    )
    parser.add_argument(
        "--sizing",
        choices=("cap", "fill"),
        default=None,
        help=(
            "how the board is sized: 'cap' keeps a fixed, consistent grid scaled "
            "to fill up to --scale; 'fill' grows the grid to fill the terminal at "
            "exactly --scale (default: from --mode)"
        ),
    )
    parser.add_argument(
        "--grid",
        type=_grid_dims,
        default=None,
        metavar="WIDTHxHEIGHT",
        help="logical grid cap for --sizing cap, e.g. 36x20 (default: from --mode)",
    )
    parser.add_argument(
        "--scale",
        type=_positive_int,
        default=None,
        metavar="N",
        help=(
            "cell magnification (k): the max in 'cap' mode, the exact size in "
            "'fill' mode; --food sprites needs k>=2 (default: from --mode)"
        ),
    )
    parser.add_argument(
        "--food",
        choices=FOOD_TYPES,
        default=None,
        help=(
            "how food is drawn: 'diamond' is Nokia Snake's, 'glyphs' are each "
            "world's Unicode symbols, 'sprites' are pixel art, which need --scale "
            f">={MIN_SPRITE_SCALE} and a terminal big enough for the board at that "
            "scale, with 'cap' sizing using the whole --grid (default: from --mode)"
        ),
    )
    parser.add_argument(
        "--start-length",
        type=int,
        choices=START_LENGTHS,
        default=None,
        metavar="N",
        help=(
            f"the length, {START_LENGTHS[0]} to {START_LENGTHS[-1]}, the snake "
            "unrolls to at the start (default: from --mode)"
        ),
    )
    parser.add_argument(
        "--walls",
        action=argparse.BooleanOptionalAction,
        default=None,
        help=(
            "make the board edges solid walls instead of wrapping around "
            "(default: from --mode)"
        ),
    )
    parser.add_argument(
        "--smooth",
        action=argparse.BooleanOptionalAction,
        default=None,
        help=(
            "slide the snake between cells; --no-smooth moves it a whole cell at "
            "a time (default: from --mode)"
        ),
    )
    parser.add_argument(
        "--snake-glyphs",
        choices=SNAKE_GLYPHS,
        default=None,
        help=(
            "the glyphs the snake is drawn with: 'sextants' suit most terminals, "
            "'octants' are finer but need a newer terminal, 'half-blocks' are "
            "coarser but drawn by every terminal (default: from --mode)"
        ),
    )
    parser.add_argument(
        "--demo-strategy",
        choices=sorted(STRATEGIES),
        default=None,
        metavar="STRATEGY",
        help=(
            "which algorithm drives the snake in demo mode (press D); "
            f"one of {', '.join(sorted(STRATEGIES))} (default: from --mode)"
        ),
    )
    return parser


def main(argv: list[str] | None = None) -> None:
    """Parse arguments and launch the app."""
    parser = _build_parser()
    args = parser.parse_args(argv)
    mode = next(mode for mode in MODES if mode.key == args.mode)
    settings = apply_mode(default_settings(), mode.name)
    # Flags override the mode only where given.
    flags: dict[str, object] = {
        "start_world": args.world,
        "world_change": args.world_change,
        "foods_per_world": args.foods_per_world,
        "palette": args.palette,
        "sizing_mode": args.sizing,
        "cell_scale": args.scale,
        "food_type": args.food,
        "start_length": args.start_length,
        "walls": args.walls,
        "smooth_motion": args.smooth,
        "snake_glyphs": args.snake_glyphs,
    }
    overrides = {field: value for field, value in flags.items() if value is not None}
    if args.grid is not None:
        overrides["max_grid_width"], overrides["max_grid_height"] = args.grid
    settings = settings.with_values(**overrides)
    if args.demo_strategy is not None:
        settings = replace(settings, demo_strategy=args.demo_strategy)
    try:
        config = settings.to_config()
    except ValueError as error:
        # Each flag parsed on its own, but together they are invalid.
        parser.error(str(error))
    SnakeApp(config=config, demo_strategy=settings.demo_strategy).run()
