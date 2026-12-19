# The broker

The glue publishes the board to the displays over MQTT, and keeps its records of the open projects
on the same broker, across a restart.

## The connection

The glue holds one connection over MQTT 5, to `MQTT_URL`, logged in as `MQTT_USERNAME` with
`MQTT_PASSWORD`; an `mqtts://` address connects over TLS. paho-mqtt keeps the connection open and
connects again by itself after a drop. A connection the broker refuses is logged as an error.

## What the glue publishes

| topic | message | published |
|---|---|---|
| `led_panel_controller/<device id>/screen`, for each id in `DEVICE_IDS` | the board's screen payload ([`board.md`](board.md#the-screen)) | the first board after the glue starts, then each board that differs from the last one published |
| `pilot_status_matrix/state` | the records of the open projects ([below](#the-records-kept)) | whenever they differ from the records last kept, those read back at the start included |

Each board published is logged at info, its rows as the payload carries them, from the top, a row
to a word. Every message is published retained, at QoS 1. While the broker is not connected, paho holds the
message and sends it once it is. A publish the broker refuses is logged as an error.

The glue publishes nothing to a display that is not in `DEVICE_IDS`: a display taken off the list
keeps its last board until its topic is cleared by hand.

## The records kept

At its start, before it reads Pilot, the glue reads back the records retained on
`pilot_status_matrix/state`. It waits for the broker to connect, subscribes, takes the message
retained, or none where none has come 2 s after the broker acknowledged the subscription, and
unsubscribes.

The records are a JSON object of each open project's record by the project's id
([`progress.md`](progress.md)):

```json
{
  "<project id>": {"red": 0.25},
  "<another project id>": {"red": null}
}
```

`red` is where the project's red bar stands, from 0 to 1, null while the bar is not red.

The glue reads them back strictly: records of another shape, a record with no `red` among them,
stop it at its start, as does a broker that refuses its subscription to the topic. A key of a
record it does not know is ignored, so records kept in the earlier shape, each with a `stretch`
beside its `red`, are read back with their `red` and the `stretch` left out. They stay retained as
they are until the records next differ. The shape is a contract with the glue's next version
([`change-discipline.md`](change-discipline.md)).
