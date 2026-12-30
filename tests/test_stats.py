"""Checks what practising on a MIDI keyboard adds up to, that it survives a restart, and the view that shows it."""
import asyncio
import time
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

import midi_input
import piano_drawer
import stats
from settings import Settings
from stats import Result, Stats

DAY = datetime(2026, 12, 30, 15, 0)


def result(chord, previous=None, seconds=1.0, days_ago=0):
    return Result(DAY - timedelta(days=days_ago), "Piano", chord, previous, seconds)


def filled(path=None):
    kept = Stats(path)
    for r in (result("c", None, 1.0, 1), result("g", "c", 3.0, 1), result("g", "c", None), result("g", "c", 5.0),
              result("c", "g", 1.0), result("f#-", "c", None)):
        kept.add(r)
    return kept


def test_totals_chords_changes_and_days():
    kept = filled()
    total = kept.total()
    assert (total.count, total.played, total.average) == (6, 4, 2.5)
    chords = dict(kept.chords())
    assert (chords["g"].average, chords["g"].played, chords["g"].count) == (4.0, 2, 3)
    assert [name for name, _ in kept.chords()] == ["f#-", "g", "c"]  # Never played, then the slowest
    pairs = kept.pairs()
    assert pairs[0][0] == ("c", "g") and pairs[0][1].accuracy == pytest.approx(2 / 3)
    assert {name for name, _ in pairs[1:]} == {("c", "f#-"), ("g", "c")}  # Too few results to rank first
    assert [(day.day, s.count) for day, s in kept.days()] == [(29, 2), (30, 4)]


def test_only_the_last_days_with_practice():
    kept = Stats()
    for n in range(0, 60, 3):
        kept.add(result("c", days_ago=n))
    days = kept.days()
    assert len(days) == 14 and days[-1][0] == DAY.date() and days == sorted(days)


def test_results_survive_a_restart_and_a_damaged_file(tmp_path):
    path = tmp_path / "app" / stats.FILE
    kept = filled(path)
    assert Stats(path).results == kept.results
    with open(path, "ab") as file:
        file.write(b'\n{"time": "2026-12-30T15:0\nnull\n[]\n\xff\n{}\n'
                   b'{"time":"2026-12-30T15:00:00","instrument":"Piano","chord":"h","previous":null,"seconds":1}\n'
                   b'{"time":"2026-12-30T15:00:00","instrument":"Piano","chord":["c"],"previous":null,"seconds":1}\n'
                   b'{"time":"2026-12-30T15:00:00","instrument":"Piano","chord":"c","previous":null,"seconds":NaN}\n')
    assert Stats(path).results == kept.results


def test_reset(tmp_path):
    path = tmp_path / stats.FILE
    kept = filled(path)
    kept.reset()
    assert kept.results == [] and not path.exists() and Stats(path).results == []
    kept.reset()  # Nothing to delete is fine


def test_a_folder_that_cannot_be_written_does_not_stop_practice(tmp_path):
    (tmp_path / "file").write_text("")
    kept = filled(tmp_path / "file" / stats.FILE)
    assert len(kept.results) == 6 and not kept.saved


# The app, on a stand-in for Flet's page

class FakePage:
    width, height = 1200, 900

    def __init__(self):
        self.window, self.tasks = SimpleNamespace(), []

    def add(self, *_):
        pass

    def update(self):
        pass

    def run_task(self, function, *args):
        self.tasks.append(asyncio.ensure_future(function(*args)))


def controls(control):
    yield control
    for child in [getattr(control, "content", None), *(getattr(control, "controls", None) or [])]:
        if child is not None and not isinstance(child, str):
            yield from controls(child)


def texts(app):
    return [c.value for c in controls(app.root.content) if type(c).__name__ == "Text"]


def click(app, label):
    button, = [c for c in controls(app.root.content) if label in (getattr(c, "content", None), getattr(c, "tooltip", None))]
    button.on_click(None)


@pytest.fixture
def make_app(monkeypatch, tmp_path):
    pytest.importorskip("flet")
    import chord_loop
    piano = SimpleNamespace(ports=["Piano 1"], callback=None, open_port=lambda _: None, close_port=lambda: None)
    monkeypatch.setattr(midi_input, "default_input", lambda: piano)

    def make(device="Piano 1"):
        settings = Settings(tmp_path / "settings.json")
        settings.midi_device, settings.interval, settings.show_help = device, 0.3, False
        monkeypatch.setattr(Settings, "load", classmethod(lambda cls: settings))
        return chord_loop.App(FakePage()), piano
    return make


async def finish(app):
    app.session += 1
    app.midi.stop()
    await asyncio.gather(*app.page.tasks)


async def until(condition):
    end = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < end, "it took too long"
        await asyncio.sleep(0.01)


def test_a_session_is_kept_and_shown(make_app):
    async def session():
        app, piano = make_app()
        app.open_stats()
        assert "No results yet" in texts(app)
        app.on_key(SimpleNamespace(key="Escape"))
        assert app.root.content.data == "menu"
        await until(lambda: app.midi.status() == midi_input.CONNECTED)
        app.start()
        await until(lambda: len(app.stats.results) >= 2)  # Missed: nothing played
        shown = app.shown
        for note in piano_drawer.chord_pitches(shown.name):
            piano.callback((0x90, note, 90), 0.0)
        await until(lambda: any(r.seconds is not None for r in app.stats.results))
        first, second = app.stats.results[:2]
        assert first.previous is None and second.previous == first.chord and first.seconds is None
        app.open_menu()
        await asyncio.sleep(0.1)
        count = len(app.stats.results)
        await finish(app)

        app, _ = make_app()  # After a restart
        click(app, "Your progress on a MIDI keyboard")
        assert str(count) in texts(app) and any("→" in t for t in texts(app))
        click(app, "Reset")
        assert any("can't be undone" in t for t in texts(app))
        click(app, "Keep")
        assert app.stats.results
        click(app, "Reset")
        click(app, "Delete")
        assert "No results yet" in texts(app) and not app.stats.path.exists()
        await finish(app)
    asyncio.run(session())


def test_without_a_keyboard_nothing_is_kept(make_app):
    async def session():
        app, _ = make_app(device=None)
        app.start()
        await until(lambda: app.shown)
        first = app.shown
        await until(lambda: app.shown is not first)
        await asyncio.sleep(0.4)
        assert app.stats.results == [] and not app.stats.path.exists()
        await finish(app)
    asyncio.run(session())
