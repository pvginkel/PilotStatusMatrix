import pytest

from pilot_status_matrix.sse import Frame, frames

pytestmark = pytest.mark.anyio


async def read(*lines: str) -> list[Frame]:
    async def each():
        for line in lines:
            yield line

    return [frame async for frame in frames(each())]


async def test_a_blank_line_ends_each_frame_named_or_not() -> None:
    assert await read("event: ready", 'data: {"heartbeat":5}', "", 'data: {"type":"x"}', "") == [
        Frame("ready", '{"heartbeat":5}'),
        Frame(None, '{"type":"x"}'),
    ]


async def test_an_empty_data_line_is_a_frame_with_empty_data() -> None:
    assert await read("event: heartbeat", "data:", "") == [Frame("heartbeat", "")]


async def test_data_lines_join_by_line_feeds_and_lose_one_leading_space_alone() -> None:
    assert await read("data: one", "data:  two", "data:three", "") == [Frame(None, "one\n two\nthree")]


async def test_a_frame_with_no_data_a_comment_and_other_fields_are_passed_over() -> None:
    assert await read("event: lonely", "", ": a comment", "id: 4", "retry: 10", "data: x", "", "") == [Frame(None, "x")]


async def test_a_frame_the_stream_ends_in_is_not_handed_on() -> None:
    assert await read("data: cut", "data: short") == []
