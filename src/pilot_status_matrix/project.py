"""What the board reads of Pilot: the project list's tabs, a project's head and its open items."""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class Tab:
    """A row of the project list."""

    id: UUID
    state: str  # draft, open or finished
    status: str | None  # none for a draft and a finished project


@dataclass(frozen=True)
class Progress:
    """The plan's steps, done and in all."""

    done: int
    total: int

    @property
    def fraction(self) -> float:
        return self.done / self.total if self.total else 0.0


@dataclass(frozen=True)
class Work:
    """A work item on a project's head, with the steps of its run, 0 of 0 for a job of Pilot's."""

    seq: int
    pilots_own: bool
    steps_done: int
    steps_total: int


@dataclass(frozen=True)
class Head:
    members: tuple[str, ...]  # the members' handles
    creator: int | None  # the avatar slot of the person who created the project, none for a service user
    progress: Progress
    running_work: tuple[Work, ...]  # whose session runs, starts or is held
    stopped_work: tuple[Work, ...]  # stopped or failed, waiting on a person


@dataclass(frozen=True)
class Item:
    """A row of a project's open items index."""

    seq: int
    kind: str
    urgent: bool
    folded: bool
    awaiting_read: bool
    pilots_work: bool  # whether Pilot's own work is busy with it


@dataclass(frozen=True)
class Project:
    """An open project's head and its open items, read together."""

    head: Head
    items: tuple[Item, ...]
