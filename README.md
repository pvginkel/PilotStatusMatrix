# PilotStatusMatrix

The status matrix glue: a Python service that reads Pilot, renders an 8 by 8 board with one row
per active project, and publishes it over MQTT to the LED displays on the operator's desk.

## Development

The project uses [uv](https://docs.astral.sh/uv/) and Python 3.13.

```sh
uv sync --locked                 # install the package and its dev dependencies
uv run pytest                    # the tests
uv run ruff check .              # lint
uv run ruff format --check .     # formatting
```

In its KubeCoder environment, the same commands are the `kc project setup`, `test` and `lint`
verbs, run from the repository root.
