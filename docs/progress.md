# The bar's progress

How long a green or a red bar is ([`board.md`](board.md)). A green bar is read from the project's
head alone. A red bar stands where the bar stood when the red began, which the glue keeps in a
record of each open project from one read of Pilot to the next, on the broker across a restart
([`broker.md`](broker.md)).

## The green bar

The work items that go are those the head lists as running, starting or held, Pilot's own jobs
left out. A work item has published a plan once its steps in all are more than 0.

Where any work item that goes has published a plan, the green bar is the steps done out of the
steps in all, summed over those that have, and at most the whole bar. A run at 2 of 4 beside one
at 3 of 6 shows 5 of 10. A work item with no plan counts for nothing: a run that has just started,
at 1 of 10, beside a run with no plan shows 10 %, whatever ran before.

Where none has, while a work item with no plan or one of Pilot's own jobs goes, the green bar is
the plan's steps done out of its total, nothing where the plan has none.

The green bar is a plain ratio, and the glue keeps nothing of it from one read to the next. It goes
down where a run adds steps, as from 3 of 10 to 3 of 12, and where a run with a plan ends while
another goes on.

## The red bar

The red begins at the read that shows a work item of the project stopped or failed, where the
record holds no red. The glue then takes the same ratio over the work items the head lists as
going and as stopped, Pilot's own jobs left out, that have published a plan; where none has, it
takes the plan's progress.

The red bar stays there while any work item of the project is stopped or failed, however the
others go on, and across a restart. It ends with the last of them, and the next red takes its own
length.

## The records

The glue keeps a record of every open project, paused ones and those past the eighth row
included, so that a red bar holds while its row does not show. A record holds where the project's
red bar stands, none while the bar is not red. A project that is no longer open drops out of the
records.
