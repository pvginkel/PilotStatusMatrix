"""Builders for what the board reads of Pilot, with the defaults a test does not care about."""

from uuid import UUID

from pilot_status_matrix.project import Head, Item, Member, Progress, Project, Tab, Work

OPERATOR = "pvginkel"


def work_id(seq: int) -> UUID:
    return UUID(int=2000 + seq)


def run(seq: int, done: int = 0, total: int = 0) -> Work:
    return Work(id=work_id(seq), seq=seq, pilots_own=False, steps_done=done, steps_total=total)


def job(seq: int) -> Work:
    return Work(id=work_id(seq), seq=seq, pilots_own=True, steps_done=0, steps_total=0)


def member(handle: str, slot: int = 1) -> Member:
    return Member(handle=handle, avatar_slot=slot)


def head(
    running: tuple[Work, ...] = (),
    stopped: tuple[Work, ...] = (),
    progress: tuple[int, int] = (0, 0),
    members: tuple[Member, ...] = (),
) -> Head:
    """A head; with no members, a row's last pixel is dark."""
    return Head(members=members, progress=Progress(*progress), running_work=running, stopped_work=stopped)


def item(
    seq: int,
    kind: str = "question",
    *,
    urgent: bool = False,
    folded: bool = False,
    awaiting_read: bool = False,
    pilots_work: bool = False,
) -> Item:
    return Item(
        seq=seq,
        kind=kind,
        urgent=urgent,
        folded=folded,
        awaiting_read=awaiting_read,
        pilots_work=pilots_work,
    )


def project(the_head: Head | None = None, items: tuple[Item, ...] = ()) -> Project:
    return Project(head=the_head or head(), items=items)


def project_id(number: int) -> UUID:
    return UUID(int=number)


def tab(number: int, state: str = "open", status: str | None = "idle") -> Tab:
    return Tab(id=project_id(number), state=state, status=status)
