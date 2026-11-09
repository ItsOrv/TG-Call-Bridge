import asyncio
import logging
import os
import time
from urllib.parse import urlparse

from bridge_agent.agent import NotAnswered
from bridge_agent.audio import AudioBridge
from bridge_agent.control import Unauthorized

log = logging.getLogger("bridge-agent")


