"""The frames of a server-sent event stream, read from its lines as a browser's ``EventSource`` reads
them."""

from collections.abc import AsyncIterable, AsyncIterator
from dataclasses import dataclass


@dataclass(frozen=True)
class Frame:
    event: str | None  # none for an unnamed message
    data: str  # its data lines, joined by line feeds


async def frames(lines: AsyncIterable[str]) -> AsyncIterator[Frame]:
    """Each frame the lines carry, ended by a blank line. A frame with no data line is no frame, and a
    comment and a field other than ``event`` and ``data`` are passed over."""
    event: str | None = None
    data: list[str] = []
    async for line in lines:
        if not line:
            if data:
                yield Frame(event, "\n".join(data))
            event, data = None, []
            continue
        field, _, value = line.partition(":")
        value = value.removeprefix(" ")
        if field == "event":
            event = value
        elif field == "data":
            data.append(value)
