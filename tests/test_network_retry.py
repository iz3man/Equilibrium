import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import types  # noqa: E402

for _name in ["pigpio", "pyrf24", "BleKeyboard.BleKeyboard", "RfManager.RfManager", "IrManager.IrManager"]:
    sys.modules.setdefault(_name, types.ModuleType(_name))
for _mod, _cls in [("BleKeyboard.BleKeyboard", "BleKeyboard"), ("RfManager.RfManager", "RfManager"),
                   ("IrManager.IrManager", "IrManager")]:
    if not hasattr(sys.modules[_mod], _cls):
        setattr(sys.modules[_mod], _cls, object)

import RemoteController.RemoteController as rc  # noqa: E402
from Api.models.NetworkRequestType import NetworkRequestType  # noqa: E402


class FakeClient:
    calls = []
    fail_times = 0

    def __init__(self, **kw):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def request(self, method, url, content=None):
        FakeClient.calls.append((method, url, content))
        if len(FakeClient.calls) <= FakeClient.fail_times:
            raise httpx.ConnectError("unreachable")
        return httpx.Response(200, content=b"ok")


@pytest.fixture(autouse=True)
def fake(monkeypatch):
    FakeClient.calls = []
    monkeypatch.setattr(rc.httpx, "AsyncClient", FakeClient)
    monkeypatch.setattr(rc, "NETWORK_RETRY_DELAY_S", 0)


def controller():
    obj = rc.RemoteController.__new__(rc.RemoteController)
    obj.logger = __import__("logging").getLogger("test")
    return obj


def cmd(method=NetworkRequestType.GET, body=None):
    return SimpleNamespace(name="Denon Tuner", method=method, host="http://192.168.1.8/goform/x?SITUNER",
                           headers=None, body=body)


def test_retries_until_reachable():
    FakeClient.fail_times = 2
    res = asyncio.run(controller().send_network_command(cmd()))
    assert res["status"] == 200 and len(FakeClient.calls) == 3
    assert FakeClient.calls[0] == ("GET", "http://192.168.1.8/goform/x?SITUNER", None)


def test_gives_up_after_attempts():
    FakeClient.fail_times = 99
    res = asyncio.run(controller().send_network_command(cmd()))
    assert res == "All connection attempts failed" and len(FakeClient.calls) == rc.NETWORK_ATTEMPTS


def test_post_sends_body():
    FakeClient.fail_times = 0
    asyncio.run(controller().send_network_command(cmd(NetworkRequestType.POST, "a=1")))
    assert FakeClient.calls == [("POST", "http://192.168.1.8/goform/x?SITUNER", "a=1")]
