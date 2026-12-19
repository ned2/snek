"""Benchmark the demo strategies: play many seeded games headlessly and summarise them.

Every game is reproducible from its strategy, settings, seed and start cell, whatever the
number of worker processes, so a death in a summary can be replayed exactly.
"""

import random
import statistics
import time
from collections.abc import Callable, Iterable, Iterator, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from itertools import starmap
from typing import Literal

from snek.config import GameConfig
from snek.demo import STRATEGIES
from snek.game import Game
from snek.game_rules import Position

Outcome = Literal["solved", "died", "timeout"]

# Large enough for the Hamiltonian strategy to fill a 20x10 board (about 5,300 steps), small
# enough to bound strategies that survive by circling.
DEFAULT_MAX_STEPS = 15_000


@dataclass(frozen=True)
class Board:
    """The board and rules every game is played on."""

    config: GameConfig
    width: int
    height: int


@dataclass(frozen=True)
class GameRecord:
    """One game's outcome; its strategy, seed and start replay it exactly."""

    strategy: str
    seed: int
    start: Position
    outcome: Outcome
    foods: int
    steps: int
    seconds: float


@dataclass(frozen=True)
class Summary:
    """One strategy's games, summarised."""

    strategy: str
    games: int
    solves: int
    deaths: int
    timeouts: int
    foods_mean: float
    foods_median: float
    foods_p90: int
    foods_max: int
    steps_mean: float
    seconds: float


@dataclass(frozen=True)
class GameSpec:
    """Everything one game needs: picklable, so it can run in a worker process."""

    strategy: str
    board: Board
    seed: int
    start: Position | None
    max_steps: int


def play_game(spec: GameSpec) -> GameRecord:
    """Play one headless game, steering with the strategy until it ends or runs out of steps.

    The game is reset onto its start cell even when that is the usual one, so a game that
    started there replays the same way when its cell is named.
    """
    began = time.perf_counter()
    board = spec.board
    game = Game(
        board.width, board.height, config=board.config, rng=random.Random(spec.seed)
    )
    start = game.snake[0] if spec.start is None else spec.start
    game.reset(start=start)
    strategy = STRATEGIES[spec.strategy](game)
    steps = 0
    while not game.game_over and steps < spec.max_steps:
        strategy.play_step()
        steps += 1
    outcome: Outcome = "solved" if game.won else "died" if game.game_over else "timeout"
    return GameRecord(
        strategy=spec.strategy,
        seed=spec.seed,
        start=start,
        outcome=outcome,
        foods=game.foods_eaten,
        steps=steps,
        seconds=time.perf_counter() - began,
    )


def all_cells(board: Board) -> list[Position]:
    """Every cell of the board, row by row."""
    return [(x, y) for y in range(board.height) for x in range(board.width)]


def run(
    strategies: Sequence[str],
    board: Board,
    seeds: Sequence[int],
    starts: Sequence[Position | None],
    max_steps: int = DEFAULT_MAX_STEPS,
    jobs: int = 1,
    on_game_done: Callable[[GameRecord], None] | None = None,
) -> list[GameRecord]:
    """Play every seed from every start with every strategy, in `jobs` processes.

    The records come back in the same order for any `jobs`: by strategy, then start, then
    seed. `on_game_done` hears about each game as it finishes, in that order.
    """
    unknown = sorted(set(strategies) - set(STRATEGIES))
    if unknown:
        raise ValueError(f"unknown strategies: {', '.join(unknown)}")
    if jobs < 1:
        raise ValueError(f"jobs must be at least 1, got {jobs}")
    records: list[GameRecord] = []
    executor = ProcessPoolExecutor(max_workers=jobs) if jobs > 1 else None
    try:
        specs = [
            GameSpec(strategy, board, seed, start, max_steps)
            for strategy in strategies
            for start in starts
            for seed in seeds
        ]
        for record in _play_all(specs, executor, jobs):
            records.append(record)
            if on_game_done is not None:
                on_game_done(record)
    finally:
        if executor is not None:
            executor.shutdown()
    return records


def _play_all(
    specs: list[GameSpec], executor: ProcessPoolExecutor | None, jobs: int
) -> Iterator[GameRecord]:
    """Play the games here, or spread them across the executor's `jobs` workers."""
    if executor is None:
        return map(play_game, specs)
    # Small chunks keep progress flowing; more than one game each keeps pickling cheap.
    chunksize = max(1, min(8, len(specs) // (8 * jobs)))
    return executor.map(play_game, specs, chunksize=chunksize)


def summarise(records: Iterable[GameRecord]) -> list[Summary]:
    """One summary per strategy, best first: by mean foods eaten, then name."""
    by_strategy: dict[str, list[GameRecord]] = {}
    for record in records:
        by_strategy.setdefault(record.strategy, []).append(record)
    summaries = list(starmap(_summary, by_strategy.items()))
    return sorted(
        summaries, key=lambda summary: (-summary.foods_mean, summary.strategy)
    )


def _summary(strategy: str, games: list[GameRecord]) -> Summary:
    foods = sorted(game.foods for game in games)
    outcomes = [game.outcome for game in games]
    return Summary(
        strategy=strategy,
        games=len(games),
        solves=outcomes.count("solved"),
        deaths=outcomes.count("died"),
        timeouts=outcomes.count("timeout"),
        foods_mean=statistics.mean(foods),
        foods_median=statistics.median(foods),
        foods_p90=foods[min(len(foods) - 1, int(0.9 * len(foods)))],
        foods_max=foods[-1],
        steps_mean=statistics.mean(game.steps for game in games),
        seconds=sum(game.seconds for game in games),
    )


def deaths(records: Iterable[GameRecord]) -> list[GameRecord]:
    """The games that ended in a death, in the order they were played."""
    return [record for record in records if record.outcome == "died"]
