import asyncio
import logging

import pytest
from fake_broker import CONNECTION, FakeMqtt

from pilot_status_matrix.broker import Broker, Connection, SubscriptionRefused

pytestmark = pytest.mark.anyio

TOPIC = "pilot_status_matrix/state"


def broker(mqtt: FakeMqtt, connection: Connection = CONNECTION) -> Broker:
    return Broker(connection, client=mqtt, retained_seconds=0.01)


async def read(the_broker: Broker, topic: str = TOPIC) -> bytes | None:
    async with asyncio.timeout(5):
        return await the_broker.retained(topic)


async def test_it_connects_to_the_broker_with_the_glues_login() -> None:
    mqtt = FakeMqtt()
    async with broker(mqtt):
        assert mqtt.address == ("broker.test", 1883)
        assert mqtt.login == ("pilot-status-matrix", "the-password")
        assert not mqtt.tls
        assert mqtt.running
    assert not mqtt.running
    assert not mqtt.connected


async def test_it_takes_tls_where_the_connection_asks_for_it() -> None:
    mqtt = FakeMqtt()
    async with broker(mqtt, Connection("broker.test", 8883, True, "user", "password")):
        assert mqtt.address == ("broker.test", 8883)
        assert mqtt.tls


def test_the_password_stays_out_of_the_connections_repr() -> None:
    assert "the-password" not in repr(CONNECTION)


@pytest.mark.parametrize("retained_first", [False, True])
async def test_it_reads_the_message_retained_on_a_topic_once(retained_first: bool) -> None:
    mqtt = FakeMqtt(retained_first=retained_first)
    mqtt.retained[TOPIC] = b'{"kept": true}'
    async with broker(mqtt) as the_broker:
        assert await read(the_broker) == b'{"kept": true}'
    assert mqtt.subscribed == [TOPIC]
    assert mqtt.unsubscribed == [TOPIC]


async def test_a_topic_with_nothing_retained_reads_as_none() -> None:
    mqtt = FakeMqtt()
    mqtt.retained["led_panel_controller/0x1/screen"] = b"another topic's"
    async with broker(mqtt) as the_broker:
        assert await read(the_broker) is None
    assert mqtt.unsubscribed == [TOPIC]


async def test_it_reads_once_the_broker_is_connected() -> None:
    mqtt = FakeMqtt(connects=False)
    mqtt.retained[TOPIC] = b"kept"
    async with broker(mqtt) as the_broker:
        reading = asyncio.create_task(read(the_broker))
        await asyncio.sleep(0.05)
        assert not reading.done()
        assert mqtt.subscribed == []
        mqtt.connect()
        assert await reading == b"kept"


async def test_a_connection_the_broker_refuses_is_logged_and_the_read_waits_for_one_it_takes(
    caplog: pytest.LogCaptureFixture,
) -> None:
    mqtt = FakeMqtt(connects=False)
    mqtt.retained[TOPIC] = b"kept"
    async with broker(mqtt) as the_broker:
        reading = asyncio.create_task(read(the_broker))
        with caplog.at_level(logging.ERROR):
            mqtt.connect("Bad user name or password")
            await asyncio.sleep(0.05)
        assert "The broker refused the glue's connection: Bad user name or password" in caplog.text
        assert mqtt.subscribed == []
        mqtt.connect()
        assert await reading == b"kept"


async def test_a_read_while_the_connection_is_down_waits_for_it_to_come_back() -> None:
    mqtt = FakeMqtt()
    mqtt.retained[TOPIC] = b"kept"
    async with broker(mqtt) as the_broker:
        await asyncio.sleep(0)
        mqtt.drop()
        await asyncio.sleep(0)
        reading = asyncio.create_task(read(the_broker))
        await asyncio.sleep(0.05)
        assert mqtt.subscribed == []
        mqtt.connect()
        assert await reading == b"kept"


async def test_a_read_the_connection_drops_under_subscribes_again_once_it_is_back() -> None:
    mqtt = FakeMqtt()
    mqtt.retained[TOPIC] = b"kept"
    async with broker(mqtt) as the_broker:
        await asyncio.sleep(0)
        mqtt.deaf = True
        reading = asyncio.create_task(read(the_broker))
        await asyncio.sleep(0.05)
        mqtt.drop()
        mqtt.deaf = False
        mqtt.connect()
        assert await reading == b"kept"
    assert mqtt.subscribed == [TOPIC, TOPIC]


async def test_it_publishes_retained_at_qos_1() -> None:
    mqtt = FakeMqtt()
    async with broker(mqtt) as the_broker:
        the_broker.publish("led_panel_controller/0x1/screen", '{"width": 8}')
        the_broker.publish(TOPIC, b"{}")
    assert mqtt.published == [
        ("led_panel_controller/0x1/screen", b'{"width": 8}', 1, True),
        (TOPIC, b"{}", 1, True),
    ]


async def test_a_subscription_the_broker_refuses_fails_the_read() -> None:
    mqtt = FakeMqtt()
    mqtt.denied.add(TOPIC)
    async with broker(mqtt) as the_broker:
        with pytest.raises(SubscriptionRefused, match=f"subscription to {TOPIC}: Not authorized"):
            await read(the_broker)


async def test_a_publish_the_broker_refuses_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    mqtt = FakeMqtt()
    mqtt.denied.add("led_panel_controller/0x1/screen")
    async with broker(mqtt) as the_broker:
        with caplog.at_level(logging.INFO):
            the_broker.publish(TOPIC, b"{}")
            assert "refused" not in caplog.text
            the_broker.publish("led_panel_controller/0x1/screen", "{}")
    assert "The broker refused a publish of the glue's: Not authorized" in caplog.text
