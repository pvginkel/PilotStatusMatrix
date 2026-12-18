# Slice testing strategy

How a slice is proven once its phases are merged. This is the doc `.aiworkflowrc` names as
`test_phase.strategy`: the run loop's test phase is "read this and execute it", and nothing else
names it. Read it top to bottom and do what it says.

## What this phase proves, and what it does not

**The suites here, then the job's build.** This phase runs the suites in this environment, from the
merged working tree, and then pushes. A push to `main` starts a build of the Jenkins job
`PilotStatusMatrix`, at Jenkins's root, from the repo's `Jenkinsfile`: it lints and tests as
`kc project lint` and `test` do, then builds the `pilot-status-matrix` image and pushes it to
`registry:5000`. This phase follows that build until it ends.

**Nothing is deployed from this repo.** The build pins the image nowhere, and the glue's deploy is a
separate piece of work in pvginkel/PilotDeploy, worked from PilotApp's environments
(`.aiworkflowrc`: `deploys = false`).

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

All four must be green before anything is pushed. No gate is known red, so a failure is this
slice's. Read each verb's exit code as it stands, never through a pipe, where `$?` is the pipe's.
Each verb names its full log under `/tmp/kc/project/`; for a red one, that log is the evidence for
the finding.

`build` is the package's wheel, then the image, built by the environment's image builder and pushed
nowhere. `test` is the pytest suite and `lint` is `ruff check` and `ruff format --check`. The test
and the lint are hermetic ([`change-discipline.md`](change-discipline.md)), so a red one is never
the network's fault.

## 2. The live check

There is none, and this step is skipped with that said in the close-out. The glue runs
([README](../README.md#running)), but this environment holds none of its credentials, neither a
client of Pilot's sign-in service nor a login on the broker, so nothing here runs it against the
live systems; it first runs against them in its deploy, from pvginkel/PilotDeploy. The slice that
brings this environment what a live check needs writes this step, by running the check before it
writes it down. How the check touches the live systems is ruled in that slice's plan, per
[`change-discipline.md`](change-discipline.md), "The live systems". Until then, no criterion passes
on a live check.

## 3. Push, and follow the build

Pushing is this phase's job. The driver ff-merges locally and never pushes a code phase, then
checks before the doc phase that every repo in `state.json`'s `bases` reached `origin`. Push each
one, honouring any repo named in `plan.md`'s `## Push holds`.

The push to this repo's `main` starts the `PilotStatusMatrix` job's build. Follow it until it ends,
reading the job through the Jenkins API with this environment's `JENKINS_*` credentials:

```bash
git rev-parse HEAD
job="$JENKINS_URL/job/PilotStatusMatrix"
curl -fsS -g -u "$JENKINS_USER:$JENKINS_TOKEN" \
    "$job/lastBuild/api/json?tree=number,building,result,actions[lastBuiltRevision[SHA1]]"
```

The query answers 404 until the job's first build starts. The build that counts is the one whose
`lastBuiltRevision` entries hold the commit pushed, beside the library's: a push while a build runs
aborts that build and starts its own, so the build followed is the last push's. It has ended when
`building` is false, and its log is `$job/<number>/consoleText`. A `result` other than `SUCCESS`
is a finding, with that log its evidence, and so is a push that starts no build.

The build pins the image nowhere and rolls nothing, so nothing is followed after it. A slice whose
build comes to pin the image into PilotDeploy sets `deploys` in `.aiworkflowrc` to true, and
rewrites this step to follow what the pin rolls.

## 4. Check off `verification.json`

Mark each acceptance criterion with the evidence that settled it: the command run and what it
returned. A criterion that rests on the job's build, such as the job's first build or the image it
pushes, is settled from that build's result and its log, as one the suites exercised is settled from
theirs. A criterion nothing in steps 1–3 exercised has not passed by inspection. It is either an
untested criterion (a finding) or a check this doc is missing.

## Findings

Blocking findings come back as appended phases. Findings below the bar go in the close-out report
for the operator to triage. A check that cannot run at all (no credential, Jenkins, the broker or
Pilot unreachable) is reported as *not verified*, never as passed. The phase may end with a
criterion unproven if it says so. It may not end with one assumed.

## The operator gate

The operator's gate is the close-out report, after the run.
