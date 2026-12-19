import pytest
from factories import head, job, run

from pilot_status_matrix.progress import Record, follow

# A project the glue has read before, with no stretch.
QUIET = Record(stretch=None, red=None)


def walk(record: Record | None, *heads, following: bool = True) -> Record:
    for each in heads:
        record = follow(record, each, following=following)
    return record


def p(record: Record) -> float:
    return record.stretch.p


def test_the_operators_example() -> None:
    record = walk(QUIET, head(running=(run(1, 0, 10),)), head(running=(run(1, 8, 10),)))
    assert p(record) == pytest.approx(0.8)

    # A step is added, so 3 of 11 are left: the 20 % still empty is shared by 3 steps.
    record = follow(record, head(running=(run(1, 8, 11),)), following=True)
    assert p(record) == pytest.approx(0.8)
    record = follow(record, head(running=(run(1, 9, 11),)), following=True)
    assert round((p(record) - 0.8) * 100, 1) == 6.7
    record = walk(record, head(running=(run(1, 10, 11),)), head(running=(run(1, 11, 11),)))
    assert p(record) == pytest.approx(1.0)


def test_a_stretch_the_glue_sees_begin_starts_at_zero() -> None:
    record = follow(QUIET, head(running=(run(1, 3, 10),)), following=True)
    assert p(record) == 0.0
    record = follow(record, head(running=(run(1, 4, 10),)), following=True)
    assert p(record) == pytest.approx(1 / 7)


@pytest.mark.parametrize(
    ("record", "following"),
    [(None, True), (None, False), (QUIET, False)],
    ids=["no record", "no record, after a drop", "after a drop"],
)
def test_a_stretch_met_anew_starts_at_its_runs_own_count(record: Record | None, following: bool) -> None:
    record = follow(record, head(running=(run(1, 3, 10),)), following=following)
    assert p(record) == pytest.approx(0.3)
    record = walk(record, head(running=(run(1, 2, 10),)), head(running=(run(1, 4, 10),)))
    assert p(record) == pytest.approx(0.4)


def test_a_step_back_from_done_never_moves_the_bar_back() -> None:
    record = walk(QUIET, head(running=(run(1, 0, 10),)), head(running=(run(1, 6, 10),)))
    record = follow(record, head(running=(run(1, 5, 10),)), following=True)
    assert p(record) == pytest.approx(0.6)
    record = follow(record, head(running=(run(1, 6, 10),)), following=True)
    assert p(record) == pytest.approx(0.6)
    record = follow(record, head(running=(run(1, 7, 10),)), following=True)
    assert p(record) == pytest.approx(0.7)


def test_a_total_that_shrinks_takes_an_anchor_so_the_rest_goes_faster() -> None:
    record = walk(QUIET, head(running=(run(1, 0, 10),)), head(running=(run(1, 5, 10),)))
    record = follow(record, head(running=(run(1, 5, 9),)), following=True)
    assert p(record) == pytest.approx(0.5)
    record = follow(record, head(running=(run(1, 6, 9),)), following=True)
    assert p(record) == pytest.approx(0.625)


def test_a_run_with_no_steps_yet_counts_from_its_list() -> None:
    record = walk(QUIET, head(running=(run(1),)), head(running=(run(1),)))
    assert p(record) == 0.0
    record = walk(record, head(running=(run(1, 0, 10),)), head(running=(run(1, 1, 10),)))
    assert p(record) == pytest.approx(0.1)


def test_work_items_that_run_together_count_together() -> None:
    record = follow(None, head(running=(run(1, 2, 10), run(2, 3, 10))), following=False)
    assert p(record) == pytest.approx(0.25)


def test_a_work_item_that_ends_inside_the_stretch_keeps_its_steps() -> None:
    record = walk(
        QUIET,
        head(running=(run(1, 0, 4), run(2, 0, 6))),
        head(running=(run(1, 4, 4), run(2, 2, 6))),
        head(running=(run(2, 3, 6),)),
    )
    assert p(record) == pytest.approx(0.7)
    assert set(record.stretch.steps) == {1, 2}


def test_pilots_own_jobs_are_no_part_of_a_stretch() -> None:
    assert follow(QUIET, head(running=(job(5),)), following=True).stretch is None

    record = walk(QUIET, head(running=(run(1, 0, 10), job(5))), head(running=(run(1, 5, 10), job(5))))
    assert set(record.stretch.steps) == {1}
    assert p(record) == pytest.approx(0.5)


def test_the_stretch_ends_when_none_runs_and_the_next_starts_at_zero() -> None:
    record = walk(QUIET, head(running=(run(1, 0, 10),)), head(running=(run(1, 8, 10),)))
    record = follow(record, head(running=(job(5),)), following=True)
    assert record.stretch is None
    record = follow(record, head(running=(run(2, 1, 10),)), following=True)
    assert p(record) == 0.0


def test_a_stopped_run_holds_its_stretch_and_a_resume_carries_it_on() -> None:
    record = walk(QUIET, head(running=(run(1, 0, 10),)), head(running=(run(1, 4, 10),)))
    record = follow(record, head(stopped=(run(1, 4, 10),)), following=True)
    assert p(record) == pytest.approx(0.4)
    assert record.red == pytest.approx(0.4)

    record = follow(record, head(running=(run(1, 5, 10),)), following=True)
    assert p(record) == pytest.approx(0.5)
    assert record.red is None


def test_a_halted_run_ends_its_stretch_and_its_nudge_starts_again_from_empty() -> None:
    record = walk(QUIET, head(running=(run(1, 0, 10),)), head(running=(run(1, 6, 10),)))
    # Halted at the usage limit, the run is in neither of the head's lists.
    record = follow(record, head(), following=True)
    assert record.stretch is None
    record = follow(record, head(running=(run(1, 6, 10),)), following=True)
    assert p(record) == 0.0


def test_a_red_bar_stays_where_it_stood_while_the_stretch_counts_on() -> None:
    record = walk(
        QUIET,
        head(running=(run(1, 0, 10), run(2, 0, 10))),
        head(running=(run(1, 3, 10), run(2, 3, 10))),
        head(running=(run(2, 3, 10),), stopped=(run(1, 3, 10),)),
    )
    assert record.red == pytest.approx(0.3)

    record = follow(record, head(running=(run(2, 9, 10),), stopped=(run(1, 3, 10),)), following=True)
    assert record.red == pytest.approx(0.3)
    assert p(record) == pytest.approx(0.6)

    record = follow(record, head(running=(run(1, 3, 10), run(2, 9, 10))), following=True)
    assert record.red is None
    assert p(record) == pytest.approx(0.6)


@pytest.mark.parametrize(("record", "following"), [(None, True), (QUIET, False)], ids=["no record", "after a drop"])
def test_a_stopped_run_met_anew_shows_red_at_its_own_count(record: Record | None, following: bool) -> None:
    record = follow(record, head(stopped=(run(1, 2, 5),)), following=following)
    assert record.red == pytest.approx(0.4)


def test_a_stopped_job_alone_turns_red_where_the_plan_stood() -> None:
    record = follow(QUIET, head(stopped=(job(3),), progress=(3, 10)), following=True)
    assert record.stretch is None
    assert record.red == pytest.approx(0.3)


def test_a_run_that_published_no_steps_turns_red_where_the_plan_stood() -> None:
    record = walk(
        QUIET,
        head(running=(run(1),), progress=(3, 10)),
        head(stopped=(run(1),), progress=(3, 10)),
    )
    assert record.red == pytest.approx(0.3)


def test_a_stopped_job_beside_a_run_turns_red_where_the_run_stood() -> None:
    record = walk(
        QUIET,
        head(running=(run(1, 0, 10),), progress=(2, 10)),
        head(running=(run(1, 5, 10),), stopped=(job(9),), progress=(2, 10)),
    )
    assert record.red == pytest.approx(0.5)


def test_a_red_ends_with_the_last_stopped_item_and_the_next_takes_its_own_length() -> None:
    record = walk(
        QUIET,
        head(running=(run(1, 0, 10),)),
        head(running=(run(1, 3, 10),), stopped=(job(9),)),
        head(running=(run(1, 8, 10),)),
    )
    assert record.red is None
    record = follow(record, head(running=(run(1, 8, 10),), stopped=(job(9),)), following=True)
    assert record.red == pytest.approx(0.8)


def test_a_red_bar_survives_a_restart() -> None:
    record = walk(QUIET, head(running=(run(1, 0, 10),)), head(stopped=(run(1, 3, 10),)))
    record = follow(record, head(stopped=(run(1, 3, 10),)), following=False)
    assert record.red == pytest.approx(0.3)


def test_a_stretch_kept_across_a_restart_carries_on() -> None:
    record = walk(
        QUIET,
        head(running=(run(1, 0, 10),)),
        head(running=(run(1, 8, 10),)),
        head(running=(run(1, 8, 11),)),
    )
    record = follow(record, head(running=(run(1, 9, 11),)), following=False)
    assert p(record) == pytest.approx(0.8 + 0.2 / 3)


def test_a_stretch_that_ended_while_the_glue_was_down_is_met_as_the_new_one() -> None:
    record = walk(QUIET, head(running=(run(1, 0, 10),)), head(running=(run(1, 7, 10),)))
    record = follow(record, head(running=(run(2, 1, 10),)), following=False)
    assert p(record) == pytest.approx(0.1)
    assert set(record.stretch.steps) == {2}


def test_a_stretch_replaced_while_the_glue_follows_starts_at_zero() -> None:
    record = walk(QUIET, head(running=(run(1, 0, 10),)), head(running=(run(1, 7, 10),)))
    record = follow(record, head(running=(run(2, 1, 10),)), following=True)
    assert p(record) == 0.0
    assert set(record.stretch.steps) == {2}


@pytest.mark.parametrize(
    "each",
    [
        head(),
        head(running=(run(1, 3, 10),)),
        head(running=(run(1, 3, 12),)),
        head(running=(run(2, 1, 4),), stopped=(run(1, 3, 10), job(5))),
        head(stopped=(job(5),), progress=(1, 4)),
    ],
)
@pytest.mark.parametrize("following", [True, False])
def test_reading_the_same_head_again_changes_nothing(each, following: bool) -> None:
    record = walk(QUIET, head(running=(run(1, 0, 10),)), head(running=(run(1, 2, 10),)))
    once = follow(record, each, following=following)
    assert follow(once, each, following=following) == once
    assert follow(once, each, following=not following) == once
