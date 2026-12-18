# PilotStatusMatrix

The status matrix glue: a Python (uv) service that reads Pilot, renders an 8 by 8 board and
publishes it over MQTT to the LED displays (pvginkel/LedPanelController). The design is the page
of Pilot's status-matrix project, as the operator changed it there; `docs/change-discipline.md`
says where it lives.

## Repo structure

- `src/pilot_status_matrix/` — the package; `tests/` — its pytest suite.
- `docs/` — the change discipline every change obeys (`change-discipline.md`), the slice test
  and doc plans the dev pipeline runs (`.aiworkflowrc` points it at them), and the glue's design
  as built, a subject to a doc, which `README.md` lists.
- `../PilotStatusMatrixSpecs` — the spec repository, a separate git repository shared by every
  environment of this project: commit there by path (`git commit -- <paths>`), never `git add -A`.

## Working rules

- Build, test and lint through the `kc project` verbs (`setup`, `build`, `test`, `lint`) from the
  repository root; `.kubecoder/project.yaml` holds what each runs.
- Commit straight to `main`, small and often.

## The dev pipeline

Code changes go through the `dev` plugin's slice workflow (`/dev:triage` → `/dev:plan-slice` →
`/dev:run-slice`); the project's half of its contract is `.aiworkflowrc` and
`.kubecoder/project.yaml`. Cards are filed in the YouTrack project `PSM`.
