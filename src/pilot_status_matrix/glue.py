"""The glue's loop: it follows Pilot's stream, reads what an opening or an event says to read, renders
the board and publishes it to every display, keeping each open project's record on the broker.

Pilot is read when the stream opens, at the start and after every drop, and on a project's event that
may change the board, and at no other time.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from contextlib import aclosing
from uuid import UUID

from pydantic import TypeAdapter

from pilot_status_matrix.board import Screen, render
from pilot_status_matrix.broker import Broker
from pilot_status_matrix.config import Settings
from pilot_status_matrix.pilot import Changed, Event, Moved, Opened, Pilot, Unreachable, pause
from pilot_status_matrix.progress import Record
from pilot_status_matrix.project import Project, Tab

logger = logging.getLogger(__name__)

KEPT_TOPIC = "pilot_status_matrix/state"
"""The glue's own topic, where the records of the open projects are kept, retained, across a restart:
a JSON object of each project's record by its id."""

_KEPT = TypeAdapter(dict[UUID, Record])


def screen_topic(device_id: str) -> str:
    return f"led_panel_controller/{device_id}/screen"


async def run(settings: Settings, pilot: Pilot, broker: Broker) -> None:
    """The glue from its start: the records kept on the broker read back, then Pilot followed.

    Raises:
        SubscriptionRefused: the broker refused the glue's own topic.
        pydantic.ValidationError: the records kept on the broker are not the shape the glue keeps.
        Refused: as ``Glue.follow``.
    """
    async with broker, pilot:
        kept = await broker.retained(KEPT_TOPIC)
        records = _KEPT.validate_json(kept, strict=True) if kept is not None else {}
        logger.info("Read back the records of %d projects", len(records))
        await Glue(settings, pilot, broker, records).follow()


class Glue:
    """The board between one read and the next: the list, the heads and open items of its open
    projects, their records and the screen last published."""

    def __init__(
        self,
        settings: Settings,
        pilot: Pilot,
        broker: Broker,
        kept: dict[UUID, Record],
        *,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        """``kept`` is the records read back at the start; ``sleep`` stands in for the process's in the
        suite."""
        self._settings = settings
        self._pilot = pilot
        self._broker = broker
        self._kept = kept
        self._sleep = sleep
        self._tabs: tuple[Tab, ...] = ()
        self._projects: dict[UUID, Project] = {}
        self._screen: Screen | None = None

    async def follow(self) -> None:
        """Follow Pilot's stream for as long as Pilot takes the glue's client: each opening reads
        everything, each event that may change the board its project again, and each read renders the
        board.

        A read Pilot does not answer counts as a drop of the stream: it opens again after a pause, as a
        stream that failed does, and its opening reads everything.

        Raises:
            Refused: Pilot or its sign-in service refused the glue's client.
        """
        failures = 0
        while True:
            try:
                async with aclosing(self._pilot.follow()) as events:
                    async for event in events:
                        await self._take(event)
                        failures = 0
            except Unreachable as error:
                logger.warning("%s; following Pilot's stream again", error)
                failures += 1
                await self._sleep(pause(failures))

    async def _take(self, event: Event) -> None:
        match event:
            case Opened():
                tabs = await self._pilot.tabs()
                self._projects = {tab.id: await self._pilot.project(tab.id) for tab in tabs if tab.state == "open"}
                self._tabs = tabs
                self._render()
            case Moved() if self._holds(event):
                pass
            case Changed(project_id) | Moved(project_id):
                # The list again, since the event may open, pause or close its project. An open project
                # not held, whose own event may still be on its way, is read as well.
                tabs = await self._pilot.tabs()
                self._projects = {
                    tab.id: self._projects[tab.id]
                    if tab.id != project_id and tab.id in self._projects
                    else await self._pilot.project(tab.id)
                    for tab in tabs
                    if tab.state == "open"
                }
                self._tabs = tabs
                self._render()

    def _holds(self, moved: Moved) -> bool:
        """Whether the project held already shows the work item as ``moved`` has it: among its running
        work, with the same steps. A run sends most of its moves for its current line alone, which the
        board does not show."""
        project = self._projects.get(moved.project_id)
        return (
            moved.going
            and project is not None
            and any(
                work.id == moved.work_id
                and (work.steps_done, work.steps_total) == (moved.steps_done, moved.steps_total)
                for work in project.head.running_work
            )
        )

    def _render(self) -> None:
        """Render the board, and publish it to every display where it changed, and the records where
        they did."""
        screen, records = render(
            self._tabs,
            self._projects,
            self._kept,
            handle=self._settings.handle,
            palette=self._settings.palette,
        )
        if screen != self._screen:
            payload = screen.payload()
            for device_id in self._settings.devices:
                self._broker.publish(screen_topic(device_id), payload)
            logger.info("Published the board to %d displays: %s", len(self._settings.devices), " ".join(screen.rows()))
            self._screen = screen
        if records != self._kept:
            self._broker.publish(KEPT_TOPIC, _KEPT.dump_json(records))
            self._kept = records
