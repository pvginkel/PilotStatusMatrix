# Change discipline

The rules every code change in this repo obeys. This is the doc `.aiworkflowrc` names as
`design_philosophy`: it is handed to every `code-writer`, `code-reviewer`, `plan-writer` and
`plan-reviewer` the pipeline dispatches, and it is what a reviewer cites when sending work back.

The glue's design is not here. Its source is the design page as the operator changed it in
Pilot's status-matrix project (https://pilot.ginbov.nl/projects/status-matrix/): the project's
handbook and its project document's "The glue's asks". The page the operator changed is
pvginkel/PilotAppSpecs `handovers/status-matrix_2026-12-13.md`, and where the two differ, the
operator's change holds. The design is ruled. A question the page leaves open goes to the
operator; it is not settled in code, nor in a plan. As slices build the glue, the design as built
lands in `docs/` topic docs ([`slice-doc-plan.md`](slice-doc-plan.md)).

## The board's logic is the glue's, and only the glue's

Three pieces share the work, and each keeps to its own. The display (pvginkel/LedPanelController)
knows nothing of Pilot: it shows whatever screen is published to it. Pilot draws no board: its
side is the API every client reads. Everything between them belongs here. A change that puts
Pilot's meaning into the display, or asks Pilot to compute a piece of the board, is the wrong
change, however convenient.

What this repo needs from Pilot's API it asks of PilotApp, through PilotApp's own triage: the
operator files the card.

## What it writes to the broker is a contract

Two things the glue writes to the broker are read by something other than the code that wrote
them:

- **The screen payload.** Its shape, `{"width": 8, "height": 8, "pixels": "…"}` with eight hex
  digits per pixel (red, green, blue, brightness), is what the display firmware parses. A change to
  it is a change in another repo first, and a slice that needs one says so in its close-out.
- **Whatever the glue keeps retained**, the records of its open projects
  ([`broker.md`](broker.md#the-records-kept)). The next version reads it back, so a slice that
  changes its shape says in its plan what the first start after the deploy does with the old one.

Behind those, internal interfaces change cleanly: one repo, one service, no other consumers.
Change the code and fix the callers, with no shim, adapter or compatibility parameter.

## No tombstones

Delete replaced code completely: no "moved to X" comments, forwarding stubs, deprecated aliases,
commented-out blocks or helpers kept in case they come back. The same holds for prose: when a
convention changes, rewrite the doc rather than appending a note that the old rule no longer
holds. Git history records what used to be true.

## Validate at the boundary, nowhere else

What crosses into the glue, from Pilot, from the broker and from its configuration, is checked
where it arrives; a value checked there is not checked again further in.
No `try`/`except` that swallows an error, no silent fallback, no retry or cache without an
observed failure to point at, and no guard for a condition the types already rule out.

## Testability is critical

Every change ships with a test. A feature without one is incomplete, and "verified by hand" is no
substitute: the point of a test is that it runs again next time.

The board's logic is pure logic, and it is tested as such, with no I/O. `kc project test` is
hermetic. It reaches neither Pilot nor the broker, needs no credentials, and is green from any
environment. A check against the live systems belongs to the test phase
([`slice-test-plan.md`](slice-test-plan.md)), not to the suite.

## The live systems

The glue reads Pilot's prd instance, `https://pilot.ginbov.nl`, and publishes to the displays over
MQTT. Neither has a dev instance.

- **Pilot is only read.** The glue and every check of it only read Pilot, never write: Pilot's prd
  is the operator's real work.
- **The rest is ruled per slice.** A check that would publish to a display's topic, or needs a
  credential this environment does not have, is the operator's to rule in that slice's plan.
