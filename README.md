# PilotStatusMatrix

The status matrix glue: a Python service that reads Pilot, renders an 8 by 8 board, and publishes it
over MQTT to the LED displays on the operator's desk.

## How it works

The glue follows Pilot's stream of events as a service user, reads what changed, renders the board,
and publishes it, retained, to every display in its list. Its design as built, a subject to a doc:

- [`docs/board.md`](docs/board.md): the board, its rows, its bars, its dots, its first member's pixel and
  the screen.
- [`docs/progress.md`](docs/progress.md): how long a green or a red bar is, and the records the
  glue keeps of each open project.
- [`docs/pilot.md`](docs/pilot.md): reading Pilot, its token, its reads and its stream.
- [`docs/broker.md`](docs/broker.md): the broker, what the glue publishes there, and the records it
  keeps there across a restart.

## Running

```sh
uv run python -m pilot_status_matrix
```

The glue runs on the settings in its environment, listens on no port and logs to stderr.

### Configuration

Required:

| setting | what |
|---|---|
| `PILOT_URL` | Pilot's address |
| `PILOT_TOKEN_URL` | the token endpoint of the service user's client in Pilot's sign-in service |
| `PILOT_SERVICE_CLIENT_ID` | that client's id |
| `PILOT_SERVICE_CLIENT_SECRET` | that client's secret |
| `OPERATOR_HANDLE` | the operator's handle in Pilot: the projects they are a member of come first |
| `DEVICE_IDS` | the displays' device ids, separated by commas; each is a level of its display's topic, so it holds no `/`, `+`, `#` or white space |
| `MQTT_URL` | the broker, `mqtt://` or `mqtts://` (over TLS), then its host and optionally its port, 1883 for `mqtt://` and 8883 for `mqtts://` unless given |
| `MQTT_USERNAME` | the glue's login on the broker |
| `MQTT_PASSWORD` | that login's password |

Optional, the board's colours and its bars' first pixel ([`docs/board.md`](docs/board.md)). A
colour is `#RRGGBB`, then optionally `@` and a brightness from 0 to 1:

| setting | default |
|---|---|
| `COLOUR_RUNNING` | `#2AFF78` |
| `COLOUR_PAUSED` | `#FFFFFF` |
| `COLOUR_STOPPED` | `#FF4747` |
| `COLOUR_NOTHING_SCHEDULED` | `#FFFFFF@0.4` |
| `COLOUR_URGENT` | `#FF7316` |
| `COLOUR_ASK` | `#68ACFF` |
| `FIRST_PIXEL` | `0.4`, the share of its colour's brightness a bar's first pixel starts from, 0 to 1 |

The secrets are `PILOT_SERVICE_CLIENT_SECRET` and `MQTT_PASSWORD`.

### When it stops

The glue checks every setting at its start. Where one is missing or malformed it exits with status
1, naming each such setting on stderr and showing none of the values.

After that, it stops with the error on stderr and a non-zero status when:

- the broker refuses its subscription to its own topic, or the records kept there are not the shape
  it keeps ([`docs/broker.md`](docs/broker.md#the-records-kept));
- Pilot refuses its client, answers another client error, or gives an answer it cannot read
  ([`docs/pilot.md`](docs/pilot.md#when-pilot-does-not-answer)).

It does not stop for a Pilot that does not answer or fails, which it asks again after a pause, nor
for a broker connection that drops, which paho opens again.

### The image

The `Dockerfile` builds the image `pilot-status-matrix`: the glue, run as
`tini -- python -m pilot_status_matrix` by uid 1000. It binds no port and writes no file.

The Jenkins job `PilotStatusMatrix` builds the repository on each push to `main`. It lints and tests
it as `kc project lint` and `test` do, then pushes the image to `registry:5000` as
`pilot-status-matrix:<build number>` and `pilot-status-matrix:latest`. It pins the image nowhere:
the glue's deploy is pvginkel/PilotDeploy's.

## Development

The project uses [uv](https://docs.astral.sh/uv/) and Python 3.13.

```sh
uv sync --locked                 # install the package and its dev dependencies
uv run pytest                    # the tests
uv run ruff check .              # lint
uv run ruff format --check .     # formatting
uv build                         # the package's wheel and sdist, into dist/
```

In its KubeCoder environment, the same commands are the `kc project setup`, `test`, `lint` and
`build` verbs, run from the repository root. `build` builds the image as well, and pushes it
nowhere.
