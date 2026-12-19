"""The bar's progress, which never goes down, and where a red bar stands.

The progress runs over a stretch: it starts when a work item that is not one of Pilot's own jobs
runs, starts or is held in a project where none did, and it ends when none does, save that a
stopped or failed one holds it until it is resumed or closed, so that a resume carries the bar on.
It counts the steps of its work items, each by its latest count, so that one that ends inside the
stretch keeps its steps.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from pilot_status_matrix.project import Head


@dataclass(frozen=True)
class Steps:
    done: int
    total: int


@dataclass(frozen=True)
class Anchor:
    """Taken whenever the stretch's total changes: the progress, the steps done and the total then."""

    p: float
    done: int
    total: int


@dataclass(frozen=True)
class Stretch:
    p: float
    anchor: Anchor
    steps: dict[int, Steps]  # by work item seq; what tells the stretch from one met anew

    @property
    def planned(self) -> bool:
        """Whether a work item of the stretch has published its steps: until one has, the bar shows the
        plan's progress, not the stretch's."""
        return any(steps.total for steps in self.steps.values())


@dataclass(frozen=True)
class Record:
    """What the glue keeps of an open project from one read to the next, and across a restart."""

    stretch: Stretch | None
    red: float | None  # where the red bar stands, while a work item of the project is stopped or failed


def follow(record: Record | None, head: Head, *, following: bool) -> Record:
    """The project's record after a read of its head.

    ``following`` is whether the glue followed Pilot's stream since it last read the project. A
    stretch the record does not hold is then one the glue sees begin, which starts at 0; otherwise,
    or where the glue keeps no record of the project, the glue meets it anew, and it starts at its
    work items' steps done out of their total.

    A red bar stands where the bar stood when the red began: the stretch's progress, or the plan's
    where no stretch holds or none of its work items has published its steps. It stays there while
    the red holds; the stretch counts on beneath it.
    """
    works = {
        work.seq: Steps(work.steps_done, work.steps_total)
        for work in (*head.running_work, *head.stopped_work)
        if not work.pilots_own
    }
    held = record.stretch if record is not None else None
    if not works:
        stretch = None
    elif held is not None and held.steps.keys() & works.keys():
        stretch = _advance(held, {**held.steps, **works})
    else:
        stretch = _begin(works, seen=record is not None and following)

    if not head.stopped_work:
        red = None
    elif record is not None and record.red is not None:
        red = record.red
    elif stretch is not None and stretch.planned:
        red = stretch.p
    else:
        red = head.progress.fraction
    return Record(stretch, red)


def _begin(steps: dict[int, Steps], *, seen: bool) -> Stretch:
    done, total = _count(steps)
    p = 0.0 if seen or not total else done / total
    return Stretch(p, Anchor(p, done, total), steps)


def _advance(stretch: Stretch, steps: dict[int, Steps]) -> Stretch:
    """The stretch's progress p only grows: whenever the total changes an anchor is taken, and the
    part of the bar still empty is shared out over the steps left at the anchor."""
    done, total = _count(steps)
    anchor = stretch.anchor if total == stretch.anchor.total else Anchor(stretch.p, done, total)
    left = anchor.total - anchor.done
    p = anchor.p + (1 - anchor.p) * (done - anchor.done) / left if left else anchor.p
    return Stretch(min(1.0, max(stretch.p, p)), anchor, steps)


def _count(steps: Mapping[int, Steps]) -> tuple[int, int]:
    return sum(s.done for s in steps.values()), sum(s.total for s in steps.values())
