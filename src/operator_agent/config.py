"""Settings, read from the environment or a local .env file."""

import os

from dotenv import load_dotenv

load_dotenv()

RELAY_URL = os.getenv("SIMHOURS_RELAY_URL", "")
RELAY_KEY = os.getenv("SIMHOURS_RELAY_KEY", "")
WORKDIR = os.getenv("OPERATOR_WORKDIR", "workspace")
