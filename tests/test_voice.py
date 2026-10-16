import asyncio

import pytest

pytest.importorskip("pytgcalls")

from pytgcalls.exceptions import CallDeclined
from pytgcalls.types import ChatUpdate, Device, Direction, StreamFrames
from pytgcalls.types.stream.frame import Frame
