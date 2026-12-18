# Change discipline

The rules every code change in this repo obeys. This is the doc `.aiworkflowrc` names as
`design_philosophy`: it is handed to every `code-writer`, `code-reviewer`, `plan-writer` and
`plan-reviewer` the pipeline dispatches, and it is what a reviewer cites when sending work back.

The glue's design is not here. It starts from Pilot's handover, pvginkel/PilotAppSpecs
`handovers/status-matrix_2026-12-13.md`: its "What the operator ruled" section is binding, and a
question it leaves open is the operator's to rule, never a plan's or an implementation's to
assume. As slices build the glue, the design as built lands in `docs/` topic docs
([`slice-doc-plan.md`](slice-doc-plan.md)).

## The board's logic is the glue's, and only the glue's

Three pieces share the work, and each keeps to its own. The display (pvginkel/LedPanelController)
knows nothing of Pilot: it shows whatever screen is published to it. Pilot draws no board: its
side is the API every client reads. Everything between them belongs here: which project holds which
row, the bar's colour and length, the dots, the colours. A change that puts Pilot's meaning into
the display, or asks Pilot to compute a piece of the board, is the wrong change, however
convenient.

What this repo needs from Pilot's API it asks of PilotApp, through PilotApp's own triage: the
operator files the card. A gap in the API is never worked around here by reading something the
API does not offer for the purpose.

## The topics are contracts

The glue publishes to MQTT, and two things on the broker outlive the process that wrote them:

- **The screen topic.** Its payload, `{"width": 8, "height": 8, "pixels": "…"}` with eight hex
  digits per pixel (red, green, blue, brightness), is what the display firmware parses. A change to
  it is a change in another repo first, and a slice that needs one says so in its close-out.
- **The glue's own state topic.** The rows and each project's stretch, its progress and its
  anchor, kept retained so that they survive a restart. A version of the glue starts by reading what
  the previous one retained. A slice that changes the state's shape says in its plan what the first
  start after the deploy does with the old one.

Behind those, internal interfaces change cleanly: one repo, one service, no other consumers.
Change the code and fix the callers, with no shim, adapter or compatibility parameter.

## No tombstones

Delete replaced code completely: no "moved to X" comments, forwarding stubs, deprecated aliases,
commented-out blocks or helpers kept in case they come back. The same holds for prose: when a
convention changes, rewrite the doc rather than appending a note that the old rule no longer
holds. Git history records what used to be true.

## Validate at the boundary, nowhere else

What crosses into the glue is Pilot's API and stream, the state it reads back from the broker, and
its configuration at start. Those are checked where they arrive; a value checked there is not
checked again further in. No `try`/`except` that swallows an error, no silent fallback, no retry or
cache without an observed failure to point at, and no guard for a condition the types already rule
out.

Two failures are expected, and the design answers them, not a defensive layer: the stream drops,
after which the glue reads everything again, and the broker connection drops, which paho-mqtt's
persistent connection reconnects by itself.

## Testability is critical

Every change ships with a test. A feature without one is incomplete, and "verified by hand" is no
substitute: the point of a test is that it runs again next time.

The board is pure logic (the bar's rule that never goes down, the rows that never move, the dots),
and it is tested as such: from a project's head and its items to the pixels, with no I/O. `kc
project test` is hermetic. It reaches neither Pilot nor the broker, needs no credentials, and is
green from any environment. A check against the live systems belongs to the test phase
([`slice-test-plan.md`](slice-test-plan.md)), not to the suite.

## The live systems

There is no dev instance of either. The glue reads Pilot's prd instance, `https://pilot.ginbov.nl`,
and publishes to the broker Home Assistant uses.

- **Pilot is only read.** The glue and every check of it use the API's reads and the SSE stream,
  never a write: Pilot's prd is the operator's real work.
- **The display's screen topic is the operator's desk.** A retained message stays there until the
  next one replaces it. A check publishes to a topic of its own, never the display's, and clears it
  afterwards with an empty retained message.
- **Credentials belong to the glue's deploy.** Its Pilot service user and its broker login are set
  up for it in PilotDeploy's prd. A check that lacks one reports *not verified*; it never borrows
  another service's.
