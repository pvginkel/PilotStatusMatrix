import asyncio
from contextlib import aclosing
from urllib.parse import parse_qs

import httpx
import pytest
from factories import OPERATOR, head, item, job, member, project, project_id, run, tab, work_id
from fake_pilot import (
    CLIENT_ID,
    HEARTBEAT,
    PILOT,
    SECRET,
    TOKEN_URL,
    FakePilot,
    Pauses,
    Stream,
    frame,
    message,
    project_changed,
    ready,
    wire_head,
    wire_item,
    wire_tab,
    wire_work,
    work_moved,
)
from pydantic import ValidationError

from pilot_status_matrix.pilot import Changed, Event, Moved, Opened, Pilot, Refused, ServiceClient, Unreachable

pytestmark = pytest.mark.anyio

TOKEN_PATH = "/realms/pilot/protocol/openid-connect/token"


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def pilot(fake: FakePilot, clock: Clock | None = None, pauses: Pauses | None = None) -> Pilot:
    return Pilot(
        PILOT,
        ServiceClient(TOKEN_URL, CLIENT_ID, SECRET),
        transport=fake.transport,
        clock=clock or Clock(),
        sleep=pauses or Pauses(),
    )


async def follow(read: Pilot, count: int) -> list[Event]:
    """The first ``count`` events the stream hands on; a stream that hangs fails the test."""
    events: list[Event] = []
    async with asyncio.timeout(5), aclosing(read.follow()) as stream:
        async for event in stream:
            events.append(event)
            if len(events) == count:
                break
    return events


def authorizations(fake: FakePilot) -> list[str]:
    return [request.headers["Authorization"] for request in fake.requests if request.url.host == "pilot.test"]


async def test_the_project_list_reads_as_the_boards_tabs_in_its_order() -> None:
    fake = FakePilot()
    fake.tabs = [wire_tab(3, "open", "running"), wire_tab(1, "draft", None), wire_tab(2, "finished", None)]
    async with pilot(fake) as read:
        assert await read.tabs() == (tab(3, status="running"), tab(1, "draft", None), tab(2, "finished", None))


async def test_a_projects_head_and_open_items_read_as_the_boards_project() -> None:
    fake = FakePilot()
    fake.heads[project_id(1)] = wire_head(
        1,
        members=("ada", OPERATOR),
        slots=(3, 1),
        progress=(3, 7),
        running=(wire_work(4, done=2, total=5), wire_work(6, state="held", pilots_own=True)),
        stopped=(wire_work(2, state="failed", done=1, total=3),),
    )
    fake.items[project_id(1)] = [
        wire_item(1, "opening"),
        wire_item(5, "question", for_handle=OPERATOR, urgent=True),
        wire_item(7, "document", folded=True, awaiting_read=True),
        wire_item(8, "decision", pilots_work={"kind": "answering", "since": "2026-12-18T10:00:00Z"}),
    ]
    async with pilot(fake) as read:
        assert await read.project(project_id(1)) == project(
            head(
                running=(run(4, 2, 5), job(6)),
                stopped=(run(2, 1, 3),),
                progress=(3, 7),
                members=(member("ada", 3), member(OPERATOR, 1)),
            ),
            (
                item(1, "opening"),
                item(5, "question", urgent=True),
                item(7, "document", folded=True, awaiting_read=True),
                item(8, "decision", pilots_work=True),
            ),
        )
    items = next(request for request in fake.requests if request.url.path == "/api/projects/projects/items")
    assert parse_qs(items.url.query.decode()) == {"address": [str(project_id(1))], "open": ["true"]}


@pytest.mark.parametrize(
    "broken",
    [
        {"id": "not-an-id", "state": "open", "status": "idle"},
        {"id": str(project_id(1)), "status": "idle"},
        {**wire_tab(1), "status": 7},
    ],
)
async def test_a_list_that_breaks_the_contract_fails_its_read(broken: dict) -> None:
    fake = FakePilot()
    fake.tabs = [broken]
    async with pilot(fake) as read:
        with pytest.raises(ValidationError):
            await read.tabs()


@pytest.mark.parametrize(
    ("broken", "items"),
    [
        ({"running_work": [{"seq": 4, "steps_done": 0, "steps_total": 0}]}, []),
        ({"members": [{"name": "Ada"}]}, []),
        ({"progress": {"done": 1}}, []),
        ({"members": [{"handle": "ada", "name": "Ada", "initials": "AD"}]}, []),
        ({"members": [{"handle": "ada", "name": "Ada", "initials": "AD", "avatar_slot": 0}]}, []),
        ({}, [{**wire_item(1), "urgent": "very"}]),
        ({}, [{**wire_item(1), "pilots_work": "answering"}]),
        ({}, [{**wire_item(1), "seq": None}]),
    ],
)
async def test_a_head_or_items_that_break_the_contract_fail_the_projects_read(broken: dict, items: list) -> None:
    fake = FakePilot()
    fake.heads[project_id(1)] = {**wire_head(1), **broken}
    fake.items[project_id(1)] = items
    async with pilot(fake) as read:
        with pytest.raises(ValidationError):
            await read.project(project_id(1))


async def test_every_read_goes_under_the_service_users_token_minted_once_while_it_holds() -> None:
    fake = FakePilot()
    fake.heads[project_id(1)] = wire_head(1)
    fake.items[project_id(1)] = []
    async with pilot(fake) as read:
        await read.tabs()
        await read.project(project_id(1))
    assert fake.asked("sign-in.test") == [f"POST {TOKEN_PATH}"]
    assert parse_qs(fake.requests[0].content.decode()) == {
        "grant_type": ["client_credentials"],
        "client_id": [CLIENT_ID],
        "client_secret": [SECRET],
    }
    assert authorizations(fake) == ["Bearer token-1"] * 3


async def test_a_token_within_its_margin_of_expiry_is_minted_again_before_a_read() -> None:
    fake = FakePilot()
    clock = Clock()
    async with pilot(fake, clock) as read:
        await read.tabs()
        clock.now = 269.0
        await read.tabs()
        clock.now = 270.0
        await read.tabs()
    assert authorizations(fake) == ["Bearer token-1", "Bearer token-1", "Bearer token-2"]


@pytest.mark.parametrize("failure", [503, 502, httpx.ConnectError("refused"), httpx.ReadTimeout("slow")])
@pytest.mark.parametrize("path", ["/api/projects/projects", TOKEN_PATH])
async def test_pilot_or_its_sign_in_that_fails_to_answer_is_unreachable(path: str, failure: int | Exception) -> None:
    fake = FakePilot()
    fake.failures[path] = [failure]
    async with pilot(fake) as read:
        with pytest.raises(Unreachable):
            await read.tabs()


@pytest.mark.parametrize(
    ("path", "status"),
    [("/api/projects/projects", 401), ("/api/projects/projects", 403), (TOKEN_PATH, 400), (TOKEN_PATH, 401)],
)
async def test_a_refusal_of_the_glues_client_is_refused(path: str, status: int) -> None:
    fake = FakePilot()
    fake.failures[path] = [status]
    async with pilot(fake) as read:
        with pytest.raises(Refused):
            await read.tabs()


async def test_another_error_of_pilots_fails_its_read() -> None:
    fake = FakePilot()
    fake.failures["/api/projects/projects"] = [404]
    async with pilot(fake) as read:
        with pytest.raises(httpx.HTTPStatusError):
            await read.tabs()


async def test_the_stream_hands_on_its_opening_and_each_projects_event() -> None:
    fake = FakePilot()
    fake.streams = [
        Stream(
            ready(5),
            message("collection_changed", {"collection": "x"}),
            project_changed(1),
            HEARTBEAT,
            frame("version", {"version": "1.2"}),
            work_moved(2, wire_work(7, done=2, total=5)),
            work_moved(2, wire_work(8, state="starting")),
            work_moved(2, wire_work(7, state="failed", done=2, total=5)),
            stays_open=True,
        )
    ]
    async with pilot(fake) as read:
        assert await follow(read, 5) == [
            Opened(),
            Changed(project_id(1)),
            Moved(project_id(2), work_id(7), going=True, steps_done=2, steps_total=5),
            Moved(project_id(2), work_id(8), going=True, steps_done=0, steps_total=0),
            Moved(project_id(2), work_id(7), going=False, steps_done=2, steps_total=5),
        ]


async def test_the_stream_opens_under_a_token_minted_for_it_with_its_request_id() -> None:
    fake = FakePilot()
    fake.streams = [Stream(ready(5), stays_open=True)]
    async with pilot(fake) as read:
        await read.tabs()
        await follow(read, 1)
    stream = fake.requests[-1]
    assert stream.url.path == "/api/projects/sse/stream"
    assert stream.headers["Authorization"] == "Bearer token-2"
    assert stream.headers["Accept"] == "text/event-stream"
    assert ":" not in stream.url.params["request_id"]


async def test_a_stream_silent_past_its_heartbeat_has_dropped_and_opens_again_at_once() -> None:
    fake = FakePilot()
    silent = Stream(ready(0.05), stays_open=True)
    fake.streams = [silent, Stream(ready(5), stays_open=True)]
    pauses = Pauses()
    async with pilot(fake, pauses=pauses) as read:
        assert await follow(read, 2) == [Opened(), Opened()]
    assert silent.closed
    assert pauses.taken == []
    opened = [request for request in fake.requests if request.url.path == "/api/projects/sse/stream"]
    assert [request.headers["Authorization"] for request in opened] == ["Bearer token-1", "Bearer token-2"]
    assert opened[0].url.params["request_id"] == opened[1].url.params["request_id"]


async def test_heartbeats_keep_a_stream_open() -> None:
    fake = FakePilot()
    beats = (0.1, HEARTBEAT) * 5
    fake.streams = [Stream(ready(0.2), *beats, 0.1, project_changed(1), stays_open=True)]
    async with pilot(fake) as read:
        assert await follow(read, 2) == [Opened(), Changed(project_id(1))]
    assert fake.asked().count("GET /api/projects/sse/stream") == 1


async def test_a_stream_that_ends_or_fails_opens_again_after_a_pause_that_grows_until_it_opens() -> None:
    fake = FakePilot()
    fake.streams = [
        Stream(ready(5)),
        503,
        httpx.ConnectError("refused"),
        502,
        Stream(),
        Stream(ready(5), project_changed(1)),
        Stream(ready(5), stays_open=True),
    ]
    pauses = Pauses()
    async with pilot(fake, pauses=pauses) as read:
        assert await follow(read, 4) == [Opened(), Opened(), Changed(project_id(1)), Opened()]
    assert pauses.taken == [1, 2, 4, 5, 5, 1]


async def test_a_sign_in_that_fails_as_the_stream_opens_pauses_it_as_a_failed_opening() -> None:
    fake = FakePilot()
    fake.failures[TOKEN_PATH] = [httpx.ConnectError("refused")]
    fake.streams = [Stream(ready(5), stays_open=True)]
    pauses = Pauses()
    async with pilot(fake, pauses=pauses) as read:
        assert await follow(read, 1) == [Opened()]
    assert pauses.taken == [1]


@pytest.mark.parametrize("refusal", [Stream(frame("rejected", {"status": 401, "message": "UNAUTHORIZED"})), 403])
async def test_a_refused_stream_is_refused(refusal: Stream | int) -> None:
    fake = FakePilot()
    fake.streams = [refusal]
    async with pilot(fake) as read:
        with pytest.raises(Refused):
            await follow(read, 1)


@pytest.mark.parametrize(
    ("stream", "error"),
    [
        (Stream(frame("ready", {"cadence": 5})), ValidationError),
        (Stream(project_changed(1)), ValueError),
        (Stream(ready(5), b"data: not json\n\n"), ValidationError),
        (Stream(ready(5), message("project_changed", {"project_id": "seven"})), ValidationError),
        (Stream(ready(5), message("work_moved", {"item_id": str(work_id(9))})), ValidationError),
        (
            Stream(
                ready(5),
                message(
                    "work_moved",
                    {"project_id": str(project_id(1)), "item_id": str(work_id(9)), "work": {"state": "running"}},
                ),
            ),
            ValidationError,
        ),
    ],
)
async def test_a_stream_that_breaks_the_contract_fails(stream: Stream, error: type[Exception]) -> None:
    fake = FakePilot()
    fake.streams = [stream]
    async with pilot(fake) as read:
        with pytest.raises(error):
            await follow(read, 2)


async def test_following_the_stream_reads_nothing_else_of_pilot() -> None:
    fake = FakePilot()
    fake.streams = [Stream(ready(0.05), project_changed(1), project_changed(2)), Stream(ready(5), stays_open=True)]
    async with pilot(fake) as read:
        assert len(await follow(read, 4)) == 4
    assert fake.asked() == ["GET /api/projects/sse/stream"] * 2


async def test_the_glue_only_reads_pilot_and_never_a_timeline() -> None:
    fake = FakePilot()
    fake.tabs = [wire_tab(1)]
    fake.heads[project_id(1)] = wire_head(1)
    fake.items[project_id(1)] = [wire_item(1)]
    fake.streams = [Stream(ready(5), project_changed(1), stays_open=True)]
    async with pilot(fake) as read:
        await read.tabs()
        await read.project(project_id(1))
        await follow(read, 2)
    assert fake.asked() == [
        "GET /api/projects/projects",
        f"GET /api/projects/projects/{project_id(1)}",
        "GET /api/projects/projects/items",
        "GET /api/projects/sse/stream",
    ]
    assert not [request for request in fake.requests if "timeline" in str(request.url)]
