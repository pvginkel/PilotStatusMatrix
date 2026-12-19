import pytest
from factories import head, job, run

from pilot_status_matrix.progress import Record, follow, progress

# A project the glue has read before, not red.
QUIET = Record(red=None)


def walk(record: Record | None, *heads) -> Record:
    for each in heads:
        record = follow(record, each)
    return record


# The progress


def test_a_run_with_a_plan_beside_one_with_none_counts_alone() -> None:
    assert progress((run(1), run(2, 1, 10))) == pytest.approx(0.1)


def test_runs_with_plans_count_together() -> None:
    assert progress((run(1, 2, 4), run(2, 3, 6))) == pytest.approx(0.5)


def test_a_run_that_adds_steps_takes_the_progress_down() -> None:
    assert progress((run(1, 3, 10),)) == pytest.approx(0.3)
    assert progress((run(1, 3, 12),)) == pytest.approx(0.25)


def test_a_run_with_a_plan_that_ends_while_another_goes_on_takes_its_steps_with_it() -> None:
    assert progress((run(1, 10, 10), run(2, 1, 10))) == pytest.approx(0.55)
    assert progress((run(2, 1, 10),)) == pytest.approx(0.1)


def test_pilots_own_jobs_count_for_nothing() -> None:
    assert progress((run(1, 2, 4), job(2))) == pytest.approx(0.5)
    assert progress((job(2),)) is None


@pytest.mark.parametrize("works", [(), (run(1),), (run(1), run(2), job(3))], ids=["none", "no plan", "no plans"])
def test_no_progress_where_no_work_item_has_published_a_plan(works) -> None:
    assert progress(works) is None


def test_the_progress_is_at_most_the_whole_bar() -> None:
    assert progress((run(1, 12, 10),)) == 1.0


# The red bar


@pytest.mark.parametrize("record", [None, QUIET], ids=["no record", "a record"])
def test_a_red_begins_where_the_bar_stood_over_the_runs_that_go_and_those_stopped(record: Record | None) -> None:
    each = head(running=(run(2, 3, 10), run(3)), stopped=(run(1, 1, 10), job(4)), progress=(9, 10))
    assert follow(record, each).red == pytest.approx(0.2)


def test_a_stopped_job_beside_a_run_turns_red_where_the_run_stood() -> None:
    assert follow(QUIET, head(running=(run(1, 5, 10),), stopped=(job(9),), progress=(2, 10))).red == pytest.approx(0.5)


@pytest.mark.parametrize(
    "each",
    [
        head(stopped=(job(3),), progress=(3, 10)),
        head(stopped=(run(1),), progress=(3, 10)),
        head(running=(run(2),), stopped=(job(1),), progress=(3, 10)),
    ],
    ids=["a job of Pilot's", "a run with no plan", "a job of Pilot's beside a run with no plan"],
)
def test_a_red_where_no_work_item_has_published_a_plan_begins_where_the_plan_stood(each) -> None:
    assert follow(QUIET, each).red == pytest.approx(0.3)


def test_a_red_bar_stays_where_it_stood_while_the_others_go_on() -> None:
    record = walk(
        QUIET,
        head(running=(run(1, 3, 10), run(2, 3, 10))),
        head(running=(run(2, 3, 10),), stopped=(run(1, 3, 10),)),
    )
    assert record.red == pytest.approx(0.3)

    record = walk(
        record,
        head(running=(run(2, 9, 10), run(3, 1, 4)), stopped=(run(1, 3, 10),), progress=(8, 10)),
        head(running=(run(2, 10, 10),), stopped=(run(1, 3, 10), job(5))),
        head(stopped=(job(5),)),
    )
    assert record.red == pytest.approx(0.3)


def test_a_red_ends_with_the_last_stopped_item_and_the_next_takes_its_own_length() -> None:
    record = walk(
        QUIET,
        head(running=(run(1, 3, 10),), stopped=(job(9), job(10))),
        head(running=(run(1, 5, 10),), stopped=(job(10),)),
    )
    assert record.red == pytest.approx(0.3)

    record = follow(record, head(running=(run(1, 8, 10),)))
    assert record.red is None
    record = follow(record, head(running=(run(1, 8, 10),), stopped=(job(9),)))
    assert record.red == pytest.approx(0.8)


def test_a_red_bar_kept_across_a_restart_holds() -> None:
    record = follow(Record(red=0.3), head(running=(run(2, 9, 10),), stopped=(run(1, 3, 10),)))
    assert record.red == pytest.approx(0.3)


@pytest.mark.parametrize(
    "each",
    [
        head(),
        head(running=(run(1, 3, 10),)),
        head(running=(run(2, 1, 4),), stopped=(run(1, 3, 10), job(5))),
        head(stopped=(job(5),), progress=(1, 4)),
    ],
)
@pytest.mark.parametrize("record", [None, QUIET, Record(red=0.6)], ids=["no record", "not red", "red"])
def test_reading_the_same_head_again_changes_nothing(each, record: Record | None) -> None:
    once = follow(record, each)
    assert follow(once, each) == once
