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
  "<project id>": {
    "stretch": {
      "p": 0.25,
      "anchor": {"p": 0.0, "done": 1, "total": 4},
      "steps": {"<work item seq>": {"done": 1, "total": 4}}
    },
    "red": null
  }
}
```

- `stretch` is the project's stretch, null where none holds: its progress `p` from 0 to 1, the
  `anchor` taken when it began or its total last changed, and the latest `steps` of each of its
  work items by the item's seq.
- `red` is where the project's red bar stands, from 0 to 1, null while the bar is not red.

The glue reads them back strictly: records of another shape stop it at its start, as does a broker
that refuses its subscription to the topic. The shape is a contract with the glue's next version
([`change-discipline.md`](change-discipline.md)).
