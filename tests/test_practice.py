"""Checks that practice starts and runs while the picked MIDI keyboard isn't there yet.

The real app runs on a stand-in for Flet's page, so no window is opened.
"""
import asyncio
import threading
import time
from types import SimpleNamespace

import pytest

pytest.importorskip("flet")

import chord_loop
import midi_input
import piano_drawer
from settings import ADVANCE_MODES, Settings

PIANO = "Kawai ES120"


class FakePage:
    """The parts of ft.Page that the app uses."""
    width, height = 1200, 900

    def __init__(self):
        self.window = SimpleNamespace()
        self.tasks = []

    def add(self, *_):
        pass

    def update(self):
        pass

    def run_task(self, function, *args):
        self.tasks.append(asyncio.ensure_future(function(*args)))


class FakePiano:
    """A MIDI input that lists the piano. Opening it hangs until it is switched on, as with a paired Bluetooth piano."""

    def __init__(self):
        self.ports = [PIANO]
        self.callback = None
        self.switched_on = threading.Event()

    def open_port(self, _index):
        self.switched_on.wait(10)

    def close_port(self):
        pass


async def until(condition, seconds=3):
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, "it took too long"
        await asyncio.sleep(0.01)


@pytest.fixture
def piano(monkeypatch, tmp_path):
    settings = Settings()
    settings.path = tmp_path / "settings.json"
    settings.interval = 0.2
    settings.show_help = False
    settings.kinds = {"Major"}
    monkeypatch.setattr(Settings, "load", classmethod(lambda cls: settings))
    monkeypatch.setattr(Settings, "save", lambda self: None)
    piano = FakePiano()
    monkeypatch.setattr(midi_input, "default_input", lambda: piano)
    yield piano
    piano.switched_on.set()


@pytest.mark.parametrize("advance", ADVANCE_MODES)
def test_practice_runs_while_it_waits_for_the_keyboard(piano, advance):
    async def session():
        app = chord_loop.App(FakePage())
        app.settings.advance = advance
        shown = []

        def chords_shown():
            if app.shown and app.shown not in shown:
                shown.append(app.shown)
            return len(shown)

        def played():
            """Play the chord on screen, and tell whether one was counted as played."""
            for note in piano_drawer.chord_pitches(app.shown.name):
                piano.callback((0x90, note, 90), 0.0)
            counted = any(seconds is not None for seconds in app.switches)
            for note in piano_drawer.chord_pitches(app.shown.name) if counted else ():
                piano.callback((0x80, note, 0), 0.0)
            return counted

        try:
            device, status, _ = app.midi_menu
            device.value = PIANO
            before = time.monotonic()
            device.on_select(SimpleNamespace(control=device))
            assert time.monotonic() - before < 1, "picking the keyboard froze the app"
            assert "Waiting for" in status.value

            app.start()
            await until(lambda: chords_shown() >= 3)  # On the timer
            assert app.midi.status() == midi_input.WAITING
            assert app.switches == []  # Nothing counts yet

            piano.switched_on.set()
            await until(lambda: app.midi.status() == midi_input.CONNECTED)
            app.midi.held.clear()
            await until(played)
        finally:
            app.session += 1
            app.midi.stop()
            piano.switched_on.set()
            await asyncio.gather(*app.page.tasks)

    asyncio.run(session())
