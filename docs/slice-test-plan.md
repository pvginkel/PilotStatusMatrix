# Slice testing strategy

How a slice is proven once its phases are merged. This is the doc `.aiworkflowrc` names as
`test_phase.strategy`: the run loop's test phase is "read this and execute it", and nothing else
names it. Read it top to bottom and do what it says.

## What this phase proves, and what it does not

**Verification here is local.** Nothing is deployed from this repo. No Jenkins job builds it, and
the glue's deploy is a separate piece of work in pvginkel/PilotDeploy, worked from PilotApp's
environments. So this phase runs the suites in this environment, from the merged working tree, and
then pushes, and a push reaches `origin` and nothing else (`.aiworkflowrc`: `deploys = false`).

There is no `devlock`: with no dev instance, nothing contends.

## 0. Preconditions

The driver has ff-merged every code phase into the base branch. Confirm the tree is clean
(`git status --short`) before starting. A dirty tree here means an earlier phase left something
behind, and that is a finding, not something to tidy away.

Every verb below runs from the repo root, because `kc project` is cwd-bound.

## 1. The suites

```bash
kc project setup
kc project build
kc project test
kc project lint
```

All four must be green. No gate is known red, so a failure is this slice's. Read each verb's exit
code as it stands, never through a pipe, where `$?` is the pipe's. Each verb names its full log
under `/tmp/kc/project/`; for a red one, that log is the evidence for the finding.

`test` is the pytest suite and `lint` is `ruff check` and `ruff format --check`. All are hermetic
([`change-discipline.md`](change-discipline.md)), so a red one is never the network's fault.

## 2. The live check

There is none yet, and this step is skipped with that said in the close-out. The package holds no
runnable service: the slice that writes the glue writes this step too, by running it before it
writes it down. It boots the glue in the `python` sidecar against Pilot's prd, publishes to a topic
of its own rather than the display's, reads the screen back and clears it, and stops the glue by a
pid the sidecar wrote ([`change-discipline.md`](change-discipline.md), "The live systems"). Whether
the broker and a Pilot service user are reachable from this environment is that slice's to settle.
Until it has, no criterion passes on a live check.

## 3. Check off `verification.json`

Mark each acceptance criterion with the evidence that settled it: the command run and what it
returned. A criterion nothing in steps 1–2 exercised has not passed by inspection. It is either an
untested criterion (a finding) or a check this doc is missing.

## 4. Push

Pushing is this phase's job. The driver ff-merges locally and never pushes a code phase, then
checks before the doc phase that every repo in `state.json`'s `bases` reached `origin`. Push each
one, honouring any repo named in `plan.md`'s `## Push holds`.

A push to `main` starts no build and rolls nothing, so there is nothing to follow after it. The
slice that adds this repo's Jenkinsfile and job rewrites this step to follow that job's build, and
sets `deploys` in `.aiworkflowrc` to true if a build comes to pin an image into PilotDeploy.

## Findings

Blocking findings come back as appended phases. Findings below the bar go in the close-out report
for the operator to triage. A check that cannot run at all (no credential, the broker or Pilot
unreachable) is reported as *not verified*, never as passed. The phase may end with a criterion
unproven if it says so. It may not end with one assumed.

## The operator gate

The operator's gate is the close-out report, after the run.
