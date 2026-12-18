"""`python -m pilot_status_matrix`: the glue on the settings in its environment."""

import asyncio
import logging
import os
import sys

from pydantic import ValidationError

from pilot_status_matrix import config
from pilot_status_matrix.broker import Broker
from pilot_status_matrix.glue import run
from pilot_status_matrix.pilot import Pilot


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    try:
        settings = config.read(os.environ)
    except ValidationError as error:
        sys.exit(str(error))
    asyncio.run(run(settings, Pilot(settings.pilot_url, settings.client), Broker(settings.broker)))


if __name__ == "__main__":
    main()
