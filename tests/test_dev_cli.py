"""Tests for the `snek-dev` command line (`snek_dev.cli`)."""

import json
import re
import shlex

import pytest
from typer.testing import CliRunner

from snek.demo import STRATEGIES
from snek_dev.cli import app, main

runner = CliRunner()

# Rich colours its output where it detects a colour-capable CI (GitHub Actions does).
_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def _plain(text: str) -> str:
    """`text` without colour codes and with whitespace collapsed, for matching messages."""
    return " ".join(_ANSI.sub("", text).split())


def _bench(*args: str) -> str:
    result = runner.invoke(app, ["demo", "bench", "--jobs", "1", *args])
    assert result.exit_code == 0, result.output
    return result.stdout


def _bench_json(*args: str) -> dict:
    return json.loads(_bench("--json", *args))


@pytest.mark.parametrize("args", [[], ["demo"]])
def test_no_command_shows_help(args):
    output = _plain(runner.invoke(app, args).output)
    assert "Usage" in output
    assert "--install-completion" not in output


def test_bench_prints_a_table_of_every_strategy_by_default():
    output = _bench("--grid", "4x3", "--seeds", "2", "--max-steps", "100")
    for name in STRATEGIES:
        assert name in output
    assert "grid=4x3" in output


def test_bench_json_records_the_settings_and_every_game():
    data = _bench_json(
        "hamiltonian", "--no-walls", "--grid", "4x3", "--start", "all", "--seeds", "2"
    )
    assert data["settings"] == {
        "mode": "classic",
        "grid": "4x3",
        "walls": False,
        "start_length": 8,
        "start": "all",
        "seeds": 2,
        "first_seed": 0,
        "max_steps": 15_000,
    }
    assert len(data["games"]) == 4 * 3 * 2
    assert "seconds" not in data["games"][0]
    assert "seconds" not in data["summaries"][0]
    assert [s["strategy"] for s in data["summaries"]] == ["hamiltonian"]
    assert data["summaries"][0]["solves"] == 24


def test_bench_takes_its_board_and_rules_from_the_mode():
    settings = _bench_json("greedy", "--mode", "arena", "--seeds", "1")["settings"]
    assert (settings["grid"], settings["walls"], settings["start_length"]) == (
        "36x20",
        False,
        3,
    )


def test_bench_flags_override_the_mode():
    data = _bench_json(
        "greedy", "--mode", "arena", "--walls", "--start-length", "2",
        "--grid", "5x3", "--start", "4,2", "--seeds", "3", "--first-seed", "7",
    )  # fmt: skip
    settings = data["settings"]
    assert (settings["grid"], settings["walls"], settings["start_length"]) == (
        "5x3",
        True,
        2,
    )
    assert [(g["seed"], g["start"]) for g in data["games"]] == [
        (s, [4, 2]) for s in (7, 8, 9)
    ]


def test_bench_lists_deaths_with_a_command_that_replays_the_first():
    output = _bench("greedy", "--grid", "5x3", "--start", "all", "--seeds", "2")
    died, replay = next(
        (line, following)
        for line, following in zip(
            output.splitlines(), output.splitlines()[1:], strict=False
        )
        if line.startswith("greedy died")
    )
    assert replay.strip().startswith("snek-dev demo bench greedy ")
    args = shlex.split(replay)[3:]
    games = _bench_json(*args)["games"]
    assert [game["outcome"] for game in games] == ["died"]
    seed, start = games[0]["seed"], games[0]["start"]
    assert f"seed {seed} from {start[0]},{start[1]}" in died


@pytest.mark.parametrize(
    ("args", "error"),
    [
        (["nope"], "unknown nope"),
        (["--mode", "nope"], "'nope' is not one of"),
        (["--grid", "wide"], "is not WIDTHxHEIGHT"),
        (["--grid", "1x1"], "at least 2 cells"),
        (["--start", "middle"], "is not default, all or X,Y"),
        (["--start", "9,9", "--grid", "5x3"], "outside the 5x3 board"),
        (["--seeds", "0"], "--seeds"),
    ],
)
def test_bench_rejects_bad_options(args, error):
    result = runner.invoke(app, ["demo", "bench", *args])
    assert result.exit_code == 2
    assert error in _plain(result.output)


def test_the_entry_point_runs_the_app(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["snek-dev", "--help"])
    with pytest.raises(SystemExit) as exit_info:
        main()
    assert exit_info.value.code == 0
    assert "demo" in capsys.readouterr().out


def test_bench_json_is_the_same_for_identical_runs():
    args = (
        "greedy",
        "hamiltonian",
        "--grid",
        "5x3",
        "--start",
        "all",
        "--max-steps",
        "200",
    )
    assert _bench("--json", *args) == _bench("--json", *args)
