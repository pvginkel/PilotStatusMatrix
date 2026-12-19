# The bar's progress

How long a green or a red bar is ([`board.md`](board.md)). Both rest on what the glue keeps of
each open project from one read of Pilot to the next: a record holding the project's stretch and
where its red bar stands, kept on the broker across a restart ([`broker.md`](broker.md)).

## The stretch

A green bar shows the progress of the project's stretch once a work item of the stretch has
published its steps; until then it shows the plan's progress ([`board.md`](board.md)). The stretch
starts when a work item that is not one of Pilot's own jobs runs, starts or is held in a project
where none did, and it ends when none does. A stopped or failed one holds it until it is resumed or
closed, so that a resume carries the bar on from where it stood.

The stretch counts the steps of its work items, each by its latest count, so that one that ends
inside the stretch keeps its steps. A run that has published no steps counts 0 of 0.

The glue tells a stretch by its work items. A read whose work items share one with the stretch the
record holds carries that stretch on; a read that shares none begins a new one, which starts:

- at 0, where the glue reads the project on an event of Pilot's stream and holds a record of it:
  it sees the stretch begin;
- at its work items' steps done out of their total, where the glue reads the project as Pilot's
  stream opens, at its start and after each drop, or holds no record of it: it meets the stretch
  under way. A stretch with no steps published starts at 0.

## The progress

The stretch's progress never goes down. Whenever its total of steps changes, the glue takes an
anchor: the progress, the steps done and the total at that read. From there on, the part of the
bar still empty is shared out over the steps that were left at the anchor:

```text
progress = anchor progress + (1 - anchor progress) * (done - anchor done) / (anchor total - anchor done)
```

With no step left at the anchor, the progress holds at the anchor's: a run that has published no
steps holds at 0, and a total shrunk to what is done holds the bar until the total changes again.
The progress never passes the whole bar.

## The red bar

A red bar stands where the bar stood when the red began: the stretch's progress at the read that
shows the stop, or, where no stretch holds because only one of Pilot's own jobs stopped, or none of
the stretch's work items has published its steps, the plan's progress, where its bar stood. It stays there while any work item of the project is
stopped or failed, and the stretch counts on beneath it. A stretch the glue meets under way with
one of its work items already stopped shows red at the stretch's own count.

## The records

The glue keeps a record of every open project, paused ones and those past the eighth row
included, so that a stretch is followed while its row does not show. A project that is no longer
open drops out of the records.
