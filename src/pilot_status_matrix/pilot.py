"""The glue's side of Pilot, read as its service user: the project list, a project's head and its open
items, and Pilot's stream of events.

Every answer is checked as it arrives, into what the board reads. The glue reads no timeline and
reads nothing unasked: the stream is what tells it to read again.
"""

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Container
from contextlib import aclosing
from dataclasses import dataclass, field
from typing import Any, Self
from uuid import UUID, uuid4

import httpx
from pydantic import BaseModel, PositiveFloat, PositiveInt

from pilot_status_matrix.project import Head, Item, Member, Progress, Project, Tab, Work
from pilot_status_matrix.sse import Frame, frames

logger = logging.getLogger(__name__)

CALL_SECONDS = 10.0
"""How long a call may take, and the stream's opening up to its ``ready``."""

MARGIN_SECONDS = 30.0
"""How long before a token expires its successor is minted: a read never carries one with less left."""

SILENT_BEATS = 2
"""How many of its heartbeat's cadences the stream may pass with no frame before it counts as dropped,
as a browser counts it."""

MAX_PAUSE_SECONDS = 5.0
"""The longest pause before a stream that failed opens again: the pause doubles from a second with each
failure in a row, as a browser's does."""

GOING = frozenset({"held", "starting", "running"})
"""The states of the work items in a head's running work."""


class Unreachable(Exception):
    """Pilot or its sign-in service did not answer, or failed: a later call may be answered."""


class Refused(Exception):
    """Pilot or its sign-in service refused the glue's client: no call is answered until the client's
    configuration changes."""


@dataclass(frozen=True)
class ServiceClient:
    """The service user's client of Pilot's sign-in service."""

    token_url: str
    client_id: str
    secret: str = field(repr=False)


@dataclass(frozen=True)
class Opened:
    """The stream opened, at the start or again after it dropped: what changed while it was not open is
    unknown."""


@dataclass(frozen=True)
class Changed:
    """A project's ``project_changed``: its tab, its head or its open items may read otherwise now."""

    project_id: UUID


@dataclass(frozen=True)
class Moved:
    """A work item's ``work_moved``, with what its project's head shows of it from then on. Pilot sends
    one each time the current line of its run moves too, which the head does not show."""

    project_id: UUID
    work_id: UUID
    going: bool  # among the head's running work
    steps_done: int
    steps_total: int


type Event = Opened | Changed | Moved


class Pilot:
    """Pilot's API as the glue's service user reads it."""

    def __init__(
        self,
        url: str,
        client: ServiceClient,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        """``transport`` answers in place of the network, and ``clock`` and ``sleep`` stand in for the
        process's, in the suite."""
        self._http = httpx.AsyncClient(base_url=url, timeout=CALL_SECONDS, transport=transport)
        self._credential = _Credential(self._http, client, clock)
        self._sleep = sleep
        # A stream opened with the id of one Pilot still holds replaces it.
        self._request_id = f"pilot-status-matrix-{uuid4().hex}"

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self._http.aclose()

    async def tabs(self) -> tuple[Tab, ...]:
        """The project list: the unarchived projects, in the order they were created.

        Raises:
            Unreachable, Refused: as ``_checked``.
        """
        return _List.model_validate_json(await self._get("/api/projects/projects")).projects

    async def project(self, project_id: UUID) -> Project:
        """A project's head and its open items.

        Raises:
            Unreachable, Refused: as ``_checked``.
        """
        head = _Head.model_validate_json(await self._get(f"/api/projects/projects/{project_id}"))
        items = _Items.model_validate_json(
            await self._get("/api/projects/projects/items", address=str(project_id), open="true")
        )
        return Project(head=head.read(), items=tuple(item.read() for item in items.items))

    async def follow(self) -> AsyncIterator[Event]:
        """Pilot's stream, followed for as long as it is iterated: ``Opened`` each time it opens, then a
        ``Changed`` for each ``project_changed`` and a ``Moved`` for each ``work_moved``.

        The stream checks its token only when it opens, so it opens under a token minted for it. One
        silent past its heartbeat has dropped and opens again at once; one that ends, fails or does not
        open opens again after a pause. Iterate it under ``contextlib.aclosing`` to close the stream
        with it.

        Raises:
            Refused: Pilot or its sign-in service refused the glue's client.
        """
        failures = 0
        while True:
            try:
                async with aclosing(self._stream()) as events:
                    async for event in events:
                        if isinstance(event, Opened):
                            failures = 0
                        yield event
            except _Silent:
                logger.warning("Pilot's stream was silent past its heartbeat; opening it again")
                continue
            except (Unreachable, httpx.TransportError) as error:
                logger.warning("Pilot's stream dropped: %r", error)
            else:
                logger.warning("Pilot's stream ended")
            failures += 1
            await self._sleep(pause(failures))

    async def _stream(self) -> AsyncIterator[Event]:
        """One opening of the stream, until it ends."""
        authorization = await self._credential.authorization(fresh=True)
        async with self._http.stream(
            "GET",
            "/api/projects/sse/stream",
            params={"request_id": self._request_id},
            headers={"Authorization": authorization, "Accept": "text/event-stream"},
            timeout=httpx.Timeout(CALL_SECONDS, read=None),
        ) as response:
            _checked(response, "Pilot's stream", refused={401, 403})
            async with aclosing(frames(response.aiter_lines())) as stream:
                if (first := await _next(stream, CALL_SECONDS)) is None:
                    return
                heartbeat = _heartbeat(first)
                logger.info("Pilot's stream opened, its heartbeat every %s s", heartbeat)
                yield Opened()
                while (frame := await _next(stream, heartbeat * SILENT_BEATS)) is not None:
                    if frame.event is None and (event := _event(frame.data)) is not None:
                        yield event

    async def _get(self, path: str, **params: str) -> bytes:
        authorization = await self._credential.authorization()
        try:
            response = await self._http.get(path, params=params, headers={"Authorization": authorization})
        except httpx.TransportError as error:
            raise Unreachable(f"Pilot did not answer {path} ({error!r})") from error
        return _checked(response, "Pilot", refused={401, 403}).content


class _Credential:
    """The service user's client-credentials token, minted at its client's token endpoint and minted
    again before it expires."""

    def __init__(self, http: httpx.AsyncClient, client: ServiceClient, clock: Callable[[], float]) -> None:
        self._http = http
        self._url = client.token_url
        self._form = {"grant_type": "client_credentials", "client_id": client.client_id, "client_secret": client.secret}
        self._clock = clock
        self._token: str | None = None
        self._mint_again_at = 0.0

    async def authorization(self, *, fresh: bool = False) -> str:
        """``Bearer <token>``: the token held, or one minted now where ``fresh`` asks for one, none is
        held or the one held is within ``MARGIN_SECONDS`` of its expiry.

        Raises:
            Unreachable, Refused: as ``_checked``, the sign-in service refusing with any 4xx.
        """
        if fresh or self._token is None or self._clock() >= self._mint_again_at:
            asked_at = self._clock()
            try:
                response = await self._http.post(self._url, data=self._form)
            except httpx.TransportError as error:
                raise Unreachable(f"Pilot's sign-in service did not answer ({error!r})") from error
            minted = _Minted.model_validate_json(
                _checked(response, "Pilot's sign-in service", refused=range(400, 500)).content
            )
            self._token = minted.access_token
            self._mint_again_at = asked_at + minted.expires_in - MARGIN_SECONDS
        return f"Bearer {self._token}"


def pause(failures: int) -> float:
    """The pause before Pilot is asked again after ``failures`` failures in a row."""
    return min(2.0 ** (failures - 1), MAX_PAUSE_SECONDS)


class _Silent(Exception):
    """The stream passed the time it had for its next frame with none."""


def _checked(response: httpx.Response, who: str, *, refused: Container[int]) -> httpx.Response:
    """The response, once it is a success.

    Raises:
        Unreachable: it is a server error.
        Refused: its status is one of ``refused``.
        httpx.HTTPStatusError: it is another error, which no call of the glue's is answered.
    """
    if response.is_server_error:
        raise Unreachable(f"{who} failed ({response.status_code} {response.reason_phrase})")
    if response.status_code in refused:
        raise Refused(f"{who} refused the glue's client ({response.status_code} {response.reason_phrase})")
    return response.raise_for_status()


async def _next(stream: AsyncIterator[Frame], seconds: float) -> Frame | None:
    """The stream's next frame, or none once it has ended.

    Raises:
        _Silent: no frame came within ``seconds``.
    """
    try:
        async with asyncio.timeout(seconds):
            return await anext(stream, None)
    except TimeoutError as error:
        raise _Silent from error


def _heartbeat(frame: Frame) -> float:
    """The heartbeat's cadence the stream's ``ready`` names, in seconds.

    Raises:
        Refused: the stream opened with ``rejected``.
    """
    if frame.event == "rejected":
        rejected = _Rejected.model_validate_json(frame.data)
        raise Refused(f"Pilot's stream refused the glue's client ({rejected.status} {rejected.message})")
    if frame.event != "ready":
        raise ValueError(f"Pilot's stream opened with {frame!r} where its ready belongs")
    return _Ready.model_validate_json(frame.data).heartbeat


def _event(data: str) -> Changed | Moved | None:
    """The project event an unnamed message carries; none for an event of another type."""
    envelope = _Envelope.model_validate_json(data)
    match envelope.type:
        case "project_changed":
            return Changed(_ProjectChanged.model_validate(envelope.payload).project_id)
        case "work_moved":
            return _WorkMoved.model_validate(envelope.payload).read()
        case _:
            return None


class _List(BaseModel):
    projects: tuple[Tab, ...]


class _Member(BaseModel):
    handle: str
    avatar_slot: PositiveInt  # from 1


class _Head(BaseModel):
    members: list[_Member]  # the first to join first
    progress: Progress
    running_work: tuple[Work, ...]
    stopped_work: tuple[Work, ...]

    def read(self) -> Head:
        return Head(
            members=tuple(Member(member.handle, member.avatar_slot) for member in self.members),
            progress=self.progress,
            running_work=self.running_work,
            stopped_work=self.stopped_work,
        )


class _Item(BaseModel):
    seq: int
    kind: str
    urgent: bool
    folded: bool
    awaiting_read: bool
    pilots_work: dict[str, Any] | None  # what Pilot does on it, while it is Pilot's

    def read(self) -> Item:
        return Item(
            seq=self.seq,
            kind=self.kind,
            urgent=self.urgent,
            folded=self.folded,
            awaiting_read=self.awaiting_read,
            pilots_work=self.pilots_work is not None,
        )


class _Items(BaseModel):
    items: list[_Item]


class _Minted(BaseModel):
    access_token: str
    expires_in: float


class _Ready(BaseModel):
    heartbeat: PositiveFloat


class _Rejected(BaseModel):
    status: int
    message: str


class _Envelope(BaseModel):
    type: str
    payload: dict[str, Any]


class _ProjectChanged(BaseModel):
    project_id: UUID


class _Step(BaseModel):
    state: str  # pending, active or done


class _MovedWork(BaseModel):
    state: str
    progress: list[_Step]


class _WorkMoved(BaseModel):
    project_id: UUID
    item_id: UUID
    work: _MovedWork

    def read(self) -> Moved:
        return Moved(
            project_id=self.project_id,
            work_id=self.item_id,
            going=self.work.state in GOING,
            steps_done=sum(step.state == "done" for step in self.work.progress),
            steps_total=len(self.work.progress),
        )
