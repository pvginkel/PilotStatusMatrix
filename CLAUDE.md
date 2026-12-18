# PilotStatusMatrix

The status matrix glue: a Python (uv) service that reads Pilot, renders an 8 by 8 board with one
row per active project, and publishes it over MQTT to the LED displays
(pvginkel/LedPanelController). The design is Pilot's status-matrix project's, in
pvginkel/PilotAppSpecs `handovers/status-matrix_2026-12-13.md`.

## Repo structure

- `src/pilot_status_matrix/` — the package; `tests/` — its pytest suite.
- `docs/` — the change discipline every change obeys (`change-discipline.md`) and the slice test
  and doc plans the dev pipeline runs; `.aiworkflowrc` points the pipeline at them.
- `../PilotStatusMatrixSpecs` — the spec repository, a separate git repository shared by every
  environment of this project: commit there by path (`git commit -- <paths>`), never `git add -A`.

## Working rules

- Build, test and lint through the `kc project` verbs (`setup`, `build`, `test`, `lint`) from the
  repository root; `.kubecoder/project.yaml` holds what each runs.
- Commit straight to `main`, small and often.
