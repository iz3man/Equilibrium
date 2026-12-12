"""
API tests for keymaps, button learning and CEC tools. Hardware modules are stubbed, CEC uses tests/fake-cec-ctl.
Run from the repository root: python -m pytest tests/test_tools_api.py
"""
import os
import sys
import threading
import time
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

for _name in ["pigpio", "pyrf24", "BleKeyboard.BleKeyboard", "RfManager.RfManager", "IrManager.IrManager",
              "ZeroconfManager.ZeroconfManager"]:
    sys.modules.setdefault(_name, types.ModuleType(_name))
sys.modules["BleKeyboard.BleKeyboard"].BleKeyboard = object
sys.modules["RfManager.RfManager"].RfManager = object
sys.modules["IrManager.IrManager"].IrManager = object


class _Zeroconf:
    async def register_service(self, *a, **k): pass
    async def unregister_service(self, *a, **k): pass


sys.modules["ZeroconfManager.ZeroconfManager"].ZeroconfManager = _Zeroconf


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config").mkdir()
    (tmp_path / "tools").mkdir()
    (tmp_path / "web").mkdir()
    (tmp_path / "tools" / "index.html").write_text("<html></html>")
    monkeypatch.setenv("FAKE_CEC_LOG", str(tmp_path / "cec.log"))

    import importlib
    db = importlib.import_module("DbManager.DbManager")
    command_module = importlib.import_module("Api.models.Command")
    rc_module = importlib.import_module("RemoteController.RemoteController")
    from sqlmodel import create_engine
    engine = create_engine(f"sqlite:///{tmp_path}/test.db", connect_args={"check_same_thread": False})
    for module in (db, command_module, rc_module):
        monkeypatch.setattr(module, "engine", engine)
    # The controller keeps its status in a class attribute; start every test without an active scene
    from Api.models.Status import StatusReport
    monkeypatch.setattr(rc_module.RemoteController, "status", StatusReport())

    from fastapi.testclient import TestClient
    from Api.app import app_generator

    with TestClient(app_generator(dev=True)) as c:
        yield c


def _controller(client):
    # lifespan yields {"controller": ...} into request.state; fetch it through a request
    from starlette.requests import Request
    holder = {}

    @client.app.get("/__controller")
    def grab(request: Request):
        holder["c"] = request.state.controller
        return "ok"

    client.get("/__controller")
    return holder["c"]


def _command(client, name="vol"):
    return client.post("/commands/", json={"name": name, "button": "volume_up", "command_group": "volume",
                                           "type": "cec", "cec_action": "volume_up"}).json()["id"]


def test_keymap_roundtrip_and_validation(client):
    cid = _command(client)
    r = client.put("/keymaps/kodi", json={"OK": cid, "VolumeUp": cid})
    assert r.status_code == 200 and r.json()["keys"]["OK"] == cid
    assert client.get("/keymaps/kodi").json()["keys"]["Up"] is None
    assert client.get("/keymaps/").json()["keymaps"] == ["kodi"]
    assert client.put("/keymaps/kodi", json={"TV": cid}).status_code == 400       # activity button
    assert client.put("/keymaps/kodi", json={"OK": 999}).status_code == 404       # unknown command
    assert client.get("/keymaps/../x").status_code in (400, 404)
    assert client.get("/keymaps/scenes").status_code == 400


def test_activities(client):
    cid = _command(client)
    mid = client.post("/macros/", json={"name": "m", "command_ids": [cid], "delays": []}).json()["id"]
    sid = client.post("/scenes/", json={"name": "Kodi", "start_macro_id": mid, "stop_macro_id": mid}).json()["id"]
    r = client.put("/keymaps/activities/", json={"TV": sid, "Music@long": sid}).json()
    assert r == {"Music": None, "Music@long": sid, "TV": sid, "TV@long": None, "Movie": None, "Movie@long": None}
    assert client.put("/keymaps/activities/", json={"TV": 999}).status_code == 404
    assert client.put("/keymaps/activities/", json={"Off": sid}).status_code == 400


def test_learn_button(client):
    controller = _controller(client)
    controller.rf_manager = object()
    threading.Thread(target=lambda: (time.sleep(0.5), controller.handle_button_press("Play"))).start()
    assert client.post("/keymaps/learn?timeout=5").json() == {"button": "Play"}
    assert client.post("/keymaps/learn?timeout=1").status_code == 408


def test_cec_tools(client):
    from CecManager.CecManager import CecManager
    controller = _controller(client)
    assert client.get("/cec/devices").status_code == 503                         # no adapter in dev mode
    controller.cec_manager = CecManager(cec_ctl=str(ROOT / "tests" / "fake-cec-ctl"))
    devices = client.get("/cec/devices").json()
    assert [d["name"] for d in devices] == ["TV", "CoreELEC", "AVR-X1300W"]
    r = client.post("/cec/test", json={"cec_action": "user_control", "cec_target": 1, "cec_param": "display-information"})
    assert r.json() == {"sent": True}
    assert client.post("/cec/test", json={"cec_action": "set_stream_path"}).status_code == 400
    log = Path(os.environ["FAKE_CEC_LOG"]).read_text()
    assert "--to 1 --user-control-pressed ui-cmd=display-information" in log
    assert any(u["name"] == "f2-red" for u in client.get("/cec/ui-commands").json())


def test_activity_long_press(client):
    controller = _controller(client)
    started = []

    async def fake_start(scene_id):
        started.append(scene_id)

    controller.start_scene = fake_start
    controller.keymap_scene = {"TV": 2, "TV@long": 3, "Music": 4}

    def press_release(button, hold):
        controller.handle_button_press(button)
        time.sleep(hold)
        controller.handle_button_release(button)
        time.sleep(0.3)

    press_release("TV", 0.2)     # short -> 2
    press_release("TV", 1.2)     # long  -> 3 (fires after 0.7 s, release does nothing more)
    press_release("Music", 1.2)  # no long scene -> immediately 4
    assert started == [2, 3, 4]


def test_running_scene_is_not_restarted(client):
    cid = _command(client)
    mid = client.post("/macros/", json={"name": "m", "command_ids": [cid], "delays": []}).json()["id"]
    sid = client.post("/scenes/", json={"name": "Kodi", "start_macro_id": mid, "stop_macro_id": mid}).json()["id"]
    controller = _controller(client)
    stops = []
    original_stop = controller.stop_current_scene

    async def counting_stop(*a, **k):
        stops.append(1)
        return await original_stop(*a, **k)

    controller.stop_current_scene = counting_stop
    assert client.post(f"/scenes/{sid}/start").status_code == 200
    assert client.post(f"/scenes/{sid}/start").status_code == 200   # second press: ignored
    assert stops == []
    assert controller.status.current_scene.id == sid
