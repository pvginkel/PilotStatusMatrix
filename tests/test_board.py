import json
from uuid import UUID

import pytest
from factories import OPERATOR, head, item, job, member, project, project_id, run, tab

from pilot_status_matrix.board import DARK, Colour, Palette, Pixel, Screen, render
from pilot_status_matrix.progress import Record
from pilot_status_matrix.project import Project, Tab

PALETTE = Palette()

# The page's letters: G green, g green dimmed, W white, d white at 20 %, B blue, O orange and R red;
# w and r a dimmed white and red.
FULL = {
    "d": PALETTE.nothing_scheduled,
    "G": PALETTE.running,
    "W": PALETTE.paused,
    "R": PALETTE.stopped,
    "O": PALETTE.urgent,
    "B": PALETTE.ask,
}
DIMMED = {"g": PALETTE.running, "w": PALETTE.paused, "r": PALETTE.stopped}
# The avatar colours by their slot, from 1.
FULL |= {str(slot): colour for slot, colour in enumerate(PALETTE.avatars, start=1)}


def letter(pixel: Pixel) -> str:
    if pixel == DARK:
        return "."
    for name, colour in FULL.items():
        if pixel == colour.at(1.0):
            return name
    for name, colour in DIMMED.items():
        if pixel[:3] == (colour.red, colour.green, colour.blue):
            return name
    raise AssertionError(f"{pixel} is no colour of the palette")


def rows(screen: Screen) -> list[str]:
    return ["".join(letter(pixel) for pixel in screen.pixels[row * 8 : row * 8 + 8]) for row in range(8)]


def draw(
    *shown: tuple[Tab, Project],
    kept: dict[UUID, Record] | None = None,
    palette: Palette = PALETTE,
) -> tuple[Screen, dict[UUID, Record]]:
    return render(
        [each for each, _ in shown],
        {each.id: read for each, read in shown},
        kept or {},
        handle=OPERATOR,
        palette=palette,
    )


def board(*shown: tuple[Tab, Project]) -> list[str]:
    return rows(draw(*shown)[0])


def bar(read: Project) -> str:
    return board((tab(1), read))[0][:5]


DARK_ROW = "........"


def test_the_pages_board() -> None:
    chat = project(head(running=(run(4, 13, 20),)), (item(9, "decision"),))
    v1_1 = project(head(progress=(2, 5)))
    dash = project(items=(item(3, "question"), item(7, "notice", urgent=True)))
    cards = project(head(stopped=(run(2, 2, 5),)))
    assert board((tab(1), chat), (tab(2, status="paused"), v1_1), (tab(3), dash), (tab(4), cards)) == [
        "GGGg.B..",
        "dddddOB.",
        "RR......",
        *[DARK_ROW] * 5,
    ]


def test_the_screen_is_the_displays_payload() -> None:
    screen, _ = draw((tab(1), project(head(running=(run(4, 1, 2),)))))
    payload = json.loads(screen.payload())
    assert payload["width"] == 8
    assert payload["height"] == 8
    assert payload["pixels"] == "2AFF78FF" + "2AFF78FF" + "2AFF7880" + "00000000" * 61
    assert screen.payload().startswith('{"width": 8, "height": 8, "pixels": "')


# The rows


def test_drafts_and_finished_projects_take_no_row() -> None:
    assert board(
        (tab(1, state="draft", status=None), project()),
        (tab(2, state="finished", status=None), project(items=(item(5, "archive_question"),))),
        (tab(3), project(head(stopped=(job(1),), progress=(1, 1)))),
    ) == ["RRRRR...", *[DARK_ROW] * 7]


@pytest.mark.parametrize("status", ["paused", "pausing"])
def test_a_paused_or_pausing_project_is_left_out(status: str) -> None:
    assert board((tab(1, status=status), project()), (tab(2), project(head(stopped=(job(1),))))) == [
        "r.......",
        *[DARK_ROW] * 7,
    ]


def test_the_operators_projects_come_first_then_the_rest_each_in_the_lists_order() -> None:
    others = head(members=(member("someone"),))
    theirs = head(members=())
    operators = head(members=(member(OPERATOR),))
    assert board(
        (tab(1), project(others, (item(1, "question"),))),
        (tab(2), project(head(members=(member("someone", 2), member(OPERATOR))), (item(1, "question", urgent=True),))),
        (tab(3), project(theirs)),
        (tab(4), project(operators, (item(1, "question"), item(2, "question")))),
    )[:4] == ["dddddO.2", "dddddBB1", "dddddB.1", "ddddd..."]


def test_the_first_eight_show_and_nothing_scrolls() -> None:
    shown = [(tab(number), project()) for number in range(1, 9)]
    ninth = (tab(9), project(head(stopped=(job(1),))))
    assert board(*shown, ninth) == ["ddddd..."] * 8


def test_the_rows_below_the_last_project_stay_dark() -> None:
    assert board((tab(1), project()), (tab(2), project())) == ["ddddd..."] * 2 + [DARK_ROW] * 6
    assert board() == [DARK_ROW] * 8


def test_every_open_projects_record_is_followed_its_row_shown_or_not() -> None:
    shown = [(tab(number), project()) for number in range(1, 9)]
    paused = tab(20, status="pausing")
    ninth = tab(21)
    _, kept = draw(
        *shown,
        (paused, project(head(stopped=(run(1, 6, 10),)))),
        (ninth, project(head(stopped=(run(1, 4, 10),)))),
    )
    assert kept[project_id(20)].red == pytest.approx(0.6)
    assert kept[project_id(21)].red == pytest.approx(0.4)

    resumed, _ = draw((tab(20), project(head(running=(run(2, 9, 10),), stopped=(run(1, 6, 10),)))), kept=kept)
    assert rows(resumed)[0] == "RRR....."


def test_a_project_that_is_no_longer_open_is_no_longer_kept() -> None:
    _, kept = draw((tab(1), project(head(running=(run(1, 3, 10),)))), (tab(2), project()))
    assert set(kept) == {project_id(1), project_id(2)}
    _, kept = draw((tab(1, state="finished", status=None), project()), (tab(2), project()), kept=kept)
    assert set(kept) == {project_id(2)}


# The bar


@pytest.mark.parametrize(
    ("read", "expected"),
    [
        (project(head(running=(run(1, 3, 5),), stopped=(run(2, 1, 5),))), "red"),
        (project(head(running=(job(1),), stopped=(job(2),))), "red"),
        (project(head(running=(run(1, 3, 5), job(2))), (item(4, "card_wait"),)), "green"),
        (project(head(running=(job(1),), progress=(1, 5))), "green"),
        (project(head(running=(job(1),), progress=(1, 5)), (item(4, "timed_wait"), item(1, "work"))), "green"),
        (project(head(progress=(1, 5)), (item(4, "card_wait"),)), "white"),
        (project(head(progress=(1, 5)), (item(4, "timed_wait"),)), "white"),
        (project(head(progress=(1, 5)), (item(4, "work"),)), "white"),
        (project(head(progress=(1, 5)), (item(4, "question"),)), "nothing scheduled"),
        (project(head(progress=(1, 5))), "nothing scheduled"),
    ],
    ids=[
        "a run stopped",
        "a job of Pilot's stopped",
        "a run runs",
        "a job of Pilot's runs, starts or is held",
        "a job of Pilot's goes while the project waits",
        "a wait on a card",
        "a wait on a time",
        "a run halted at the usage limit",
        "waiting on the operator alone",
        "nothing at all",
    ],
)
def test_the_first_state_that_holds_wins(read: Project, expected: str) -> None:
    colours = {
        "red": PALETTE.stopped,
        "green": PALETTE.running,
        "white": PALETTE.paused,
        "nothing scheduled": PALETTE.nothing_scheduled,
    }
    pixel = draw((tab(1), read))[0].pixels[0]
    assert pixel[:3] == (colours[expected].red, colours[expected].green, colours[expected].blue)
    assert (pixel == PALETTE.nothing_scheduled.at(1.0)) == (expected == "nothing scheduled")


def test_a_run_that_published_no_steps_shows_the_plans_steps_in_green() -> None:
    assert bar(project(head(running=(run(1),), progress=(12, 14)))) == "GGGGg"


def test_a_run_switches_from_the_plans_steps_to_its_own_once_it_publishes_its_plan() -> None:
    assert bar(project(head(running=(run(1),), progress=(12, 14)))) == "GGGGg"
    assert bar(project(head(running=(run(1, 1, 10),), progress=(12, 14)))) == "g...."
    assert bar(project(head(running=(run(1, 5, 10),), progress=(12, 14)))) == "GGg.."


def test_a_run_with_a_plan_beside_one_with_none_shows_its_own_steps() -> None:
    assert bar(project(head(running=(run(1), run(2, 2, 4)), progress=(12, 14)))) == "GGg.."


def test_a_run_just_started_beside_one_with_no_plan_shows_its_own_steps_whatever_went_before() -> None:
    screen, kept = draw((tab(1), project(head(running=(run(1, 8, 10), run(2)), progress=(12, 14)))))
    assert rows(screen)[0][:5] == "GGGG."
    screen, kept = draw((tab(1), project(head(running=(run(2),), progress=(12, 14)))), kept=kept)
    assert rows(screen)[0][:5] == "GGGGg"
    started, _ = draw((tab(1), project(head(running=(run(2), run(3, 1, 10)), progress=(12, 14)))), kept=kept)
    assert rows(started)[0][:5] == "g...."


def test_runs_with_plans_show_their_steps_together() -> None:
    assert bar(project(head(running=(run(1, 2, 4), run(2, 3, 6))))) == "GGg.."


def test_a_run_that_adds_steps_takes_the_bar_back() -> None:
    screen, kept = draw((tab(1), project(head(running=(run(1, 6, 10),)))))
    assert rows(screen)[0][:5] == "GGG.."
    added, _ = draw((tab(1), project(head(running=(run(1, 6, 15),)))), kept=kept)
    assert rows(added)[0][:5] == "GG..."


def test_a_job_of_pilots_shows_the_plans_steps_in_green() -> None:
    assert bar(project(head(running=(job(1),), progress=(4, 10)))) == "GG..."
    assert bar(project(head(running=(job(1),), progress=(4, 20)))) == "G...."


def test_a_run_going_beside_a_job_of_pilots_shows_its_own_steps() -> None:
    assert bar(project(head(running=(run(1, 4, 5), job(2)), progress=(1, 10)))) == "GGGG."


def test_a_run_with_no_plan_beside_a_job_of_pilots_shows_the_plans_steps() -> None:
    assert bar(project(head(running=(run(1), job(2)), progress=(4, 10)))) == "GG..."


def test_a_run_hands_the_green_bar_to_the_plan_once_only_a_job_of_pilots_goes() -> None:
    assert bar(project(head(running=(run(1, 8, 10),), progress=(1, 5)))) == "GGGG."
    assert bar(project(head(running=(job(2),), progress=(2, 5)))) == "GG..."


def test_a_green_bar_takes_nothing_from_the_record_kept() -> None:
    screen, kept = draw(
        (tab(1), project(head(running=(run(1, 4, 5),), progress=(1, 10)))), kept={project_id(1): Record(red=0.2)}
    )
    assert rows(screen)[0][:5] == "GGGG."
    assert kept == {project_id(1): Record(red=None)}


def test_white_shows_the_plans_steps_as_they_stand() -> None:
    waiting = (item(4, "card_wait"),)
    assert bar(project(head(progress=(4, 10)), waiting)) == "WW..."
    assert bar(project(head(progress=(4, 20)), waiting)) == "W...."


def test_nothing_scheduled_is_all_five_pixels_dim_white() -> None:
    assert draw((tab(1), project()))[0].pixels[:5] == (Pixel(0xFF, 0xFF, 0xFF, 102),) * 5


def test_a_pixel_is_a_fifth_of_the_bar_and_the_leading_pixel_carries_the_rest() -> None:
    green = PALETTE.running
    assert draw((tab(1), project(head(running=(run(1, 1, 2),)))))[0].pixels[:5] == (
        green.at(1.0),
        green.at(1.0),
        Pixel(0x2A, 0xFF, 0x78, 128),
        DARK,
        DARK,
    )


def test_a_run_of_thirty_steps_moves_the_bar_at_each_step() -> None:
    screen, _ = draw((tab(1), project(head(running=(run(1, 0, 30),)))))
    for done in range(1, 31):
        moved, _ = draw((tab(1), project(head(running=(run(1, done, 30),)))))
        assert moved != screen
        screen = moved


def test_a_full_green_bar_still_runs_and_done_differs_in_colour() -> None:
    assert board((tab(1), project(head(running=(run(1, 30, 30),)))))[0] == "GGGGG..."
    assert board((tab(1), project()))[0] == "ddddd..."


@pytest.mark.parametrize(
    ("read", "colour"),
    [
        (project(head(running=(run(1),))), PALETTE.running),
        (project(head(running=(run(1, 0, 10),))), PALETTE.running),
        (project(head(stopped=(run(1, 0, 10),))), PALETTE.stopped),
        (project(head(running=(job(1),))), PALETTE.running),
        (project(items=(item(1, "card_wait"),)), PALETTE.paused),
    ],
    ids=[
        "a run with no steps yet",
        "a run with none done",
        "a red at nothing",
        "a job of Pilot's at nothing",
        "a white at nothing",
    ],
)
def test_a_bar_at_nothing_shows_its_first_pixel_dim_in_its_colour(read: Project, colour: Colour) -> None:
    assert draw((tab(1), read))[0].pixels[:5] == (colour.at(PALETTE.first_pixel), DARK, DARK, DARK, DARK)


def test_a_bar_near_nothing_shows_its_first_pixel_a_little_brighter() -> None:
    screen, _ = draw((tab(1), project(head(running=(run(1, 1, 100),)))))
    assert screen.pixels[:5] == (Pixel(0x2A, 0xFF, 0x78, 110), DARK, DARK, DARK, DARK)


def test_how_dim_the_first_pixel_shows_is_the_palettes() -> None:
    palette = Palette(first_pixel=0.1)
    screen, _ = draw((tab(1), project(head(running=(run(1),)))), palette=palette)
    assert screen.pixels[0] == Pixel(0x2A, 0xFF, 0x78, 26)


# The dots


@pytest.mark.parametrize(
    "kind", ["decision", "confirmation", "question", "action", "document", "review", "archive_question"]
)
def test_an_item_that_asks_something_gets_a_blue_dot(kind: str) -> None:
    assert board((tab(1), project(items=(item(1, kind),))))[0][5:7] == "B."


@pytest.mark.parametrize("kind", ["notice", "debrief_notice", "opening", "work", "card_wait", "timed_wait"])
def test_an_item_that_asks_nothing_gets_no_dot_unless_urgent(kind: str) -> None:
    assert board((tab(1), project(items=(item(1, kind),))))[0][5:7] == ".."
    assert board((tab(1), project(items=(item(1, kind, urgent=True),))))[0][5:7] == "O."


def test_an_urgent_item_is_orange_whatever_its_kind() -> None:
    assert board((tab(1), project(items=(item(1, "decision", urgent=True),))))[0][5:7] == "O."


@pytest.mark.parametrize(
    ("each", "dotted"),
    [
        (item(1), True),
        (item(1, folded=True), False),
        (item(1, pilots_work=True), False),
        (item(1, "document", awaiting_read=True), False),
        (item(1, urgent=True, folded=True), False),
    ],
    ids=[
        "open",
        "folded",
        "pilots work on it",
        "awaiting its read",
        "urgent and folded",
    ],
)
def test_which_items_get_a_dot(each, dotted: bool) -> None:
    assert (board((tab(1), project(items=(each,))))[0][5:7] != "..") == dotted


def test_the_two_most_recent_show_the_newest_in_column_6() -> None:
    items = (
        item(3, "question"),
        item(12, "notice"),
        item(1, "decision", urgent=True),
        item(8, "action", urgent=True),
        item(5, "review"),
        item(10, "question", folded=True),
    )
    assert board((tab(1), project(items=items)))[0][5:7] == "OB"
    assert board((tab(1), project(items=items[:1] + items[2:3])))[0][5:7] == "BO"
    assert board((tab(1), project(items=items[:1])))[0][5:7] == "B."


# The first member


@pytest.mark.parametrize(("slot", "colour"), [(1, 0), (2, 1), (3, 2), (4, 3), (5, 4), (6, 5), (7, 0), (12, 5), (13, 0)])
def test_the_last_pixel_is_the_first_members_avatar_colour_by_their_slot(slot: int, colour: int) -> None:
    read = project(head(members=(member("someone", slot), member(OPERATOR, 2))))
    assert draw((tab(1), read))[0].pixels[7] == PALETTE.avatars[colour].at(1.0)


def test_the_last_pixel_is_the_member_who_joined_first_the_operator_or_another() -> None:
    assert board(
        (tab(1), project(head(members=(member(OPERATOR, 1), member("someone", 2))))),
        (tab(2), project(head(members=(member("someone", 2), member(OPERATOR, 1))))),
    )[:2] == ["ddddd..1", "ddddd..2"]


def test_a_project_with_no_member_leaves_its_last_pixel_dark() -> None:
    assert draw((tab(1), project(head(members=()))))[0].pixels[7] == DARK


def test_the_first_member_shows_beside_the_bar_and_the_two_dots_whatever_else_shows() -> None:
    items = (item(3, "question"), item(7, "notice", urgent=True), item(9, "decision"))
    assert board(
        (tab(1), project(head(running=(run(1, 3, 5),), members=(member(OPERATOR, 2),)), items)),
        (tab(2), project(head(members=(member("someone", 1),)))),
        (tab(3), project(head(stopped=(job(1),), members=(member(OPERATOR, 6),)))),
    )[:3] == ["GGG..BO2", "r......6", "ddddd..1"]


# The colours


def test_the_colours_start_from_the_boards() -> None:
    assert Palette() == Palette(
        running=Colour(0x2A, 0xFF, 0x78),
        paused=Colour(0xFF, 0xFF, 0xFF),
        stopped=Colour(0xFF, 0x47, 0x47),
        nothing_scheduled=Colour(0xFF, 0xFF, 0xFF, 0.4),
        urgent=Colour(0xFF, 0x73, 0x16),
        ask=Colour(0x68, 0xAC, 0xFF),
        first_pixel=0.4,
        avatars=(
            Colour(0x52, 0xA0, 0xFF),
            Colour(0xFF, 0x4A, 0xA4),
            Colour(0x7B, 0xFF, 0xAC),
            Colour(0xFF, 0xAF, 0x56),
            Colour(0x9A, 0x60, 0xFF),
            Colour(0x6E, 0xEB, 0xFF),
        ),
    )


def test_the_colours_are_the_palettes() -> None:
    palette = Palette(running=Colour(1, 2, 3, 0.5), ask=Colour(4, 5, 6), avatars=(Colour(7, 8, 9), Colour(10, 11, 12)))
    read = project(head(running=(run(1, 1, 5),), members=(member(OPERATOR, 3),)), (item(1, "question"),))
    screen, _ = draw((tab(1), read), palette=palette)
    assert screen.pixels[0] == Pixel(1, 2, 3, 128)
    assert screen.pixels[5] == Pixel(4, 5, 6, 255)
    assert screen.pixels[7] == Pixel(7, 8, 9, 255)
