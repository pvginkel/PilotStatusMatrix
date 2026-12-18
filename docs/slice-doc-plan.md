# Slice documentation plan

Which documentation surfaces a shipped slice brings up to date, and the rules for each. This is the
doc `.aiworkflowrc` names as `doc_phase.plan`: the run loop's doc phase is "read this and execute
it", working from the whole slice's merged diff.

Work the diff, not a checklist. A surface below is owed an update only when the slice's changes
actually reached it.

## The surfaces

### 1. `docs/`

Small topic docs, one subject each: the three the pipeline reads (the change discipline, the
slice testing strategy and this plan), and the glue's design as built, which the README lists. A
slice that changes the design rewrites the doc of its subject, or adds one for a subject that is
new, and keeps the README's list true. The design's source, the page in Pilot's status-matrix
project and the handover it changed ([`change-discipline.md`](change-discipline.md)), is an input,
not documentation, and a doc here never points a reader back at it for how something works.

A slice that changes what the three pipeline docs describe updates them: a live check that now
exists, a Jenkins job that now builds the repo, a push that now deploys. The last of those changes
`.aiworkflowrc` as well.

### 2. `README.md`

What the glue is, the list of its design docs, how to run it with the configuration it reads, its
image and the job that builds it, and how to develop it: uv, Python 3.13, the commands. A slice
that changes any of these keeps it true.

### 3. `CLAUDE.md`

Loaded every turn by every agent the pipeline spawns, so it stays at about one screen and states
each fact once. A slice rarely touches it. When a new standing rule belongs there, something else
moves out to a `docs/` topic doc so that the file does not grow. Nothing the pipeline reads by
machine goes in it; that is `.aiworkflowrc`'s job.

### 4. Consumers in other repos

This phase edits no other repository. A slice whose change another repo has to follow names it in
the close-out, so that the operator can file the change against its owner:

- **pvginkel/LedPanelController**, the display firmware: a change to the screen payload.
- **pvginkel/PilotDeploy**, the deploy: a new or renamed setting, secret or port, a changed image.
- **pvginkel/PilotApp**, Pilot: a field the glue needs that the API does not offer.

## What "up to date" means here

**State the design as it is**, as implemented, not as the slice planned it. Where the
implementation diverged from the plan, the doc describes what shipped. No changelog entries, no
"as of slice NNN", no tombstones for superseded conventions: rewrite the doc instead, per
[`change-discipline.md`](change-discipline.md).

**Ground every claim in the shipped source.** A doc sentence that cannot be checked against the
merged tree does not go in.

## Gates

```bash
kc project build      # unchanged and green: the doc phase must not have moved code
kc project lint       # ruff format --check reads the Markdown too
```

Check that relative links resolve. Then commit. If the slice's own folder in
`../PilotStatusMatrixSpecs` needs anything, commit there separately: it is a separate git repo.

## When there is little to do

A slice that changed no design, no convention and no reader-facing surface owes nothing here, and
saying so plainly is the correct outcome. Do not invent doc work to fill the phase.
