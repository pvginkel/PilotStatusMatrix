"""The board every display shows: a row to a project, its bar in the first five columns, its dots in
the next two and the colour of its first member in the last, rendered as the display's screen."""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import NamedTuple
from uuid import UUID

from pilot_status_matrix.progress import Record, follow, progress
from pilot_status_matrix.project import Item, Member, Project, Tab

WIDTH = 8
HEIGHT = 8
BAR = 5
DOTS = 2

PAUSED = frozenset({"paused", "pausing"})
ASKS = frozenset({"decision", "confirmation", "question", "action", "document", "review", "archive_question"})
WAITS = frozenset({"card_wait", "timed_wait"})


class Pixel(NamedTuple):
    red: int
    green: int
    blue: int
    brightness: int  # 0 to 255, scaling the three


DARK = Pixel(0, 0, 0, 0)


@dataclass(frozen=True)
class Colour:
    red: int
    green: int
    blue: int
    brightness: float = 1.0  # 0 to 1

    def at(self, level: float) -> Pixel:
        brightness = round(255 * self.brightness * level)
        return Pixel(self.red, self.green, self.blue, brightness) if brightness else DARK


@dataclass(frozen=True)
class Palette:
    running: Colour = Colour(0x2A, 0xFF, 0x78)
    paused: Colour = Colour(0xFF, 0xFF, 0xFF)  # also a project that waits
    stopped: Colour = Colour(0xFF, 0x47, 0x47)
    nothing_scheduled: Colour = Colour(0xFF, 0xFF, 0xFF, 0.4)
    urgent: Colour = Colour(0xFF, 0x73, 0x16)
    ask: Colour = Colour(0x68, 0xAC, 0xFF)
    first_pixel: float = 0.4  # the least a bar's first pixel shows, a share of its colour's brightness
    # The app's avatar colours by slot, from slot 1: its light theme's initials, each raised until its
    # strongest channel is full. A slot past the last takes the colours from the first again.
    avatars: tuple[Colour, ...] = (
        Colour(0x52, 0xA0, 0xFF),
        Colour(0xFF, 0x4A, 0xA4),
        Colour(0x7B, 0xFF, 0xAC),
        Colour(0xFF, 0xAF, 0x56),
        Colour(0x9A, 0x60, 0xFF),
        Colour(0x6E, 0xEB, 0xFF),
    )


@dataclass(frozen=True)
class Screen:
    pixels: tuple[Pixel, ...]  # row by row from the top left

    def payload(self) -> str:
        """The screen as the display's topic carries it, eight hex digits a pixel."""
        return json.dumps({"width": WIDTH, "height": HEIGHT, "pixels": "".join(self.rows())})

    def rows(self) -> list[str]:
        """The pixels as the payload carries them, a row to a string from the top."""
        pixels = [f"{p.red:02X}{p.green:02X}{p.blue:02X}{p.brightness:02X}" for p in self.pixels]
        return ["".join(pixels[row * WIDTH : (row + 1) * WIDTH]) for row in range(HEIGHT)]


def render(
    tabs: Sequence[Tab],
    projects: Mapping[UUID, Project],
    kept: Mapping[UUID, Record],
    *,
    handle: str,
    palette: Palette,
) -> tuple[Screen, dict[UUID, Record]]:
    """The screen and the records to keep next, from a read of Pilot and the records kept.

    ``tabs`` is the project list in its order, and ``projects`` holds the head and the open items of
    each open project. Every open project's record is followed, its row shown or not. The rows are
    the open projects that are neither paused nor pausing, those the operator ``handle`` is a member
    of first, then the rest, each in the list's order: the first eight of them, the rows below the
    last dark.
    """
    open_tabs = [tab for tab in tabs if tab.state == "open"]
    records = {tab.id: follow(kept.get(tab.id), projects[tab.id].head) for tab in open_tabs}
    shown = sorted(
        (tab for tab in open_tabs if tab.status not in PAUSED),
        key=lambda tab: all(member.handle != handle for member in projects[tab.id].head.members),
    )
    rows = [_row(projects[tab.id], records[tab.id], palette) for tab in shown[:HEIGHT]]
    rows += [(DARK,) * WIDTH] * (HEIGHT - len(rows))
    return Screen(tuple(pixel for row in rows for pixel in row)), records


def _row(project: Project, record: Record, palette: Palette) -> tuple[Pixel, ...]:
    colour, length = _bar(project, record, palette)
    bar = _bar_pixels(colour, length, palette.first_pixel)
    return (*bar, *_dots(project.items, palette), _first_member(project.head.members, palette))


def _bar(project: Project, record: Record, palette: Palette) -> tuple[Colour, float]:
    """The bar's colour and length: the first state that holds wins. A green bar is the progress of
    the work items that go, or the plan's where none of them has published a plan."""
    head = project.head
    if head.stopped_work:
        return palette.stopped, record.red
    if head.running_work:  # a run, with a plan or none, or a job of Pilot's
        going = progress(head.running_work)
        return palette.running, head.progress.fraction if going is None else going
    if _waiting(project):
        return palette.paused, head.progress.fraction
    return palette.nothing_scheduled, 1.0


def _waiting(project: Project) -> bool:
    """Whether the project waits, with nothing going: a wait is open, or a run halted at the usage
    limit waits for its nudge, an open work item in neither of the head's lists."""
    head = project.head
    listed = {work.seq for work in (*head.running_work, *head.stopped_work)}
    return any(item.kind in WAITS or (item.kind == "work" and item.seq not in listed) for item in project.items)


def _bar_pixels(colour: Colour, length: float, first_pixel: float) -> tuple[Pixel, ...]:
    """A pixel is a fifth of the bar, and the leading pixel's brightness carries the rest. The first
    pixel's runs from ``first_pixel`` up, so that a bar at nothing still shows it dim and no
    project's row is dark, while each step of a long run still moves it."""
    fifths = length * BAR
    levels = [min(1.0, max(0.0, fifths - column)) for column in range(BAR)]
    levels[0] = first_pixel + (1 - first_pixel) * levels[0]
    return tuple(colour.at(level) for level in levels)


def _dots(items: Sequence[Item], palette: Palette) -> tuple[Pixel, ...]:
    """The two most recent items that take a dot, the newest first."""
    colours = [colour for item in sorted(items, key=lambda item: -item.seq) if (colour := _dot(item, palette))]
    dots = tuple(colour.at(1.0) for colour in colours[:DOTS])
    return dots + (DARK,) * (DOTS - len(dots))


def _dot(item: Item, palette: Palette) -> Colour | None:
    """An item's dot, whoever it is for: every person's look alike."""
    if item.folded or item.pilots_work or item.awaiting_read:
        return None
    if item.urgent:
        return palette.urgent
    if item.kind in ASKS:
        return palette.ask
    return None


def _first_member(members: Sequence[Member], palette: Palette) -> Pixel:
    """The avatar colour of the member who joined first, by their slot as the app takes it; dark where the
    project has no member."""
    if not members:
        return DARK
    return palette.avatars[(members[0].avatar_slot - 1) % len(palette.avatars)].at(1.0)
