# The board

Every display shows the same board: eight rows of eight pixels, a row to a project. A row's first
five columns are the project's bar, the sixth and seventh its dots, and the eighth the colour of
its first member. The glue renders it from what it read of Pilot (the project list, and each open
project's head and open items) and from the records it keeps of the open projects
([`progress.md`](progress.md)).

## The rows

A row goes to each open project that is neither paused nor pausing: drafts and finished projects
take none.

The rows follow the app's order: first the projects whose members include the operator, named by
the handle `OPERATOR_HANDLE` sets, then the others, each in the order of Pilot's project list. The
first eight of them show, and no more: nothing scrolls. The rows below the last project stay dark.

## The bar

The bar is green whenever anything goes in the project, and white only while the project strictly
waits. Its colour is the first of these that holds:

| colour | when | length |
|---|---|---|
| red | a work item of the project is stopped or failed, one of Pilot's own jobs included | where the bar stood when the red began, the stopped work items' steps counted with those that go ([`progress.md`](progress.md#the-red-bar)) |
| green | a work item that is not one of Pilot's own jobs runs, starts or is held at the gate, for a slot included, and one of those has published a plan | the steps done out of the steps in all of those that have ([`progress.md`](progress.md#the-green-bar)) |
| green | such a work item goes and none of those has published a plan; or one of Pilot's own jobs, such as a pre-ruling pass or a "Deciding what is next", runs, starts or is held, waiting to run | the plan's steps done out of its total, nothing where the plan has none |
| white | the project waits: a wait on a card or a time is open, or a run halted at the usage limit waits for its nudge (an open work item that the head lists neither as running nor as stopped) | the plan's steps done out of its total, nothing where the plan has none |
| dim white | nothing else holds: the project waits on a person alone | all five pixels |

Between a run's end and the pass Pilot places once it has read the run's documents, seconds as a
rule, no job of Pilot's is on the head yet, and the bar shows what else holds.

Each pixel is a fifth of the bar. A pixel the bar covers whole shows at its colour's brightness,
and the leading pixel at the share of its fifth that the bar covers, so that a run of 30 steps
still moves the bar at each step.

The first pixel's brightness runs from `FIRST_PIXEL`, a share of its colour's (0.4 unless set), up
to the full colour. A green, red or white bar at or near nothing thus still shows its first pixel,
dim in its colour, unless `FIRST_PIXEL` is 0.

## The dots

The two dot columns show the two most recent of the project's open items that take a dot, the
newest in the sixth column; a column with no item left to show stays dark. An item takes a dot
whoever it is for, a person or nobody, when it is not folded, has no work of Pilot's busy with it
and is not awaiting its read; every person's dots look alike. It is then:

- **orange**, when it is urgent, whatever its kind;
- **blue**, when it asks something: a decision, a confirmation, a question, an action, a document,
  a review or an archive question.

An item of another kind takes none unless it is urgent: the opening, a work item, a wait, a notice,
a debrief's notice.

## The first member

The eighth column shows the avatar colour of the project's first member: of its members now, the
one who joined first, as the head lists them. The operator chooses the colour a project shows by
who joins it first. The colour follows the member's avatar slot as the app colours it: slot 1 takes
the first of the six avatar colours ([below](#the-colours)), and slot 7 the first again. A project
with no member leaves the column dark.

## The colours

Each colour of the bar and the dots is a setting of the glue's
([README](../README.md#configuration)). Its default is tuned on the display. The green, the red, the orange and the blue are the app's own hues, each
raised until its strongest channel is full, since the display shows each channel as given; the two
whites are the board's:

| colour | setting | default | the app's |
|---|---|---|---|
| green | `COLOUR_RUNNING` | `#2AFF78` | `#1FBD59` |
| white | `COLOUR_PAUSED` | `#FFFFFF` | |
| red | `COLOUR_STOPPED` | `#FF4747` | `#EF4343` |
| dim white | `COLOUR_NOTHING_SCHEDULED` | `#FFFFFF@0.4` | |
| orange | `COLOUR_URGENT` | `#FF7316` | `#F97015` |
| blue | `COLOUR_ASK` | `#68ACFF` | `#568ED2` |

The avatar colours are the app's by slot, from its light theme the colour of an avatar's initials,
each raised the same way and shown at full brightness. They are the glue's own copy of the app's
palette, and no setting:

| slot | colour | the app's |
|---|---|---|
| 1, 7, … | `#52A0FF` | `#2F5C93` |
| 2, 8, … | `#FF4AA4` | `#8A2859` |
| 3, 9, … | `#7BFFAC` | `#3A7851` |
| 4, 10, … | `#FFAF56` | `#865C2D` |
| 5, 11, … | `#9A60FF` | `#55358D` |
| 6, 12, … | `#6EEBFF` | `#36737D` |

A colour is its red, green and blue, then a brightness from 0 to 1 that scales them on the display,
1 where a setting gives none. The display takes a brightness through its gamma, and scales it
again by the light in the room (pvginkel/LedPanelController's `docs/design.md`), so a dim
brightness shows far dimmer than its share, and dark in a dim room.

## The screen

The board goes to each display's topic ([`broker.md`](broker.md)) as the display's screen
payload:

```json
{"width": 8, "height": 8, "pixels": "…"}
```

`pixels` holds the 64 pixels row by row from the top left, eight hex digits a pixel: red, green,
blue and brightness, each a byte. A lit pixel carries its colour's red, green and blue, and as its
brightness 255 times its colour's brightness times how bright the pixel shows, rounded. A pixel
whose brightness rounds to 0 is dark, `00000000`.
