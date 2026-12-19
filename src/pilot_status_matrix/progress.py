"""The bar's progress, and where a red bar stands.

A bar's progress is the steps done out of the steps in all of the project's work items that have
published a plan, Pilot's own jobs left out: a plain ratio of what a head shows, which goes down
where a run adds steps or a run with a plan ends while another goes on. Where none has published a
plan, the bar shows the plan's progress.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from pilot_status_matrix.project import Head, Work


@dataclass(frozen=True)
class Record:
    """What the glue keeps of an open project from one read to the next, and across a restart."""

    red: float | None  # where the red bar stands, while a work item of the project is stopped or failed


def progress(works: Iterable[Work]) -> float | None:
    """The steps done out of the steps in all of ``works`` that have published a plan, Pilot's own
    jobs left out, at most the whole bar; none where none has published one."""
    planned = [work for work in works if not work.pilots_own and work.steps_total > 0]
    if not planned:
        return None
    return min(1.0, sum(work.steps_done for work in planned) / sum(work.steps_total for work in planned))


def follow(record: Record | None, head: Head) -> Record:
    """The project's record after a read of its head.

    A red bar stands where the bar stood when the red began: the progress of the work items that go
    or have stopped, or the plan's where none of them has published a plan. It stays there while any
    work item of the project is stopped or failed.
    """
    if not head.stopped_work:
        return Record(red=None)
    if record is not None and record.red is not None:
        return record
    begun = progress((*head.running_work, *head.stopped_work))
    return Record(red=head.progress.fraction if begun is None else begun)
