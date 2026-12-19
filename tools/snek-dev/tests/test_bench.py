"""Tests for `snek-dev demo bench`'s logic (`snek_dev.demo.bench`)."""

from dataclasses import replace

import pytest

from snek.config import GameConfig
from snek_dev.demo import bench

WALLED = bench.Board(GameConfig(), 5, 3)
WRAPPING = bench.Board(GameConfig(walls=False), 4, 3)


def _spec(
    strategy: str = "hamiltonian",
    board: bench.Board = WRAPPING,
    seed: int = 0,
    start: tuple[int, int] | None = None,
    max_steps: int = 3000,
) -> bench.GameSpec:
    return bench.GameSpec(strategy, board, seed, start, max_steps)


def _without_time(records: list[bench.GameRecord]) -> list[bench.GameRecord]:
    return [replace(record, seconds=0.0) for record in records]


def test_a_game_that_fills_the_board_is_solved():
    record = bench.play_game(_spec())
    assert record.outcome == "solved"
    assert (
        record.foods == 4 * 3 - 8
    )  # the snake grows in to 8 cells, then eats the rest
    assert record.steps > 0


def test_a_game_that_runs_out_of_steps_times_out():
    record = bench.play_game(_spec(max_steps=1))
    assert (record.outcome, record.steps) == ("timeout", 1)


def test_a_game_that_ends_in_a_collision_died():
    outcomes = {
        bench.play_game(_spec("greedy", WALLED, seed)).outcome for seed in range(10)
    }
    assert "died" in outcomes


def test_the_usual_start_is_recorded_and_replays_when_named():
    """Naming the recorded cell replays the game exactly, so deaths can be replayed."""
    usual = bench.play_game(_spec("greedy", WALLED, seed=3))
    assert usual.start == (5 // 4, 3 // 2)
    named = bench.play_game(_spec("greedy", WALLED, seed=3, start=usual.start))
    assert replace(named, seconds=0.0) == replace(usual, seconds=0.0)


def test_run_plays_every_strategy_start_and_seed_in_order():
    heard: list[bench.GameRecord] = []
    records = bench.run(
        ["greedy", "hamiltonian"],
        WALLED,
        seeds=[4, 5],
        starts=[(0, 0), (2, 1)],
        max_steps=50,
        on_game_done=heard.append,
    )
    assert [(r.strategy, r.start, r.seed) for r in records] == [
        (strategy, start, seed)
        for strategy in ("greedy", "hamiltonian")
        for start in ((0, 0), (2, 1))
        for seed in (4, 5)
    ]
    assert heard == records


def test_run_gives_the_same_games_in_worker_processes():
    args = (["greedy", "floodfill"], WALLED, [0, 1, 2], bench.all_cells(WALLED), 200)
    serial = bench.run(*args, jobs=1)
    heard: list[bench.GameRecord] = []
    parallel = bench.run(*args, jobs=2, on_game_done=heard.append)
    assert _without_time(parallel) == _without_time(serial)
    assert heard == parallel


@pytest.mark.parametrize(
    ("strategies", "jobs", "error"),
    [
        (["nope"], 1, "unknown strategies: nope"),
        (["greedy"], 0, "jobs must be at least 1"),
    ],
)
def test_run_rejects_bad_arguments(strategies, jobs, error):
    with pytest.raises(ValueError, match=error):
        bench.run(strategies, WALLED, [0], [None], jobs=jobs)


def test_all_cells_covers_the_board_row_by_row():
    assert bench.all_cells(bench.Board(GameConfig(), 3, 2)) == [
        (0, 0),
        (1, 0),
        (2, 0),
        (0, 1),
        (1, 1),
        (2, 1),
    ]


def _record(strategy: str, outcome: bench.Outcome, foods: int) -> bench.GameRecord:
    return bench.GameRecord(strategy, 0, (0, 0), outcome, foods, steps=10, seconds=0.5)


def test_summaries_count_outcomes_and_rank_by_mean_food():
    records = [
        _record("a", "died", 1),
        _record("b", "solved", 9),
        _record("a", "timeout", 3),
        *[_record("c", "died", foods) for foods in range(10)],
    ]
    summaries = bench.summarise(records)
    assert [s.strategy for s in summaries] == ["b", "c", "a"]
    a = summaries[2]
    assert (a.games, a.solves, a.deaths, a.timeouts) == (2, 0, 1, 1)
    assert (a.foods_mean, a.foods_median, a.foods_max) == (2, 2, 3)
    assert (a.steps_mean, a.seconds) == (10, 1.0)
    assert summaries[1].foods_p90 == 9


def test_deaths_keeps_only_the_games_that_died():
    records = [
        _record("a", "died", 1),
        _record("a", "solved", 2),
        _record("b", "died", 3),
    ]
    assert bench.deaths(records) == [records[0], records[2]]
