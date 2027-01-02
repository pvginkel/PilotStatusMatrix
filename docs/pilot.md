# Reading Pilot

The glue reads Pilot's API as a service user, and only reads it. It follows Pilot's stream of
events, and the stream is what tells it to read: Pilot is read each time the stream opens, at the
start and after every drop, and on a project's event that may change the board, and at no other
time.

## The service user's token

Every read, and the stream, carries a client-credentials token, minted at the token endpoint of
the service user's client (`PILOT_TOKEN_URL`, `PILOT_SERVICE_CLIENT_ID`,
`PILOT_SERVICE_CLIENT_SECRET`). A read mints a new token where the one held is within 30 s of its
expiry. Each opening of the stream mints its own, since the stream checks its token only when it
opens, and the reads after it use that token.

## The reads

| read | calls |
|---|---|
| the project list | `GET /api/projects/projects`: each project's id, its state, and its status |
| a project | `GET /api/projects/projects/<id>`, its head: its members' handles and avatar slots, the first to join first, the plan's progress, its running and its stopped work, each work item's steps; then `GET /api/projects/projects/items?address=<id>&open=true`, its open items |

When the stream opens, the glue reads the list and every open project. On a project's event it
reads the list again, since the event may open, pause or close its project, and then that project
where it is open; an open project it does not yet hold, whose own event may still be on its way, is
read as well. Each read renders the board ([`board.md`](board.md)).

One event reads nothing: a `work_moved` that says what the glue already holds, its work item among
its project's running work with the same steps done and in all. Pilot sends one each time the
current line of a run moves, which the board does not show.

Every answer is checked as it arrives, into what the board reads.

## The stream

The stream is `GET /api/projects/sse/stream`, under a request id of the glue's own,
`pilot-status-matrix-` and a hex string, kept across reopens so that a reopen replaces a stream
Pilot still holds. Its first frame, due within 10 s, is `ready`, which names the heartbeat's
cadence, or `rejected`. After it, `project_changed` and `work_moved` are a project's events, and
a `work_moved` carries its work item's state and steps; the glue passes over every other event.

The stream drops when it is silent for two heartbeats, or its first frame is late, and then opens
again at once. One that ends, fails or does not open opens again after a pause of 1 s, then 2 s,
4 s, and 5 s from then on; an opening resets the pause.

## When Pilot does not answer

Every call has 10 s to answer. A read that Pilot or its sign-in service does not answer, or answers
with a server error, counts as a drop of the stream: the stream opens again after the same pauses,
reset by each event the glue takes, and its opening reads everything.

The glue stops when Pilot refuses its client, since no call is answered until the client's
configuration changes: the token endpoint answers a client error, the API a 401 or a 403, or the
stream opens with `rejected`. It stops as well on any other client error of the API's, and on an
answer it cannot read ([README](../README.md#running)).
