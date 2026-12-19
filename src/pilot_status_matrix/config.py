"""The glue's configuration, read from its environment at start.

Pilot's address and its service user's client are named as Pilot's MCP process names its own, the
broker's settings as IoT Support's backend names them. A colour is ``#RRGGBB``, then optionally ``@``
and a brightness from 0 to 1; each defaults to the board's (``Palette``).
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Annotated

from pydantic import (
    AnyUrl,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    HttpUrl,
    PlainValidator,
    StringConstraints,
    UrlConstraints,
)

from pilot_status_matrix.board import Colour, Palette
from pilot_status_matrix.broker import Connection
from pilot_status_matrix.pilot import ServiceClient

MQTT_PORTS = {"mqtt": 1883, "mqtts": 8883}


@dataclass(frozen=True)
class Settings:
    pilot_url: str
    client: ServiceClient
    broker: Connection
    handle: str  # the operator's, in Pilot
    devices: tuple[str, ...]  # the displays' device ids
    palette: Palette


def read(environ: Mapping[str, str]) -> Settings:
    """The settings ``environ`` holds.

    Raises:
        pydantic.ValidationError: a setting is missing or malformed; it names each such setting, and
            shows none of the values.
    """
    environment = _Environment.model_validate(dict(environ))
    return Settings(
        pilot_url=str(environment.pilot_url),
        client=ServiceClient(str(environment.token_url), environment.client_id, environment.client_secret),
        broker=Connection(
            host=environment.mqtt_url.host,
            port=environment.mqtt_url.port or MQTT_PORTS[environment.mqtt_url.scheme],
            tls=environment.mqtt_url.scheme == "mqtts",
            username=environment.mqtt_username,
            password=environment.mqtt_password,
        ),
        handle=environment.handle,
        devices=environment.devices,
        palette=Palette(
            running=environment.running,
            paused=environment.paused,
            stopped=environment.stopped,
            nothing_scheduled=environment.nothing_scheduled,
            urgent=environment.urgent,
            ask=environment.ask,
            first_pixel=environment.first_pixel,
        ),
    )


_COLOUR = re.compile(r"#(?P<rgb>[0-9A-Fa-f]{6})(?:@(?P<brightness>[0-9.]+))?")


def _colour(value: str) -> Colour:
    if (match := _COLOUR.fullmatch(value)) is None:
        raise ValueError("a colour is #RRGGBB, then optionally @ and a brightness from 0 to 1")
    brightness = float(match["brightness"] or 1)
    if not 0 <= brightness <= 1:
        raise ValueError("a colour's brightness is from 0 to 1")
    return Colour(*bytes.fromhex(match["rgb"]), brightness)


def _split(value: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in value.split(","))


type _Text = Annotated[str, StringConstraints(min_length=1)]
type _ColourSetting = Annotated[Colour, PlainValidator(_colour)]
# A device id is a level of its display's topic.
type _DeviceId = Annotated[str, StringConstraints(pattern=r"^[^/+#\s]+$")]
type _MqttUrl = Annotated[AnyUrl, UrlConstraints(allowed_schemes=list(MQTT_PORTS), host_required=True)]

_DEFAULT = Palette()


class _Environment(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True, title="the glue's configuration")

    pilot_url: HttpUrl = Field(alias="PILOT_URL")
    token_url: HttpUrl = Field(alias="PILOT_TOKEN_URL")
    client_id: _Text = Field(alias="PILOT_SERVICE_CLIENT_ID")
    client_secret: _Text = Field(alias="PILOT_SERVICE_CLIENT_SECRET")
    handle: _Text = Field(alias="OPERATOR_HANDLE")
    devices: Annotated[tuple[_DeviceId, ...], BeforeValidator(_split)] = Field(alias="DEVICE_IDS")
    mqtt_url: _MqttUrl = Field(alias="MQTT_URL")
    mqtt_username: _Text = Field(alias="MQTT_USERNAME")
    mqtt_password: _Text = Field(alias="MQTT_PASSWORD")
    running: _ColourSetting = Field(_DEFAULT.running, alias="COLOUR_RUNNING")
    paused: _ColourSetting = Field(_DEFAULT.paused, alias="COLOUR_PAUSED")
    stopped: _ColourSetting = Field(_DEFAULT.stopped, alias="COLOUR_STOPPED")
    nothing_scheduled: _ColourSetting = Field(_DEFAULT.nothing_scheduled, alias="COLOUR_NOTHING_SCHEDULED")
    urgent: _ColourSetting = Field(_DEFAULT.urgent, alias="COLOUR_URGENT")
    ask: _ColourSetting = Field(_DEFAULT.ask, alias="COLOUR_ASK")
    first_pixel: float = Field(_DEFAULT.first_pixel, alias="FIRST_PIXEL", ge=0, le=1)
