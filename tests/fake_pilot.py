"""Pilot's routes and stream, and its sign-in service's token endpoint, as an httpx transport answers
them in place of the network, with every request it was asked."""

import asyncio
import json
from collections.abc import AsyncIterator, Callable
from typing import Any
from uuid import UUID

import httpx
from factories import OPERATOR, project_id, work_id

PILOT = "https://pilot.test"
TOKEN_URL = "https://sign-in.test/realms/pilot/protocol/openid-connect/token"
CLIENT_ID = "pilot-status-matrix"
SECRET = "the-client-secret"

HEARTBEAT = b"event: heartbeat\ndata:\n\n"


def frame(event: str | None, data: Any) -> bytes:
    named = f"event: {event}\n" if event is not None else ""
    return f"{named}data: {json.dumps(data, separators=(',', ':'))}\n\n".encode()


def ready(heartbeat: float) -> bytes:
    return frame("ready", {"heartbeat": heartbeat})


def message(type: str, payload: Any) -> bytes:
    return frame(None, {"type": type, "payload": payload})


def project_changed(number: int) -> bytes:
    return message("project_changed", {"project_id": str(project_id(number))})


def work_moved(number: int, work: dict[str, Any]) -> bytes:
    """A project's ``work_moved`` of ``work``, a head's ``wire_work``."""
    done, total = work["steps_done"], work["steps_total"]
    return message(
        "work_moved",
        {
            "project_id": str(project_id(number)),
            "item_id": work["id"],
            "work": {
                "state": work["state"],
                "current_line": {"text": "Reading the plan"},
                "pilots_own": work["pilots_own"],
                "progress": [
                    {"code": f"P{at}", "label": f"Step {at}", "state": "done" if at < done else "pending", "why": None}
                    for at in range(total)
                ],
            },
        },
    )


class Stream(httpx.AsyncByteStream):
    """A stream's body: its parts, a frame sent, a pause in seconds or a step the test takes once the
    stream is read that far, then its end, or silence where it stays open."""

    def __init__(self, *parts: bytes | float | Callable[[], None], stays_open: bool = False) -> None:
        self.parts = parts
        self.stays_open = stays_open
        self.closed = False

    async def __aiter__(self) -> AsyncIterator[bytes]:
        for part in self.parts:
            if isinstance(part, bytes):
                yield part
            elif callable(part):
                part()
            else:
                await asyncio.sleep(part)
        if self.stays_open:
            await asyncio.Event().wait()

    async def aclose(self) -> None:
        self.closed = True


def wire_tab(number: int, state: str = "open", status: str | None = "idle") -> dict[str, Any]:
    return {
        "id": str(project_id(number)),
        "address": f"project-{number}",
        "name": f"Project {number}",
        "ticket": None,
        "state": state,
        "finished_at": None,
        "status": status,
        "member": False,
        "progress": {"done": 0, "total": 0, "in_progress": []},
        "badge": {"count": 0, "urgent": False},
    }


def wire_work(seq: int, *, state: str = "running", pilots_own: bool = False, done: int = 0, total: int = 0) -> dict:
    return {
        "id": str(work_id(seq)),
        "seq": seq,
        "title": f"Work {seq}",
        "environment": None,
        "state": state,
        "pilots_own": pilots_own,
        "in_progress": [],
        "steps_done": done,
        "steps_total": total,
        "eta": None,
    }


def wire_head(
    number: int,
    *,
    members: tuple[str, ...] = (OPERATOR,),
    progress: tuple[int, int] = (0, 0),
    running: tuple[dict, ...] = (),
    stopped: tuple[dict, ...] = (),
    slots: tuple[int, ...] | None = None,
) -> dict[str, Any]:
    """A project's head, its ``members`` the first to join first, with ``slots`` their avatar slots, from
    1 in turn unless given."""
    return {
        "id": str(project_id(number)),
        "address": f"project-{number}",
        "state": "open",
        "status": "idle",
        "member": False,
        "members": [
            {"handle": handle, "name": handle.title(), "initials": handle[:2].upper(), "avatar_slot": slot}
            for handle, slot in zip(members, slots or range(1, len(members) + 1), strict=True)
        ],
        "creator": None,
        "progress": {"done": progress[0], "total": progress[1], "in_progress": []},
        "tasks": [],
        "notes": [],
        "running_work": list(running),
        "stopped_work": list(stopped),
        "estimate": None,
        "open_items": 0,
    }


def wire_item(
    seq: int,
    kind: str = "question",
    *,
    for_handle: str | None = None,
    urgent: bool = False,
    folded: bool = False,
    awaiting_read: bool = False,
    pilots_work: dict | None = None,
) -> dict[str, Any]:
    return {
        "seq": seq,
        "kind": kind,
        "title": f"Item {seq}",
        "path": None,
        "created_at": "2026-12-18T10:00:00Z",
        "done_cause": None,
        "for_handle": for_handle,
        "urgent": urgent,
        "folded": folded,
        "awaiting_read": awaiting_read,
        "pilots_work": pilots_work,
    }


class Pauses:
    """Takes the pauses asked for, none of them waited."""

    def __init__(self) -> None:
        self.taken: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.taken.append(seconds)


class FakePilot:
    """What Pilot answers: ``tabs``, ``heads`` and ``items`` by project id, and each opening of the
    stream from ``streams`` in turn, a ``Stream``, a status or an error raised. ``failures`` answers a
    path, the token endpoint's included, with a status or an error in place of its answer, the first
    of each path's list at each call, until the list is empty."""

    def __init__(self) -> None:
        self.tabs: list[dict[str, Any]] = []
        self.heads: dict[UUID, dict[str, Any]] = {}
        self.items: dict[UUID, list[dict[str, Any]]] = {}
        self.streams: list[Stream | int | Exception] = []
        self.failures: dict[str, list[int | Exception]] = {}
        self.lifetime = 300  # a token's, in seconds
        self.minted: list[str] = []
        self.requests: list[httpx.Request] = []
        self.transport = httpx.MockTransport(self._answer)

    def asked(self, host: str = "pilot.test") -> list[str]:
        """The requests Pilot was asked, as ``<method> <path>``."""
        return [f"{request.method} {request.url.path}" for request in self.requests if request.url.host == host]

    async def _answer(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        if failures := self.failures.get(path):
            failure = failures.pop(0)
            if isinstance(failure, Exception):
                raise failure
            return httpx.Response(failure)
        if str(request.url) == TOKEN_URL:
            self.minted.append(f"token-{len(self.minted) + 1}")
            return httpx.Response(
                200, json={"access_token": self.minted[-1], "expires_in": self.lifetime, "token_type": "Bearer"}
            )
        if path == "/api/projects/sse/stream":
            assert self.streams, "Pilot's stream opened more often than the test has answers for"
            answer = self.streams.pop(0)
            if isinstance(answer, Exception):
                raise answer
            if isinstance(answer, int):
                return httpx.Response(answer)
            return httpx.Response(200, headers={"Content-Type": "text/event-stream"}, stream=answer)
        if path == "/api/projects/projects":
            return httpx.Response(200, json={"projects": self.tabs})
        if path == "/api/projects/projects/items":
            return httpx.Response(200, json={"items": self.items[UUID(request.url.params["address"])]})
        if path.startswith("/api/projects/projects/"):
            return httpx.Response(200, json=self.heads[UUID(path.removeprefix("/api/projects/projects/"))])
        raise AssertionError(f"Pilot has no route {request.method} {path}")
