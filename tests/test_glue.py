import asyncio
import dataclasses
import json
import logging
from typing import Any

import pytest
from factories import OPERATOR, project_id
from fake_broker import CONNECTION, FakeMqtt
from fake_pilot import (
    CLIENT_ID,
    HEARTBEAT,
    PILOT,
    SECRET,
    TOKEN_URL,
    FakePilot,
    Pauses,
    Stream,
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

from pilot_status_matrix.board import Palette
from pilot_status_matrix.broker import Broker, SubscriptionRefused
from pilot_status_matrix.config import Settings
from pilot_status_matrix.glue import KEPT_TOPIC, Glue, run, screen_topic
from pilot_status_matrix.pilot import Pilot, Refused, ServiceClient

pytestmark = pytest.mark.anyio

DEVICES = ("0xa4cf12aa0001", "0xa4cf12aa0002")
SCREENS = [screen_topic(device_id) for device_id in DEVICES]
SETTINGS = Settings(
    pilot_url=PILOT,
    client=ServiceClient(TOKEN_URL, CLIENT_ID, SECRET),
    broker=CONNECTION,
    handle=OPERATOR,
    devices=DEVICES,
    palette=Palette(),
)

DARK = "00000000"
GREEN = "2AFF78FF"
RED = "FF4747FF"
NOTHING_SCHEDULED = "FFFFFF66"
ASK = "68ACFFFF"
URGENT = "FF7316FF"
SLOT_1 = "52A0FFFF"
SLOT_2 = "FF4AA4FF"
DARK_ROW = [DARK] * 8

REFUSED = 401
"""Pilot's last answer to the stream, which ends the glue's run so that a test can read what it did."""


def pilot(fake: FakePilot) -> Pilot:
    return Pilot(PILOT, SETTINGS.client, transport=fake.transport, sleep=Pauses())


def broker(mqtt: FakeMqtt) -> Broker:
    return Broker(CONNECTION, client=mqtt, retained_seconds=0.01)


async def run_glue(fake: FakePilot, mqtt: FakeMqtt, settings: Settings = SETTINGS) -> None:
    """The glue from its start until Pilot refuses its client."""
    fake.streams.append(REFUSED)
    with pytest.raises(Refused):
        async with asyncio.timeout(5):
            await run(settings, pilot(fake), broker(mqtt))


def open_project(
    fake: FakePilot,
    number: int,
    *,
    status: str = "idle",
    members: tuple[str, ...] = (OPERATOR,),
    slots: tuple[int, ...] | None = None,
    running: tuple[dict, ...] = (),
    stopped: tuple[dict, ...] = (),
    items: tuple[dict, ...] = (),
) -> None:
    fake.tabs.append(wire_tab(number, "open", status))
    fake.heads[project_id(number)] = wire_head(number, members=members, slots=slots, running=running, stopped=stopped)
    fake.items[project_id(number)] = list(items)


def running(fake: FakePilot, number: int, *works: dict, stopped: tuple[dict, ...] = ()) -> None:
    fake.heads[project_id(number)] = wire_head(number, running=works, stopped=stopped)


def rows(payload: bytes) -> list[list[str]]:
    pixels = json.loads(payload)["pixels"]
    cells = [pixels[at : at + 8] for at in range(0, len(pixels), 8)]
    return [cells[row * 8 : row * 8 + 8] for row in range(8)]


def boards(mqtt: FakeMqtt) -> list[list[list[str]]]:
    """The boards the displays were sent in turn, each the same to every display."""
    sent = mqtt.screens()
    assert list(sent) == SCREENS
    assert sent[SCREENS[0]] == sent[SCREENS[1]]
    return [rows(payload) for payload in sent[SCREENS[0]]]


def kept(mqtt: FakeMqtt) -> dict[str, Any]:
    return json.loads(mqtt.retained[KEPT_TOPIC])


def reads(*numbers: int) -> list[str]:
    """What reading the list and then these projects asks of Pilot."""
    asked = ["GET /api/projects/projects"]
    for number in numbers:
        asked += [f"GET /api/projects/projects/{project_id(number)}", "GET /api/projects/projects/items"]
    return asked


OPENS = ["GET /api/projects/sse/stream"]


async def test_the_start_reads_everything_and_publishes_the_board_to_every_display(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="pilot_status_matrix.glue")
    fake, mqtt = FakePilot(), FakeMqtt()
    open_project(
        fake,
        1,
        members=("mvdbovenkamp", OPERATOR),
        slots=(2, 1),
        items=(wire_item(5, "decision", for_handle=OPERATOR), wire_item(6, for_handle="mvdbovenkamp")),
    )
    fake.tabs.append(wire_tab(2, "draft", None))
    fake.tabs.append(wire_tab(3, "finished", None))
    open_project(fake, 4, status="paused")
    fake.streams = [Stream(ready(15))]

    await run_glue(fake, mqtt)

    assert fake.asked() == OPENS + reads(1, 4) + OPENS
    # Every person's asks take a dot, one for another as one for the operator; the last pixel is the
    # avatar colour of the member who joined first.
    assert boards(mqtt) == [[[NOTHING_SCHEDULED] * 5 + [ASK, ASK, SLOT_2]] + [DARK_ROW] * 7]
    published = [record.getMessage() for record in caplog.records if record.name == "pilot_status_matrix.glue"]
    first = NOTHING_SCHEDULED * 5 + ASK * 2 + SLOT_2
    assert f"Published the board to 2 displays: {first} {' '.join([DARK * 8] * 7)}" in published


async def test_an_event_reads_its_project_again_and_publishes_the_changed_board_to_every_display() -> None:
    fake, mqtt = FakePilot(), FakeMqtt()
    open_project(fake, 1)
    open_project(fake, 2)
    fake.streams = [
        Stream(
            ready(15),
            lambda: fake.items[project_id(2)].append(wire_item(9, "question", urgent=True)),
            project_changed(2),
        )
    ]

    await run_glue(fake, mqtt)

    assert fake.asked() == OPENS + reads(1, 2) + reads(2) + OPENS
    first, second = boards(mqtt)
    assert first[1] == [NOTHING_SCHEDULED] * 5 + [DARK, DARK, SLOT_1]
    assert second[1] == [NOTHING_SCHEDULED] * 5 + [URGENT, DARK, SLOT_1]
    assert second[0] == first[0]


async def test_an_unchanged_board_is_published_no_more() -> None:
    fake, mqtt = FakePilot(), FakeMqtt()
    open_project(fake, 1, running=(wire_work(7, done=2, total=10),))
    fake.streams = [Stream(ready(15), project_changed(1), project_changed(1)), Stream(ready(15))]

    await run_glue(fake, mqtt)

    assert fake.asked() == OPENS + reads(1) + reads(1) + reads(1) + OPENS + reads(1) + OPENS
    assert len(boards(mqtt)) == 1
    assert [topic for topic, *_ in mqtt.published].count(KEPT_TOPIC) == 1


async def test_a_restart_keeps_a_red_bar_where_it_stood() -> None:
    fake, mqtt = FakePilot(), FakeMqtt()
    stopped = wire_work(7, state="stopped", done=4, total=10)
    open_project(fake, 1, running=(wire_work(7, done=4, total=10), wire_work(8, done=0, total=10)))
    fake.streams = [
        Stream(
            ready(15),
            lambda: running(fake, 1, wire_work(8, done=1, total=10), stopped=(stopped,)),
            work_moved(1, stopped),
        )
    ]
    await run_glue(fake, mqtt)
    assert kept(mqtt)[str(project_id(1))]["red"] == pytest.approx(0.25)

    # The other run goes on while the glue is down: the red bar holds where it stood.
    running(fake, 1, wire_work(8, done=9, total=10), stopped=(stopped,))
    fake.streams = [Stream(ready(15))]
    await run_glue(fake, mqtt)

    assert kept(mqtt)[str(project_id(1))]["red"] == pytest.approx(0.25)
    assert boards(mqtt)[-1][0][:5] == [RED, "FF474740", DARK, DARK, DARK]

    # With nothing kept, the red would begin where the bar stands now.
    fresh = FakeMqtt()
    fake.streams = [Stream(ready(15))]
    await run_glue(fake, fresh)
    assert kept(fresh)[str(project_id(1))]["red"] == pytest.approx(0.65)


async def test_the_records_are_kept_as_each_open_projects_red() -> None:
    fake, mqtt = FakePilot(), FakeMqtt()
    open_project(fake, 1, running=(wire_work(7, done=2, total=10),))
    open_project(fake, 2, stopped=(wire_work(4, state="stopped", done=3, total=10),))
    fake.streams = [Stream(ready(15))]

    await run_glue(fake, mqtt)

    assert kept(mqtt) == {str(project_id(1)): {"red": None}, str(project_id(2)): {"red": 0.3}}


async def test_a_start_reads_back_records_kept_with_a_stretch_and_keeps_them_without_it() -> None:
    fake, mqtt = FakePilot(), FakeMqtt()
    mqtt.retained[KEPT_TOPIC] = json.dumps(
        {
            str(project_id(1)): {
                "stretch": {
                    "p": 0.4,
                    "anchor": {"p": 0.2, "done": 2, "total": 10},
                    "steps": {"7": {"done": 4, "total": 10}},
                },
                "red": 0.4,
            },
            str(project_id(2)): {"stretch": None, "red": None},
        }
    ).encode()
    stopped = wire_work(7, state="stopped", done=4, total=10)
    open_project(fake, 1, running=(wire_work(8, done=6, total=10),), stopped=(stopped,))
    open_project(fake, 2, stopped=(wire_work(3, state="stopped", done=3, total=10),))
    fake.streams = [Stream(ready(15))]

    await run_glue(fake, mqtt)

    assert kept(mqtt) == {str(project_id(1)): {"red": 0.4}, str(project_id(2)): {"red": 0.3}}
    assert boards(mqtt)[0][0][:5] == [RED, RED, DARK, DARK, DARK]


@pytest.mark.parametrize(
    "records",
    [b'{"projects": []}', json.dumps({str(project_id(1)): {"stretch": None}}).encode()],
    ids=["not by project", "a record with no red"],
)
async def test_records_kept_in_another_shape_stop_the_start_before_pilot_is_read(records: bytes) -> None:
    fake, mqtt = FakePilot(), FakeMqtt()
    mqtt.retained[KEPT_TOPIC] = records

    with pytest.raises(ValidationError):
        await run(SETTINGS, pilot(fake), broker(mqtt))

    assert fake.requests == []
    assert mqtt.published == []


async def test_a_broker_that_refuses_the_glues_topic_stops_the_start_before_pilot_is_read() -> None:
    fake, mqtt = FakePilot(), FakeMqtt()
    mqtt.denied.add(KEPT_TOPIC)

    with pytest.raises(SubscriptionRefused):
        await run(SETTINGS, pilot(fake), broker(mqtt))

    assert fake.requests == []


async def test_a_drop_reads_everything_again_and_shows_what_went_on_meanwhile() -> None:
    fake, mqtt = FakePilot(), FakeMqtt()
    open_project(fake, 1)
    open_project(fake, 2)
    fake.streams = [
        Stream(ready(15), lambda: running(fake, 1, wire_work(9, done=3, total=10))),
        Stream(ready(15)),
    ]

    await run_glue(fake, mqtt)

    assert fake.asked() == OPENS + reads(1, 2) + OPENS + reads(1, 2) + OPENS
    assert boards(mqtt)[-1][0][:5] == [GREEN, "2AFF7880", DARK, DARK, DARK]


async def test_a_run_seen_to_begin_beside_one_with_no_plan_shows_its_own_steps_whatever_went_before() -> None:
    fake, mqtt = FakePilot(), FakeMqtt()
    open_project(fake, 1, running=(wire_work(7, done=8, total=10), wire_work(8)))
    fake.streams = [
        Stream(
            ready(15),
            lambda: running(fake, 1, wire_work(8)),
            work_moved(1, wire_work(7, state="idle", done=8, total=10)),
            lambda: running(fake, 1, wire_work(8), wire_work(9, done=1, total=10)),
            work_moved(1, wire_work(9, done=1, total=10)),
        )
    ]

    await run_glue(fake, mqtt)

    assert boards(mqtt)[0][0][:5] == [GREEN] * 4 + [DARK]
    assert boards(mqtt)[-1][0][:5] == ["2AFF78B2", DARK, DARK, DARK, DARK]


async def test_a_move_of_a_runs_current_line_alone_reads_nothing() -> None:
    fake, mqtt = FakePilot(), FakeMqtt()
    planned, held, job = wire_work(7, done=2, total=10), wire_work(8, state="held"), wire_work(9, pilots_own=True)
    open_project(fake, 1, running=(planned, held, job))
    fake.streams = [
        Stream(
            ready(15),
            *(work_moved(1, planned),) * 3,
            work_moved(1, held),
            work_moved(1, {**held, "state": "starting"}),
            work_moved(1, job),
        )
    ]

    await run_glue(fake, mqtt)

    assert fake.asked() == OPENS + reads(1) + OPENS


@pytest.mark.parametrize(
    "moved",
    [
        wire_work(7, done=3, total=10),
        wire_work(7, done=2, total=11),
        wire_work(7, state="stopped", done=2, total=10),
        wire_work(7, state="idle", done=2, total=10),
        wire_work(8, done=2, total=10),
    ],
    ids=["a step done", "a step added", "stopped", "its turn ended", "another run"],
)
async def test_a_move_of_what_the_board_shows_of_a_run_reads_its_project_once(moved: dict) -> None:
    fake, mqtt = FakePilot(), FakeMqtt()
    open_project(fake, 1, running=(wire_work(7, done=2, total=10),))
    open_project(fake, 2)
    line = wire_work(9, done=1, total=4)
    fake.streams = [
        Stream(
            ready(15),
            lambda: running(fake, 1, *([moved] if moved["state"] == "running" else []), line),
            work_moved(1, moved),
            work_moved(1, line),
        )
    ]

    await run_glue(fake, mqtt)

    assert fake.asked() == OPENS + reads(1, 2) + reads(1) + OPENS


async def test_a_move_in_a_project_not_held_reads_it() -> None:
    fake, mqtt = FakePilot(), FakeMqtt()
    open_project(fake, 1)
    work = wire_work(7, done=2, total=10)
    fake.streams = [
        Stream(ready(15), lambda: open_project(fake, 2, running=(work,)), work_moved(2, work), work_moved(2, work))
    ]

    await run_glue(fake, mqtt)

    assert fake.asked() == OPENS + reads(1) + reads(2) + OPENS


async def test_pilot_is_read_at_a_start_a_drop_or_an_event_and_at_no_other_time() -> None:
    fake, mqtt = FakePilot(), FakeMqtt()
    open_project(fake, 1)
    open_project(fake, 2)
    fake.streams = [
        Stream(
            ready(0.05),
            HEARTBEAT,
            message("notice_posted", {"project_id": str(project_id(1))}),
            work_moved(1, wire_work(7)),
            0.06,
            HEARTBEAT,
            project_changed(2),
        ),
        Stream(ready(0.05), HEARTBEAT, 0.06, HEARTBEAT),
    ]

    await run_glue(fake, mqtt)

    assert fake.asked() == OPENS + reads(1, 2) + reads(1) + reads(2) + OPENS + reads(1, 2) + OPENS


async def test_a_displays_topic_carries_the_screen_alone() -> None:
    fake, mqtt = FakePilot(), FakeMqtt()
    open_project(fake, 1, running=(wire_work(7, done=2, total=10),), items=(wire_item(3, "decision"),))
    further = wire_work(7, done=3, total=10)
    fake.streams = [Stream(ready(15), lambda: running(fake, 1, further), work_moved(1, further))]

    await run_glue(fake, mqtt)

    assert {topic for topic, *_ in mqtt.published} == {*SCREENS, KEPT_TOPIC}
    assert all(qos == 1 and retained for _, _, qos, retained in mqtt.published)
    for payloads in mqtt.screens().values():
        for payload in payloads:
            screen = json.loads(payload)
            assert screen.keys() == {"width", "height", "pixels"}
            assert (screen["width"], screen["height"], len(screen["pixels"])) == (8, 8, 8 * 64)
            assert str(project_id(1)) not in payload.decode()


async def test_a_display_taken_off_the_list_is_sent_nothing() -> None:
    fake, mqtt = FakePilot(), FakeMqtt()
    open_project(fake, 1)
    fake.streams = [Stream(ready(15))]
    await run_glue(fake, mqtt)
    sent = len(mqtt.published)

    fake.items[project_id(1)] = [wire_item(4, "decision")]
    fake.streams = [Stream(ready(15))]
    await run_glue(fake, mqtt, dataclasses.replace(SETTINGS, devices=DEVICES[:1]))

    assert [topic for topic, *_ in mqtt.published[sent:]] == [SCREENS[0]]
    assert rows(mqtt.retained[SCREENS[1]])[0][5] == DARK


async def test_a_project_takes_and_leaves_its_row_on_the_project_changed_that_says_so() -> None:
    fake, mqtt = FakePilot(), FakeMqtt()
    open_project(fake, 1, items=(wire_item(4, "decision"),))
    open_project(fake, 2, items=(wire_item(4, "question", urgent=True),))
    fake.tabs.append(wire_tab(3, "draft", None))

    def tab(number: int, state: str, status: str | None) -> None:
        fake.tabs[number - 1] = wire_tab(number, state, status)

    def opens_3() -> None:
        tab(3, "open", "idle")
        fake.heads[project_id(3)] = wire_head(3)
        fake.items[project_id(3)] = [wire_item(5, "review"), wire_item(6, "action")]

    fake.streams = [
        Stream(
            ready(15),
            lambda: tab(1, "open", "paused"),
            project_changed(1),
            opens_3,
            project_changed(3),
            lambda: tab(2, "finished", None),
            project_changed(2),
            lambda: tab(1, "open", "idle"),
            project_changed(1),
        )
    ]

    await run_glue(fake, mqtt)

    dots = [[row[5:7] for row in board[:3]] for board in boards(mqtt)]
    empty = [DARK] * 2
    assert dots == [
        [[ASK, DARK], [URGENT, DARK], empty],  # 1 and 2
        [[URGENT, DARK], empty, empty],  # 1 paused
        [[URGENT, DARK], [ASK, ASK], empty],  # 3 opens
        [[ASK, ASK], empty, empty],  # 2 finishes
        [[ASK, DARK], [ASK, ASK], empty],  # 1 resumed
    ]
    assert boards(mqtt)[1][1] == DARK_ROW
    assert set(kept(mqtt)) == {str(project_id(1)), str(project_id(3))}


async def test_a_read_pilot_does_not_answer_follows_the_stream_again_after_a_pause() -> None:
    fake, mqtt = FakePilot(), FakeMqtt()
    open_project(fake, 1)
    fake.failures["/api/projects/projects"] = [503, 503]
    dropped = Stream(ready(15), stays_open=True)
    fake.streams = [
        dropped,
        Stream(ready(15), stays_open=True),
        Stream(
            ready(15),
            lambda: fake.failures["/api/projects/projects"].append(503),
            project_changed(1),
            stays_open=True,
        ),
        Stream(ready(15)),
        REFUSED,
    ]
    pauses = Pauses()

    with pytest.raises(Refused):
        async with asyncio.timeout(5), broker(mqtt) as publish, pilot(fake) as read:
            await Glue(SETTINGS, read, publish, {}, sleep=pauses).follow()

    assert dropped.closed
    assert pauses.taken == [1.0, 2.0, 1.0]
    assert fake.asked() == (OPENS + reads() + OPENS + reads() + OPENS + reads(1) + reads() + OPENS + reads(1) + OPENS)
    assert len(boards(mqtt)) == 1


async def test_a_read_pilot_refuses_stops_the_glue() -> None:
    fake, mqtt = FakePilot(), FakeMqtt()
    open_project(fake, 1)
    fake.failures["/api/projects/projects"] = [403]
    fake.streams = [Stream(ready(15), stays_open=True)]

    await run_glue(fake, mqtt)

    assert fake.asked() == OPENS + reads()
    assert mqtt.screens() == {}
