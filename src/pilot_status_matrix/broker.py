"""The MQTT broker the displays read: one connection over MQTT 5, which paho keeps open and opens again
by itself, as IoT Support's backend keeps its own.

paho calls back from its network thread; each callback is handed to the event loop, which alone
holds the connection's state.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any, Self

from paho.mqtt.client import Client, MQTTMessage
from paho.mqtt.enums import CallbackAPIVersion, MQTTProtocolVersion
from paho.mqtt.reasoncodes import ReasonCode

logger = logging.getLogger(__name__)

RETAINED_SECONDS = 2.0
"""How long the message retained on a topic may take after the broker acknowledges the subscription
to it: the broker sends it with its acknowledgement, so none by then means none is retained."""


class SubscriptionRefused(Exception):
    """The broker refused a subscription of the glue's: its login may not read the topic."""


@dataclass(frozen=True)
class Connection:
    """The broker's address and the glue's login on it."""

    host: str
    port: int
    tls: bool
    username: str
    password: str = field(repr=False)


@dataclass(frozen=True)
class _Reading:
    topic: str
    message: asyncio.Future[bytes | None]


class Broker:
    """The broker as the glue uses it: it reads a retained message once, and publishes retained."""

    def __init__(
        self,
        connection: Connection,
        *,
        client: Client | None = None,
        retained_seconds: float = RETAINED_SECONDS,
    ) -> None:
        """``client`` answers in place of paho's, and ``retained_seconds`` stands in for
        ``RETAINED_SECONDS``, in the suite."""
        self._client = client or Client(CallbackAPIVersion.VERSION2, protocol=MQTTProtocolVersion.MQTTv5)
        self._client.username_pw_set(connection.username, connection.password)
        if connection.tls:
            self._client.tls_set()
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_subscribe = self._on_subscribe
        self._client.on_message = self._on_message
        self._client.on_publish = self._on_publish
        self._address = (connection.host, connection.port)
        self._retained_seconds = retained_seconds
        self._connected = False
        self._reading: _Reading | None = None

    async def __aenter__(self) -> Self:
        self._loop = asyncio.get_running_loop()
        logger.info("Connecting to the broker at %s:%d", *self._address)
        self._client.connect_async(*self._address)
        self._client.loop_start()
        return self

    async def __aexit__(self, *_: object) -> None:
        self._client.disconnect()
        self._client.loop_stop()

    async def retained(self, topic: str) -> bytes | None:
        """The message retained on ``topic``, none where none is, read once the broker is connected.

        Raises:
            SubscriptionRefused: the broker refused the subscription to ``topic``.
        """
        reading = _Reading(topic, self._loop.create_future())
        self._reading = reading
        if self._connected:
            self._client.subscribe(topic, qos=1)
        message = await reading.message
        self._reading = None
        self._client.unsubscribe(topic)
        return message

    def publish(self, topic: str, payload: str | bytes) -> None:
        """Publish ``payload`` on ``topic``, retained. While the broker is not connected, paho holds it
        and sends it once it is; one the broker refuses is logged."""
        self._client.publish(topic, payload, qos=1, retain=True)

    def _on_connect(self, _client: Client, _userdata: Any, _flags: Any, reason: ReasonCode, _properties: Any) -> None:
        self._loop.call_soon_threadsafe(self._connect, reason)

    def _on_disconnect(
        self, _client: Client, _userdata: Any, _flags: Any, reason: ReasonCode, _properties: Any
    ) -> None:
        self._loop.call_soon_threadsafe(self._disconnect, reason)

    def _on_subscribe(
        self, _client: Client, _userdata: Any, _mid: int, reasons: list[ReasonCode], _properties: Any
    ) -> None:
        self._loop.call_soon_threadsafe(self._subscribed, reasons[0])

    def _on_publish(self, _client: Client, _userdata: Any, _mid: int, reason: ReasonCode, _properties: Any) -> None:
        if reason.is_failure:
            logger.error("The broker refused a publish of the glue's: %s", reason)

    def _on_message(self, _client: Client, _userdata: Any, message: MQTTMessage) -> None:
        self._loop.call_soon_threadsafe(self._received, message.payload)

    def _connect(self, reason: ReasonCode) -> None:
        if reason.is_failure:
            logger.error("The broker refused the glue's connection: %s", reason)
            return
        logger.info("Connected to the broker")
        self._connected = True
        if self._reading is not None:
            self._client.subscribe(self._reading.topic, qos=1)

    def _disconnect(self, reason: ReasonCode) -> None:
        logger.warning("Disconnected from the broker (%s); paho connects again", reason)
        self._connected = False

    def _subscribed(self, reason: ReasonCode) -> None:
        if self._reading is None:
            return
        if reason.is_failure:
            refused = SubscriptionRefused(f"The broker refused the subscription to {self._reading.topic}: {reason}")
            self._reading.message.set_exception(refused)
        else:
            self._loop.call_later(self._retained_seconds, _settle, self._reading, None)

    def _received(self, payload: bytes) -> None:
        if self._reading is not None:
            _settle(self._reading, payload)


def _settle(reading: _Reading, message: bytes | None) -> None:
    """The reading's answer, unless it has one: the message retained and the end of the wait for it
    race."""
    if not reading.message.done():
        reading.message.set_result(message)
