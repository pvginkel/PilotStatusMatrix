import pytest
from pydantic import ValidationError

from pilot_status_matrix import __main__, config
from pilot_status_matrix.board import Colour, Palette
from pilot_status_matrix.broker import Connection
from pilot_status_matrix.pilot import ServiceClient

ENVIRONMENT = {
    "PILOT_URL": "https://pilot.ginbov.nl",
    "PILOT_TOKEN_URL": "https://auth.test/realms/pilot/protocol/openid-connect/token",
    "PILOT_SERVICE_CLIENT_ID": "pilot-status-matrix",
    "PILOT_SERVICE_CLIENT_SECRET": "the-client-secret",
    "OPERATOR_HANDLE": "pvginkel",
    "DEVICE_IDS": "0xa4cf12aa0001, 0xa4cf12aa0002",
    "MQTT_URL": "mqtt://mosquitto.mosquitto-prd.svc.cluster.local",
    "MQTT_USERNAME": "pilot-status-matrix",
    "MQTT_PASSWORD": "the-broker-password",
    "PATH": "/usr/bin",
}

REQUIRED = [name for name in ENVIRONMENT if name != "PATH"]


def without(*names: str, **settings: str) -> dict[str, str]:
    return {name: value for name, value in ENVIRONMENT.items() if name not in names} | settings


def refusal(environ: dict[str, str]) -> str:
    with pytest.raises(ValidationError) as refused:
        config.read(environ)
    return str(refused.value)


def test_it_reads_pilot_the_operator_the_displays_and_the_broker() -> None:
    settings = config.read(ENVIRONMENT)
    assert settings == config.Settings(
        pilot_url="https://pilot.ginbov.nl/",
        client=ServiceClient(
            "https://auth.test/realms/pilot/protocol/openid-connect/token", "pilot-status-matrix", "the-client-secret"
        ),
        broker=Connection(
            host="mosquitto.mosquitto-prd.svc.cluster.local",
            port=1883,
            tls=False,
            username="pilot-status-matrix",
            password="the-broker-password",
        ),
        handle="pvginkel",
        devices=("0xa4cf12aa0001", "0xa4cf12aa0002"),
        palette=Palette(),
    )


def test_the_colours_start_from_the_apps_own() -> None:
    palette = config.read(ENVIRONMENT).palette
    assert palette.running == Colour(0x1F, 0xBD, 0x59)
    assert palette.paused == Colour(0xFF, 0xFF, 0xFF)
    assert palette.stopped == Colour(0xEF, 0x43, 0x43)
    assert palette.nothing_scheduled == Colour(0xFF, 0xFF, 0xFF, 0.2)
    assert palette.urgent == Colour(0xF9, 0x70, 0x15)
    assert palette.ask == Colour(0x56, 0x8E, 0xD2)
    assert palette.first_pixel == 0.2


def test_each_colour_and_the_first_pixel_are_set_by_the_configuration() -> None:
    settings = config.read(
        ENVIRONMENT
        | {
            "COLOUR_RUNNING": "#00ff00",
            "COLOUR_PAUSED": "#EEEEEE@0.8",
            "COLOUR_STOPPED": "#FF0000@1",
            "COLOUR_NOTHING_SCHEDULED": "#FFFFFF@0.1",
            "COLOUR_URGENT": "#FF8000@0.5",
            "COLOUR_ASK": "#0000FF@0",
            "FIRST_PIXEL": "0.35",
        }
    )
    assert settings.palette == Palette(
        running=Colour(0x00, 0xFF, 0x00),
        paused=Colour(0xEE, 0xEE, 0xEE, 0.8),
        stopped=Colour(0xFF, 0x00, 0x00),
        nothing_scheduled=Colour(0xFF, 0xFF, 0xFF, 0.1),
        urgent=Colour(0xFF, 0x80, 0x00, 0.5),
        ask=Colour(0x00, 0x00, 0xFF, 0),
        first_pixel=0.35,
    )


@pytest.mark.parametrize(
    ("url", "connection"),
    [
        ("mqtt://broker.test", ("broker.test", 1883, False)),
        ("mqtts://broker.test", ("broker.test", 8883, True)),
        ("mqtt://broker.test:1884", ("broker.test", 1884, False)),
        ("mqtts://broker.test:8884/", ("broker.test", 8884, True)),
    ],
)
def test_the_broker_url_names_its_host_its_port_and_whether_it_takes_tls(
    url: str, connection: tuple[str, int, bool]
) -> None:
    broker = config.read(ENVIRONMENT | {"MQTT_URL": url}).broker
    assert (broker.host, broker.port, broker.tls) == connection


@pytest.mark.parametrize("name", REQUIRED)
def test_a_missing_setting_stops_the_start_with_the_setting_named(name: str) -> None:
    assert f"{name}\n  Field required" in refusal(without(name))


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("PILOT_URL", "pilot.ginbov.nl"),
        ("PILOT_TOKEN_URL", "ftp://auth.test/token"),
        ("PILOT_SERVICE_CLIENT_ID", ""),
        ("PILOT_SERVICE_CLIENT_SECRET", ""),
        ("OPERATOR_HANDLE", ""),
        ("DEVICE_IDS", ""),
        ("DEVICE_IDS", "0xa4cf12aa0001,"),
        ("DEVICE_IDS", "0xa4cf/12aa0001"),
        ("DEVICE_IDS", "0xa4cf12aa0001,#"),
        ("MQTT_URL", "http://broker.test"),
        ("MQTT_URL", "mqtt://"),
        ("MQTT_USERNAME", ""),
        ("MQTT_PASSWORD", ""),
        ("COLOUR_RUNNING", "1FBD59"),
        ("COLOUR_PAUSED", "#FFF"),
        ("COLOUR_STOPPED", "#EF4343@1.5"),
        ("COLOUR_NOTHING_SCHEDULED", "#FFFFFF@20%"),
        ("COLOUR_URGENT", "#F97015@0.5.5"),
        ("COLOUR_ASK", "#568ED2 "),
        ("FIRST_PIXEL", "1.2"),
        ("FIRST_PIXEL", "dim"),
    ],
)
def test_a_malformed_setting_stops_the_start_with_the_setting_named(name: str, value: str) -> None:
    refused = refusal(ENVIRONMENT | {name: value})
    assert refused.startswith("1 validation error for the glue's configuration\n")
    assert f"\n{name}" in refused


def test_a_refusal_shows_no_value_of_the_environment() -> None:
    refused = refusal(without("MQTT_URL", MQTT_PASSWORD="", COLOUR_ASK="#nothex"))
    for value in ("the-client-secret", "pilot-status-matrix", "pvginkel", "/usr/bin", "#nothex"):
        assert value not in refused


def test_the_start_stops_on_a_refused_configuration_with_the_setting_named(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in REQUIRED:
        monkeypatch.setenv(name, ENVIRONMENT[name])
    monkeypatch.delenv("DEVICE_IDS")
    with pytest.raises(SystemExit) as stopped:
        __main__.main()
    assert "DEVICE_IDS\n  Field required" in str(stopped.value.code)
