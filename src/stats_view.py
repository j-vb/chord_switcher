"""The view with the results of practising on a MIDI keyboard: totals, a trend per day, and the chords and changes."""
import flet as ft

import chart_common
import stats

BAR_HEIGHT = 90  # Of the highest bar
NAMED_DAYS = 5  # Up to this many days, each has its date below it
MOST_ROWS = 15  # In each table, until you ask for all


def seconds(value):
    return "–" if value is None else f"{value:.1f} s"


def percent(value):
    return f"{value:.0%}"


def muted(text, size=13):
    return ft.Text(text, size=size, color=ft.Colors.ON_SURFACE_VARIANT)


def tile(label, value):
    """One number with what it is."""
    return ft.Column([ft.Text(value, size=32, weight=ft.FontWeight.W_800), muted(label)], spacing=0)


def day_name(day):
    return f"{day.day} {day:%b}"


def trend(title, days, value, write, most):
    """A bar per day of practice, with the last day's value above them. The others show theirs on hover."""
    top = most or max((value(s) or 0 for _, s in days), default=0) or 1
    bars = [ft.Container(
        content=ft.Container(width=14, height=max(2, BAR_HEIGHT * (value(s) or 0) / top), bgcolor=ft.Colors.PRIMARY,
                             border_radius=ft.BorderRadius.only(top_left=4, top_right=4)),
        alignment=ft.Alignment.BOTTOM_CENTER, height=BAR_HEIGHT, expand=1,
        tooltip=f"{day_name(day)}: {write(value(s))}, {s.count} chords",
    ) for day, s in days]
    if len(days) <= NAMED_DAYS:
        names = [ft.Container(muted(day_name(day), 11), alignment=ft.Alignment.CENTER, expand=1) for day, _ in days]
    else:  # Not enough room for all
        names = [muted(day_name(days[0][0]), 11), ft.Container(expand=1), muted(day_name(days[-1][0]), 11)]
    last_day, last = days[-1]
    return ft.Column(
        [ft.Row([ft.Text(title, size=15, weight=ft.FontWeight.W_600, expand=1),
                 muted(day_name(last_day)), ft.Text(write(value(last)), size=15, weight=ft.FontWeight.W_600)]),
         ft.Container(ft.Row(bars, spacing=0), border=ft.Border.only(bottom=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT)),
                      margin=ft.Margin.only(top=8)),
         ft.Row(names, spacing=0)],
        spacing=6, expand=True)


def table(heading, rows, symbols, show_all, on_show_all):
    """Rows of (name, Summary), with a button for the rest when there are many."""
    def line(cells, **style):
        return ft.Row([ft.Text(cells[0], expand=3, **(symbols | style)),
                       *[ft.Text(text, expand=2, text_align=ft.TextAlign.RIGHT, **style) for text in cells[1:]]])
    shown = rows if show_all else rows[:MOST_ROWS]
    lines = [line((heading, "Time", "Right", "Played"), size=12, weight=ft.FontWeight.W_600, color=ft.Colors.ON_SURFACE_VARIANT)]
    lines += [line((name, seconds(s.average), percent(s.accuracy), f"{s.played} of {s.count}"), size=14) for name, s in shown]
    if len(rows) > len(shown):
        lines.append(ft.TextButton(f"Show all {len(rows)}", on_click=on_show_all))
    return ft.Column(lines, spacing=8)


def view(results, card, symbols, on_back, redraw, show_all=False, asking=False, problem=""):
    """The whole view. redraw is called with the options to show it again with."""
    def again(**options):
        return lambda _: redraw(**({"show_all": show_all} | options))

    def delete(_):
        try:
            results.reset()
        except OSError as error:
            redraw(show_all=show_all, problem=f"The results couldn't be deleted: {error.strerror or error}")
        else:
            redraw()

    header = [ft.Row([ft.IconButton(icon=ft.Icons.ARROW_BACK_ROUNDED, tooltip="Back (Esc)", on_click=lambda _: on_back()),
                      ft.Text("Your progress", size=28, weight=ft.FontWeight.W_800)], spacing=10)]
    total = results.total()
    if not total.count:
        body = [card("No results yet", muted("Practise on the piano with a MIDI keyboard, and each chord you're asked for counts here: "
                                             "whether you played it right, and how fast.", 15))]
    else:
        if asking:
            header.append(ft.Row([ft.Text(f"Delete all {total.count} results? This can't be undone."),
                                  ft.TextButton("Keep", on_click=again()),
                                  ft.FilledButton("Delete", on_click=delete, bgcolor=ft.Colors.ERROR, color=ft.Colors.ON_ERROR)]))
        else:
            header.append(ft.TextButton("Reset", icon=ft.Icons.DELETE_OUTLINE_ROUNDED, on_click=again(asking=True)))
        days = results.days()
        title = chart_common.chord_title
        chords = [(title(name), s) for name, s in results.chords()]
        pairs = [(f"{title(a)} → {title(b)}", s) for (a, b), s in results.pairs()]
        text = {"style": symbols}
        body = [
            ft.Row([tile("chords", str(total.count)), tile("played right", percent(total.accuracy)),
                    tile("on average, from seeing a chord to playing it", seconds(total.average))], spacing=48, wrap=True),
            card("Per day", muted(f"The last {len(days)} days you practised" if len(days) > 1 else "The day you practised"),
                 ft.Row([trend("Played right", days, lambda s: s.accuracy, percent, 1),
                         trend("Average time", days, lambda s: s.average, seconds, None)],
                        spacing=28, margin=ft.Margin.only(top=18))),
            ft.Row([card("Changes", muted(f"The slowest first. Those with fewer than {stats.ENOUGH} results are at the end"),
                         ft.Container(table("From → to", pairs, text, show_all, again(show_all=True)), margin=ft.Margin.only(top=18))
                         if pairs else muted("None yet"), expand=1),
                    card("Chords", muted("The slowest first"),
                         ft.Container(table("Chord", chords, text, show_all, again(show_all=True)), margin=ft.Margin.only(top=18)), expand=1)],
                   spacing=20, vertical_alignment=ft.CrossAxisAlignment.START),
        ]
    if not results.saved:
        problem = problem or "The last results couldn't be saved, so they are gone when you close the app."
    if problem:
        body.insert(0, ft.Text(problem, color=ft.Colors.ERROR))
    return ft.Container(
        content=ft.Column([ft.Row(header, alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
                           ft.Column(body, spacing=20, expand=True, scroll=ft.ScrollMode.AUTO,
                                     horizontal_alignment=ft.CrossAxisAlignment.STRETCH)], spacing=20),
        padding=ft.Padding.symmetric(horizontal=36, vertical=28),
        expand=True,
        data="stats",
    )
