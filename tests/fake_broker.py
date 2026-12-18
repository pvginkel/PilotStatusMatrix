"""The broker as paho's client reaches it, in place of the network: what it retains by topic, and
every publish, subscription and connection it was asked."""

from typing import Any

from paho.mqtt.client import ConnectFlags, DisconnectFlags, MQTTMessage
from paho.mqtt.enums import MQTTErrorCode
from paho.mqtt.packettypes import PacketTypes
from paho.mqtt.reasoncodes import ReasonCode

from pilot_status_matrix.broker import Connection

CONNECTION = Connection(
    host="broker.test", port=1883, tls=False, username="pilot-status-matrix", password="the-password"
)


class FakeMqtt:
    """A paho client and the broker behind it. It connects when its loop starts, unless ``connects``
    is false, and then at ``connect()``. A subscription is acknowledged, with what is retained on its
    topic sent after the acknowledgement, or before it where ``retained_first``; while ``deaf``, one
    is neither acknowledged nor answered, as one the connection drops under. A topic in ``denied``,
    which the glue's login may not use, has its subscriptions and publishes refused. paho's callbacks
    are called at once, from the caller's thread."""

    def __init__(self, *, connects: bool = True, retained_first: bool = False) -> None:
        self.retained: dict[str, bytes] = {}
        self.published: list[tuple[str, bytes, int, bool]] = []  # topic, payload, QoS, retained
        self.subscribed: list[str] = []
        self.unsubscribed: list[str] = []
        self.login: tuple[str, str] | None = None
        self.tls = False
        self.address: tuple[str, int] | None = None
        self.running = False
        self.connects = connects
        self.retained_first = retained_first
        self.deaf = False
        self.denied: set[str] = set()
        self.connected = False
        self.on_connect: Any = None
        self.on_disconnect: Any = None
        self.on_subscribe: Any = None
        self.on_message: Any = None
        self.on_publish: Any = None

    def screens(self) -> dict[str, list[bytes]]:
        """What each display's topic was sent, in turn."""
        sent: dict[str, list[bytes]] = {}
        for topic, payload, _, _ in self.published:
            if topic.startswith("led_panel_controller/"):
                sent.setdefault(topic, []).append(payload)
        return sent

    def username_pw_set(self, username: str, password: str) -> None:
        self.login = (username, password)

    def tls_set(self) -> None:
        self.tls = True

    def connect_async(self, host: str, port: int) -> None:
        self.address = (host, port)

    def loop_start(self) -> None:
        self.running = True
        if self.connects:
            self.connect()

    def loop_stop(self) -> None:
        self.running = False

    def connect(self, reason: str = "Success") -> None:
        """The broker's acknowledgement of the connection, ``reason`` its reason code."""
        self.connected = reason == "Success"
        self.on_connect(self, None, ConnectFlags(False), ReasonCode(PacketTypes.CONNACK, reason), None)

    def drop(self) -> None:
        self.connected = False
        self.on_disconnect(
            self, None, DisconnectFlags(False), ReasonCode(PacketTypes.DISCONNECT, "Unspecified error"), None
        )

    def disconnect(self) -> None:
        self.connected = False
        self.on_disconnect(
            self, None, DisconnectFlags(False), ReasonCode(PacketTypes.DISCONNECT, "Normal disconnection"), None
        )

    def subscribe(self, topic: str, qos: int) -> tuple[MQTTErrorCode, int]:
        assert self.connected, "subscribed while the broker is not connected"
        self.subscribed.append(topic)
        if self.deaf:
            return MQTTErrorCode.MQTT_ERR_SUCCESS, 1
        if topic in self.denied:
            self.on_subscribe(self, None, 1, [ReasonCode(PacketTypes.SUBACK, "Not authorized")], None)
            return MQTTErrorCode.MQTT_ERR_SUCCESS, 1
        message = self.retained.get(topic)
        if message is not None and self.retained_first:
            self._send(topic, message)
        self.on_subscribe(self, None, 1, [ReasonCode(PacketTypes.SUBACK, "Granted QoS 1")], None)
        if message is not None and not self.retained_first:
            self._send(topic, message)
        return MQTTErrorCode.MQTT_ERR_SUCCESS, 1

    def unsubscribe(self, topic: str) -> tuple[MQTTErrorCode, int]:
        self.unsubscribed.append(topic)
        return MQTTErrorCode.MQTT_ERR_SUCCESS, 2

    def publish(self, topic: str, payload: str | bytes, qos: int, retain: bool) -> None:
        payload = payload.encode() if isinstance(payload, str) else payload
        self.published.append((topic, payload, qos, retain))
        if topic in self.denied:
            self.on_publish(self, None, 3, ReasonCode(PacketTypes.PUBACK, "Not authorized"), None)
            return
        if retain:
            self.retained[topic] = payload
        self.on_publish(self, None, 3, ReasonCode(PacketTypes.PUBACK, "Success"), None)

    def _send(self, topic: str, payload: bytes) -> None:
        message = MQTTMessage(topic=topic.encode())
        message.payload = payload
        message.retain = True
        self.on_message(self, None, message)
