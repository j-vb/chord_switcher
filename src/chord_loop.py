"""The chord switcher app, built with Flet.

The menu picks an instrument and the kinds of chord, and the practice view shows
a random chord every few seconds, with its chart when help is on. The charts are
drawn by the drawer modules as Pillow images. On the piano, a MIDI keyboard can
check the chord played and move on once it is right.
"""
import asyncio
import io
import random
import time
from datetime import datetime
from pathlib import Path

import flet as ft
from PIL import Image, ImageChops

import chart_common
import chord_detect
import fretted_drawer
import midi_input
import piano_drawer
import stats
import stats_view
from settings import (
    ADVANCE_MODES, CHORD_KINDS, DEPTH_LABELS, SEVENTH_KINDS, DRAWERS, FRETBOARD_DRAWERS, MAX_INTERVAL, MIN_INTERVAL, Settings,
)

# Short names for the menus
INVERSION_LABELS = ("Root", "1st", "2nd", "3rd")
NO_MIDI = "off"  # The MIDI menu's key for no input

ACCENT = chart_common.ACCENT  # The charts' highlight colour, used as the app's seed colour
CHART_BG = chart_common.PAGE
TICK = 0.03  # Seconds between timer updates
CORRECT_HOLD = 0.4  # Seconds a correctly played chord stays before the next one
MIDI_REFRESH = 1.0  # Seconds between updates of the MIDI inputs in the menu
RELAYOUT_DELAY = 0.3  # Seconds after the last resize before the chart is drawn again
# Fonts don't all have the sharp, flat and other chord symbols, so a bundled one fills in
ASSETS = Path(__file__).resolve().parent / "assets"
FONTS = {"Symbols": "fonts/DejaVuSans-Bold.ttf"}
SYMBOLS = ft.TextStyle(font_family_fallback=list(FONTS))

WINDOW_SIZE = (1000, 700)
PRACTICE_PADDING = 36  # Around the practice view, left and right
CHART_PADDING = 12  # Inside the panel around the chart
# Height in the practice view that isn't the chart: bar, chord name, timer and gaps
PRACTICE_CHROME = 270
FEEDBACK_HEIGHT = 34  # The line under the chord name that shows what the MIDI keyboard plays
MIN_WINDOW_SIZE = (820, 640)


CHART_MARGIN = 12  # Pixels of background kept around a cropped chart


def chart_png(image):
    """A chart as PNG, cropped to what is drawn, since the drawers leave empty cells."""
    image = image.convert("RGB")
    box = ImageChops.difference(image, Image.new("RGB", image.size, CHART_BG)).getbbox()
    if box:
        left, top, right, bottom = box
        image = image.crop((max(0, left - CHART_MARGIN), max(0, top - CHART_MARGIN),
                            min(image.width, right + CHART_MARGIN), min(image.height, bottom + CHART_MARGIN)))
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


class Chord:
    """A chord to show: its name, its inversion on the piano and, with help, its chart.

    A chart with many cards is laid out in the number of columns that draws them
    largest in the chart's space, given as (width, height). Drawing a chord again
    for another space takes the inversion it had.
    """

    def __init__(self, name, settings, space, inversion=None):
        self.name = name
        self.title = chart_common.chord_title(name)
        self.inversion = None
        self.chart = None
        self.columns = None
        options = {}
        if settings.drawer is piano_drawer:
            self.inversion = inversion if inversion is not None else piano_drawer.pick_inversion(
                name, sorted(settings.inversions))
            options["inversion"] = self.inversion
        elif settings.drawer in FRETBOARD_DRAWERS:
            options["depth"] = settings.depth
        if settings.drawer is fretted_drawer:
            options.update(instrument=settings.instrument, tuning=settings.tuning)
        if not settings.show_help:
            return
        if settings.drawer in FRETBOARD_DRAWERS:
            count = settings.drawer.card_count(name, **options)
            options["columns"] = self.columns = fretted_drawer.best_columns(count, *space)
        self.chart = chart_png(settings.drawer.render_chord(name, 1.0, **options))

    @property
    def inversion_name(self):
        return "" if self.inversion is None else piano_drawer.INVERSION_NAMES[self.inversion]


def card(title, *controls, expand=None):
    """A rounded panel with a title."""
    return ft.Container(
        content=ft.Column(
            [ft.Text(title, size=20, weight=ft.FontWeight.W_700), *controls],
            spacing=0,
            scroll=ft.ScrollMode.AUTO,  # For small windows
        ),
        padding=28,
        border_radius=24,
        bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
        border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
        expand=expand,
    )


def field(label, control, top=22):
    """A small heading over a control."""
    return ft.Column(
        [ft.Text(label.upper(), size=12, weight=ft.FontWeight.W_600, color=ft.Colors.ON_SURFACE_VARIANT),
         control],
        spacing=10,
        margin=ft.Margin.only(top=top),
    )


def segments(values, labels):
    return [ft.Segment(value=str(value), label=ft.Text(label)) for value, label in zip(values, labels)]


def switch_row(title, text, value, on_change, top=26):
    """A setting that is on or off, with a line about what it does."""
    return ft.Container(
        content=ft.Row(
            [ft.Column([ft.Text(title, size=16, weight=ft.FontWeight.W_600),
                        ft.Text(text, size=13, color=ft.Colors.ON_SURFACE_VARIANT)],
                       spacing=2, expand=True),
             ft.Switch(value=value, on_change=on_change)],
        ),
        margin=ft.Margin.only(top=top),
    )


class App:
    def __init__(self, page: ft.Page):
        self.page = page
        self.settings = Settings.load()
        self.stats = stats.Stats(self.settings.path and self.settings.path.with_name(stats.FILE))
        self.session = 0  # Raised when a practice session ends, which stops its timer
        self.last_chord = None
        self.shown = None  # The Chord on screen
        self.resizes = 0  # Counts window resizes, so only the last one redraws the chart
        self.switches = []  # Per chord of this session: seconds until it was played, or None when it wasn't
        self.midi = midi_input.MidiInput(chord_detect.HeldNotes())
        self.apply_midi()
        self.midi.start()

        page.title = "Chord Switcher"
        page.window.icon = str(ASSETS / "logo.ico")  # Only Windows shows it
        page.theme_mode = ft.ThemeMode.SYSTEM
        page.theme = ft.Theme(color_scheme_seed=ACCENT)
        page.dark_theme = ft.Theme(color_scheme_seed=ACCENT)
        page.padding = 0
        page.fonts = FONTS
        page.window.width, page.window.height = WINDOW_SIZE
        page.window.min_width, page.window.min_height = MIN_WINDOW_SIZE
        page.on_keyboard_event = self.on_key
        page.on_resize = self.on_resize

        self.root = ft.AnimatedSwitcher(
            content=self.menu_view(),
            transition=ft.AnimatedSwitcherTransition.FADE,
            duration=220,
            reverse_duration=120,
            expand=True,
        )
        page.add(ft.SafeArea(self.root, expand=True))
        page.run_task(self.watch_midi, self.session)

    # Navigation

    def show(self, view):
        self.root.content = view
        self.page.update()

    def open_menu(self):
        self.session += 1
        self.show(self.menu_view())
        self.page.run_task(self.watch_midi, self.session)

    def open_stats(self, **options):
        """Show the results of practising on a MIDI keyboard."""
        self.session += 1  # The menu's updates stop
        self.show(stats_view.view(self.stats, card, SYMBOLS, self.open_menu, self.open_stats, **options))

    def start(self):
        if not self.settings.chords():
            return
        self.settings.save()
        self.session += 1
        self.switches = []
        self.show(self.practice_view())
        self.page.run_task(self.practice, self.session)

    def apply_midi(self):
        """Pass the MIDI settings on to the connection."""
        s = self.settings
        self.midi.want(s.midi_device)
        self.midi.configure(s.roll_window / 1000, s.sustain)

    def midi_on(self):
        """Whether practice uses MIDI: on the piano, with an input picked and a MIDI system to find it."""
        return self.settings.uses_midi and self.midi.available

    def listening(self):
        """Whether the chords played on a MIDI keyboard count now."""
        return self.midi_on() and self.midi.status() == midi_input.CONNECTED

    def midi_status(self):
        """A short line about the MIDI connection, for the menu and the practice view."""
        status = self.midi.status()
        if status == midi_input.UNAVAILABLE:
            return f"MIDI is not available: {self.midi.error}"
        if status == midi_input.OFF:
            return "No MIDI keyboard: the chords change on the timer"
        if status == midi_input.WAITING:
            return f"Waiting for {self.settings.midi_device}. Plug it in, or pick another input"
        return f"Connected to {self.midi.connected}"

    def short_midi_status(self):
        """The MIDI connection in a few words, for the practice view."""
        if self.midi.status() == midi_input.WAITING:
            return f"Waiting for {self.settings.midi_device}"
        return self.score()

    def on_key(self, e: ft.KeyboardEvent):
        if e.key == "Escape" and (self.root.content.data == "stats" or isinstance(self.root.content.data, Practice)):
            self.open_menu()
        elif e.key == "Enter" and self.root.content.data == "menu":
            self.start()

    def toggle_theme(self, _):
        dark = self.page.theme_mode == ft.ThemeMode.DARK or (
            self.page.theme_mode == ft.ThemeMode.SYSTEM and self.page.platform_brightness == ft.Brightness.DARK)
        self.page.theme_mode = ft.ThemeMode.LIGHT if dark else ft.ThemeMode.DARK
        self.page.update()

    # The menu

    def menu_view(self):
        s = self.settings

        hint = ft.Text("", size=14, color=ft.Colors.ON_SURFACE_VARIANT)
        start_button = ft.FilledButton(
            "Start",
            icon=ft.Icons.PLAY_ARROW_ROUNDED,
            on_click=lambda _: self.start(),
            height=54,
            width=180,
            style=ft.ButtonStyle(
                text_style=ft.TextStyle(size=17, weight=ft.FontWeight.W_600),
                shape=ft.RoundedRectangleBorder(radius=16),
            ),
        )

        def refresh_start():
            none = not s.chords()
            start_button.disabled = none
            hint.value = "Pick at least one kind of chord" if none else "Press Enter to start"

        # Depth for instruments with a fretboard, inversions for the piano
        def pick_depth(e):
            """Up to two parts of the neck together. All three, none, or All itself means All."""
            clicked = set(e.control.selected)
            picked = set(clicked)
            parts = [name for name in chart_common.DEPTHS if name != "All"]
            if "All" in picked and "All" not in s.depth:
                picked = {"All"}
            picked.discard("All")
            if not picked or picked == set(parts):
                picked = {"All"}
            s.depth = tuple(name for name in chart_common.DEPTHS if name in picked)
            s.save()
            if picked != clicked:
                # The button keeps its own selection when changed from its event, so a new one replaces it
                depth_field.controls[1] = depth_button()
                depth_field.update()

        def depth_button():
            return ft.SegmentedButton(
                segments=segments(chart_common.DEPTHS, DEPTH_LABELS.values()),
                selected=list(s.depth),
                allow_multiple_selection=True,
                allow_empty_selection=True,
                show_selected_icon=False,
                on_change=pick_depth,
            )

        depth_field = field("How deep on the fretboard", depth_button())
        # Inversions are chips that each turn one on or off. A multi-select SegmentedButton
        # sometimes worked out a click from an old selection and dropped several at once.
        all_inversions = set(range(len(INVERSION_LABELS)))

        def set_inversions(numbers):
            """Pick these inversions, at least one, and redraw the chips: All follows the
            others, and a chip keeps its own state when changed from its event."""
            if numbers:
                s.inversions = numbers
                s.save()
            inversion_row.controls = inversion_chips()
            inversion_row.update()

        def chip(label, selected, on_select):
            return ft.Chip(
                label=ft.Text(label, size=14),
                selected=selected,
                show_checkmark=False,
                on_select=on_select,
                shape=ft.RoundedRectangleBorder(radius=12),
            )

        def inversion_chips():
            # All picks every inversion, and clicked again goes back to root position only
            every = s.inversions == all_inversions
            chips = [chip("All", every, lambda _: set_inversions({0} if every else set(all_inversions)))]
            for number in sorted(all_inversions):
                chips.append(chip(INVERSION_LABELS[number], number in s.inversions,
                                  lambda e, n=number: set_inversions(
                                      s.inversions | {n} if e.control.selected else s.inversions - {n})))
            return chips

        inversion_row = ft.Row(inversion_chips(), wrap=True, spacing=6, run_spacing=6)
        inversion_field = field("Inversions", inversion_row)
        midi_fields = self.midi_fields()

        # A tuning switch for instruments with more than one common tuning
        tuning_field = field("Tuning", ft.Container())

        def pick_tuning(e):
            s.tunings[s.instrument] = e.control.selected[0]
            s.save()

        def show_instrument_options():
            depth_field.visible = s.drawer in FRETBOARD_DRAWERS
            inversion_field.visible = s.drawer is piano_drawer
            for control in midi_fields:
                control.visible = s.drawer is piano_drawer
            tunings = s.tunings_of()
            tuning_field.visible = bool(tunings)
            if tunings:
                tuning_field.controls[1] = ft.SegmentedButton(
                    segments=[ft.Segment(value=t.name, label=ft.Text(fretted_drawer.tuning_label(t), style=SYMBOLS))
                              for t in tunings],
                    selected=[s.tuning],
                    show_selected_icon=False,
                    on_change=pick_tuning,
                )

        def pick_instrument(e):
            s.instrument = e.control.value
            s.save()
            show_instrument_options()
            self.page.update()

        show_instrument_options()

        interval_text = ft.Text(f"{s.interval} s", size=15, weight=ft.FontWeight.W_600, width=44,
                                text_align=ft.TextAlign.RIGHT)

        def set_interval(e):
            s.interval = int(e.control.value)
            s.save()
            interval_text.value = f"{s.interval} s"
            interval_text.update()

        interval = ft.Row(
            [ft.Slider(value=s.interval, min=MIN_INTERVAL, max=MAX_INTERVAL,
                       divisions=MAX_INTERVAL - MIN_INTERVAL, on_change=set_interval, expand=True,
                       padding=0),
             interval_text],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

        def set_help(e):
            s.show_help = e.control.value
            s.save()

        help_row = switch_row("Show chart", "Draw each chord on the instrument", s.show_help, set_help)

        practice = card(
            "Practice",
            field("Instrument", ft.Dropdown(
                options=[ft.DropdownOption(key=name, text=name) for name in DRAWERS],
                value=s.instrument,
                on_select=pick_instrument,
                width=240,
                menu_height=360,
                border_radius=14,
            ), top=18),
            tuning_field,
            depth_field,
            inversion_field,
            field("Change chord every", interval),
            help_row,
            *midi_fields,
            expand=3,
        )

        def kind_chip(kind):
            def toggle(e):
                (s.kinds.add if e.control.selected else s.kinds.discard)(kind)
                s.save()
                if kind == "Seventh":
                    seventh_chips.visible = kind in s.kinds
                refresh_start()
                self.page.update()

            example = chart_common.chord_title("c" + CHORD_KINDS[kind])
            return ft.Chip(
                label=ft.Row([ft.Text(kind, size=15, weight=ft.FontWeight.W_500, expand=True),
                              ft.Text(example, size=15, color=ft.Colors.ON_SURFACE_VARIANT, style=SYMBOLS)],
                             expand=True),
                selected=kind in s.kinds,
                show_checkmark=False,
                on_select=toggle,
                shape=ft.RoundedRectangleBorder(radius=14),
                padding=ft.Padding.symmetric(horizontal=8, vertical=10),
            )

        def seventh_chip(name):
            """A kind of seventh, picked under Seventh."""
            def toggle(e):
                (s.sevenths.add if e.control.selected else s.sevenths.discard)(name)
                s.save()
                refresh_start()
                self.page.update()

            return ft.Chip(
                label=ft.Row([ft.Text(name, size=14),
                              ft.Text(chart_common.chord_title("c" + SEVENTH_KINDS[name]), size=14,
                                      color=ft.Colors.ON_SURFACE_VARIANT, style=SYMBOLS)],
                             spacing=6, tight=True),
                selected=name in s.sevenths,
                show_checkmark=False,
                on_select=toggle,
                shape=ft.RoundedRectangleBorder(radius=12),
            )

        # The kinds of seventh, shown under Seventh while it is picked
        seventh_chips = ft.Row([seventh_chip(name) for name in SEVENTH_KINDS], wrap=True, spacing=6, run_spacing=6,
                               margin=ft.Margin.only(left=16), visible="Seventh" in s.kinds)

        kind_controls = []
        for kind in CHORD_KINDS:
            kind_controls.append(kind_chip(kind))
            if kind == "Seventh":
                kind_controls.append(seventh_chips)

        chords = card(
            "Chords",
            ft.Text("Pick at least one", size=13, color=ft.Colors.ON_SURFACE_VARIANT),
            ft.Column(kind_controls, spacing=10, margin=ft.Margin.only(top=18),
                      horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
            expand=2,
        )

        refresh_start()

        header = ft.Row(
            [ft.Image(src="logo.png", width=64, height=64, filter_quality=ft.FilterQuality.MEDIUM,
                      exclude_from_semantics=True, margin=ft.Margin.only(right=8)),
             ft.Column([ft.Text("Chord Switcher", size=36, weight=ft.FontWeight.W_800),
                        ft.Text("Practise recognising and playing chords.", size=16,
                                color=ft.Colors.ON_SURFACE_VARIANT)],
                       spacing=2, expand=True),
             ft.IconButton(icon=ft.Icons.INSIGHTS_ROUNDED, tooltip="Your progress on a MIDI keyboard",
                           on_click=lambda _: self.open_stats()),
             ft.IconButton(icon=ft.Icons.CONTRAST_ROUNDED, tooltip="Light or dark",
                           on_click=self.toggle_theme)],
            vertical_alignment=ft.CrossAxisAlignment.START,
        )

        return ft.Container(
            content=ft.Column(
                [header,
                 ft.Row([practice, chords], spacing=20, expand=True,
                        vertical_alignment=ft.CrossAxisAlignment.STRETCH),
                 ft.Row([hint, start_button], alignment=ft.MainAxisAlignment.SPACE_BETWEEN)],
                spacing=24,
            ),
            padding=ft.Padding.symmetric(horizontal=40, vertical=32),
            expand=True,
            data="menu",
        )

    def midi_options(self):
        """The MIDI menu's choices: no input, the inputs there now, and the picked one if it isn't."""
        names = list(self.midi.ports)
        picked = self.settings.midi_device
        if picked is not None and picked not in names:
            names.append(picked)
        return [ft.DropdownOption(key=NO_MIDI, text="None"),
                *[ft.DropdownOption(key=name, text=name) for name in names]]

    def midi_fields(self):
        """The MIDI settings of the menu, for the piano."""
        s = self.settings
        status = ft.Text(self.midi_status(), size=13, color=ft.Colors.ON_SURFACE_VARIANT)
        device = ft.Dropdown(
            options=self.midi_options(),
            value=s.midi_device or NO_MIDI,
            width=320,
            menu_height=300,
            border_radius=14,
            disabled=not self.midi.available,
        )
        self.midi_menu = (device, status, list(self.midi.ports))

        def pick_device(e):
            s.midi_device = None if e.control.value == NO_MIDI else e.control.value
            s.save()
            # Connecting is up to the MIDI thread: it can hang, as with a Bluetooth piano that is off
            self.apply_midi()
            status.value = self.midi_status()
            self.page.update()

        def pick_advance(e):
            s.advance = e.control.selected[0]
            s.save()

        def set_strict(e):
            s.strict = e.control.value
            s.save()

        def set_sustain(e):
            s.sustain = e.control.value
            s.save()
            self.apply_midi()

        device.on_select = pick_device
        return [
            field("MIDI keyboard", ft.Column([device, status], spacing=6), top=30),
            field("Next chord, with a MIDI keyboard", ft.SegmentedButton(
                segments=segments(ADVANCE_MODES, ADVANCE_MODES.values()),
                selected=[s.advance],
                show_selected_icon=False,
                on_change=pick_advance,
            )),
            switch_row("Strict", "Each note once, in the inversion shown", s.strict, set_strict, top=22),
            switch_row("Sustain pedal counts", "Notes the pedal holds are part of the chord", s.sustain,
                       set_sustain, top=18),
        ]

    async def watch_midi(self, session):
        """Keep the menu's MIDI inputs and status up to date while it is open."""
        while session == self.session:
            await asyncio.sleep(MIDI_REFRESH)
            if session != self.session or self.root.content.data != "menu":
                return
            device, status, ports = self.midi_menu
            changed = False
            if self.midi.ports != ports:
                device.options = self.midi_options()
                self.midi_menu = (device, status, list(self.midi.ports))
                changed = True
            if status.value != self.midi_status():
                status.value = self.midi_status()
                changed = True
            if changed:
                self.page.update()

    # The practice view

    def practice_view(self):
        s = self.settings
        view = Practice()
        view.title = ft.AnimatedSwitcher(
            content=ft.Text(""),
            transition=ft.AnimatedSwitcherTransition.SCALE,
            duration=260,
            reverse_duration=100,
            switch_in_curve=ft.AnimationCurve.EASE_OUT_BACK,
        )
        view.subtitle = ft.Text("", size=24, weight=ft.FontWeight.W_600, color=ft.Colors.ON_SURFACE_VARIANT)
        view.chart = ft.Image(src=b"", fit=ft.BoxFit.CONTAIN, gapless_playback=True, visible=False)
        view.progress = ft.ProgressBar(value=0, bar_height=8, border_radius=8,
                                       bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST)
        view.title_size = 64 if s.show_help else 180
        # What the MIDI keyboard plays, and how the session goes
        view.feedback = ft.Text("", size=20, weight=ft.FontWeight.W_600, style=SYMBOLS,
                                color=ft.Colors.ON_SURFACE_VARIANT, visible=self.midi_on())
        view.score = ft.Text(self.short_midi_status(), size=14, weight=ft.FontWeight.W_600)

        def pill(text, visible=True):
            return ft.Container(
                content=text,
                padding=ft.Padding.symmetric(horizontal=16, vertical=8),
                border_radius=999,
                bgcolor=ft.Colors.SECONDARY_CONTAINER,
                visible=visible,
            )

        top_bar = ft.Row(
            [ft.IconButton(icon=ft.Icons.ARROW_BACK_ROUNDED, tooltip="Back (Esc)",
                           on_click=lambda _: self.open_menu()),
             ft.Row([pill(view.score, self.midi_on()),
                     pill(ft.Text(s.caption(), size=14, weight=ft.FontWeight.W_600))],
                    spacing=10)],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        )

        middle = [view.title, view.subtitle, view.feedback]
        if s.show_help:
            # The panel hugs the chart, which shrinks to fit the space it gets
            middle.append(ft.Container(
                content=ft.Container(
                    content=view.chart,
                    bgcolor=CHART_BG,
                    border_radius=24,
                    padding=CHART_PADDING,
                    clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
                    shadow=ft.BoxShadow(blur_radius=30, spread_radius=-6, offset=ft.Offset(0, 10),
                                        color=ft.Colors.with_opacity(0.18, ft.Colors.SHADOW)),
                ),
                alignment=ft.Alignment.CENTER,
                expand=True,
                margin=ft.Margin.only(top=12),
            ))

        return ft.Container(
            content=ft.Column(
                [top_bar,
                 ft.Column(middle, horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                           alignment=ft.MainAxisAlignment.CENTER, spacing=4, expand=True),
                 view.progress],
                spacing=20,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
            padding=ft.Padding.symmetric(horizontal=PRACTICE_PADDING, vertical=28),
            expand=True,
            data=view,
        )

    def pick_chord(self):
        """A random chord from the picked kinds, not the one shown last."""
        names = [name for name in self.settings.chords() if name != self.last_chord] or self.settings.chords()
        self.last_chord = random.choice(names)
        return self.last_chord

    def chart_space(self):
        """The width and height the chart has in the practice view, from the window's size."""
        width = self.page.width or WINDOW_SIZE[0]
        height = self.page.height or WINDOW_SIZE[1]
        chrome = PRACTICE_CHROME + (FEEDBACK_HEIGHT if self.midi_on() else 0)
        return (max(200, width - 2 * PRACTICE_PADDING - 2 * CHART_PADDING),
                max(150, height - chrome - 2 * CHART_PADDING))

    async def next_chord(self):
        """Pick and draw the next chord, off the main thread as drawing takes a moment."""
        return await asyncio.to_thread(Chord, self.pick_chord(), self.settings, self.chart_space())

    def on_resize(self, _):
        if isinstance(self.root.content.data, Practice) and self.shown and self.shown.columns:
            self.resizes += 1
            self.page.run_task(self.relayout, self.resizes, self.session)

    async def relayout(self, resize, session):
        """Draw the chart again in the columns that suit the resized window, once resizing stops."""
        await asyncio.sleep(RELAYOUT_DELAY)
        shown = self.shown
        if resize != self.resizes or session != self.session or not shown:
            return
        space = self.chart_space()
        if fretted_drawer.best_columns(self.settings.drawer.card_count(
                shown.name, **self.chart_options()), *space) == shown.columns:
            return
        chord = await asyncio.to_thread(Chord, shown.name, self.settings, space, shown.inversion)
        if session == self.session and self.shown is shown:
            self.shown = chord
            self.root.content.data.chart.src = chord.chart
            self.page.update()

    def chart_options(self):
        """The options a fretboard drawer takes for the current settings, without columns."""
        options = {"depth": self.settings.depth}
        if self.settings.drawer is fretted_drawer:
            options.update(instrument=self.settings.instrument, tuning=self.settings.tuning)
        return options

    def show_chord(self, view, chord):
        self.shown = chord
        view.title.content = ft.Text(chord.title, size=view.title_size, weight=ft.FontWeight.W_800, style=SYMBOLS,
                                     key=f"{chord.name}-{time.monotonic()}")
        # The chart names the inversion itself
        view.subtitle.value = "" if chord.chart else chord.inversion_name
        view.subtitle.visible = bool(view.subtitle.value)
        if chord.chart:
            view.chart.src = chord.chart
            view.chart.visible = True

    async def practice(self, session):
        """Show a new chord every interval, or once it is played on a MIDI keyboard, until the session ends."""
        view = self.root.content.data
        s = self.settings
        previous = None  # The chord before this one
        upcoming = asyncio.ensure_future(self.next_chord())
        while session == self.session:
            chord = await upcoming
            if session != self.session:
                return
            self.show_chord(view, chord)
            upcoming = asyncio.ensure_future(self.next_chord())
            started = time.monotonic()
            played = None  # Seconds after showing that the chord was played right
            while session == self.session:
                now = time.monotonic()
                elapsed = now - started
                listening = self.listening()
                if self.midi_on():
                    notes, match = self.midi.judge(chord.name, chord.inversion, s.strict)
                    if listening and played is None and match.status == chord_detect.CORRECT:
                        played = elapsed
                    self.show_feedback(view, chord, notes, match, played, listening)
                # Waiting for the chord needs a keyboard to play it on; without one the timer runs
                timed = s.advance != "played" or not listening
                view.progress.value = min(1, elapsed / s.interval) if timed else 0
                self.page.update()
                if played is not None and s.advance != "timer" and elapsed - played >= CORRECT_HOLD:
                    break
                if timed and elapsed >= s.interval:
                    break
                await asyncio.sleep(TICK)
            if session == self.session and (played is not None or self.listening()):
                self.switches.append(played)
                self.stats.add(stats.Result(datetime.now(), s.instrument, chord.name, previous, played and round(played, 2)))
            previous = chord.name
        upcoming.cancel()

    def show_feedback(self, view, chord, notes, match, played, listening):
        """Show the notes played and what is right or wrong about them, and the session's score."""
        names = "  ".join(chord_detect.note_name(note, chord.name) for note in notes)
        color = ft.Colors.ON_SURFACE_VARIANT
        if played is not None:
            text, color = f"✓  {chart_common.chord_title(chord.name)}  ·  {played:.1f} s", ft.Colors.GREEN
        elif not listening:
            text = ""
        elif match.status == chord_detect.SILENT:
            text = "Play the chord"
        elif match.status == chord_detect.INCOMPLETE:
            missing = ", ".join(chord_detect.note_name(pc, chord.name) for pc in match.missing)
            text = f"{names}   ·   missing {missing}"
        elif match.status == chord_detect.WRONG:
            text, color = f"{names}   ·   {self.mistake(chord, notes, match)}", ft.Colors.ERROR
        else:
            text = names
        view.feedback.value = text
        view.feedback.color = color
        view.score.value = self.short_midi_status()

    @staticmethod
    def mistake(chord, notes, match):
        """What is wrong about a chord played."""
        if match.extra:
            found = chord_detect.name_chord(notes)
            if found:
                return f"that's {chart_common.chord_title(found[0])}"
            return "not in the chord: " + ", ".join(chord_detect.note_name(pc) for pc in match.extra)
        if match.doubled:
            return "play each note once"
        return f"play the {piano_drawer.INVERSION_NAMES[chord.inversion].lower()}"

    def score(self):
        """How many chords of the session were played, and how fast on average."""
        times = [seconds for seconds in self.switches if seconds is not None]
        if not self.switches:
            return "Play each chord on your keyboard"
        text = f"{len(times)} of {len(self.switches)} played"
        if times:
            text += f"  ·  {sum(times) / len(times):.1f} s on average"
        return text


class Practice:
    """The controls of the practice view that change while practising."""
    title: ft.AnimatedSwitcher
    subtitle: ft.Text
    chart: ft.Image
    progress: ft.ProgressBar
    title_size: int
    feedback: ft.Text
    score: ft.Text


def main(page: ft.Page):
    App(page)


if __name__ == "__main__":
    ft.run(main, assets_dir=str(ASSETS))
