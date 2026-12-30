"""Find the running app's screens, each as its own type."""

from typing import Any

from textual.app import App
from textual.screen import Screen

from snek.screens import GameScreen


def current[S: Screen[Any]](app: App[Any], kind: type[S]) -> S:
    """The screen the app is showing, which must be of one kind."""
    return _checked(app.screen, kind)


def assert_showing(app: App[Any], kind: type[Screen[Any]]) -> None:
    """Check which kind of screen the app is showing."""
    current(app, kind)


def installed_game_screen(app: App[Any]) -> GameScreen:
    """The installed game screen, whether or not another covers it."""
    return _checked(app.get_screen("game"), GameScreen)


def _checked[S: Screen[Any]](screen: object, kind: type[S]) -> S:
    # Taken as an ``object``: Textual's ``Screen[object]`` would narrow to ``Never``,
    # and code analysis then loses every use of the screen, and after a second
    # check, the rest of the function.
    assert isinstance(screen, kind), f"expected {kind.__name__}, not {screen!r}"
    return screen
