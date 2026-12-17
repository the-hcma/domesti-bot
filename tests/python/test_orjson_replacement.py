from __future__ import annotations

from importlib.metadata import PackageNotFoundError, distribution
from typing import cast
from unittest.mock import AsyncMock, MagicMock

import meteorjson
import orjson
import pytest
from aiohttp import ClientSession
from gotailwind import Tailwind, TailwindDoorOperationCommand, TailwindDoorState
from gotailwind.models import (
    TailwindDoorOperationRequest,
    TailwindDoorOperationRequestData,
    TailwindDoorOperationRequestDataValue,
)


@pytest.mark.asyncio
async def test_gotailwind_reads_status_and_writes_commands_through_the_fork() -> None:
    """The garage client's own JSON parsing and serialization, with only the HTTP exchange faked."""

    door = {"index": 0, "status": "open", "lockup": 0, "disabled": 0}
    reply = {
        "result": "OK",
        "product": "iQ3",
        "dev_id": "_3c_e9_0e_6d_21_84_",
        "proto_ver": "0.1",
        "door_num": 1,
        "night_mode_en": 0,
        "fw_ver": "10.10",
        "led_brightness": 100,
        "data": {"door1": door},
    }
    response = MagicMock()
    response.text = AsyncMock(return_value=meteorjson.dumps(reply).decode())
    session = MagicMock()
    session.request = AsyncMock(return_value=response)
    client = Tailwind(host="192.0.2.10", token="SENTINEL", session=cast(ClientSession, session))

    status = await client.status()

    assert [(d.door_id, d.index, d.state, d.locked_out) for d in status.doors.values()] == [
        ("door1", 0, TailwindDoorState.OPEN, False)
    ]
    assert orjson.loads(session.request.await_args.kwargs["data"])["data"] == {"type": "get", "name": "dev_st"}

    command = TailwindDoorOperationRequest(
        data=TailwindDoorOperationRequestData(
            value=TailwindDoorOperationRequestDataValue(index=0, operation=TailwindDoorOperationCommand.CLOSE)
        )
    )
    sent = orjson.loads(command.to_json())["data"]
    assert (sent["type"], sent["name"], sent["value"]) == ("set", "door_op", {"door_idx": 0, "cmd": "close"})


def test_import_orjson_resolves_to_the_patched_fork() -> None:
    """orjson 3.13.0 has unpatched memory-safety bugs (#1004), so it must not come back through a dependency."""

    assert orjson is meteorjson
    with pytest.raises(PackageNotFoundError):
        distribution("orjson")
