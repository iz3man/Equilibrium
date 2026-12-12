import json
import re
import shutil
from pathlib import Path

from fastapi import APIRouter, HTTPException
from starlette.requests import Request

from Api.models.Command import Command
from Api.models.Scene import Scene
from DbManager.DbManager import SessionDep
from RemoteController.RemoteController import RemoteController, LONG_SUFFIX, LONG_PRESS_S

router = APIRouter(
    prefix="/keymaps",
    tags=["Keymaps"],
    responses={404: {"description": "Not found"}}
)

CONFIG = Path("config")
NAME_RE = re.compile(r"^[a-z0-9_-]{1,40}$")

# Buttons of the Harmony Companion, used when config/remote_keymap.json is missing
DEFAULT_BUTTONS = ["Off", "Music", "TV", "Movie", "BulbTop", "BulbBottom", "Plus", "Minus", "SocketTop",
                   "SocketBottom", "Red", "Green", "Yellow", "Blue", "DVR", "Guide", "Info", "Exit", "Menu",
                   "VolumeUp", "VolumeDown", "ChannelUp", "ChannelDown", "Up", "Down", "Left", "Right", "OK",
                   "Mute", "Back", "Rewind", "FastForward", "Play", "Pause", "Record", "Stop",
                   "1", "2", "3", "4", "5", "6", "7", "8", "9", ".", "0", "E"]
# Fixed functions: "Off" always stops the current scene, the activity buttons start scenes
ACTIVITY_BUTTONS = ["Music", "TV", "Movie"]
RESERVED = {"Off", *ACTIVITY_BUTTONS}
# Short press "<button>", long press "<button>@long"
ACTIVITY_KEYS = [k for b in ACTIVITY_BUTTONS for k in (b, b + LONG_SUFFIX)]


def remote_buttons() -> list[str]:
    try:
        return list(json.loads((CONFIG / "remote_keymap.json").read_text()).keys())
    except FileNotFoundError:
        return DEFAULT_BUTTONS


def command_buttons() -> list[str]:
    return [b for b in remote_buttons() if b not in RESERVED]


def _path(name: str) -> Path:
    if not NAME_RE.match(name) or name == "scenes":
        raise HTTPException(status_code=400, detail="Keymap names may only contain a-z, 0-9, '-' and '_' ('scenes' is reserved).")
    return CONFIG / f"keymap_{name}.json"


def _read(path: Path) -> dict:
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return {}


def _write(path: Path, data: dict):
    if path.exists():
        shutil.copy(path, path.with_suffix(".json.bak"))
    path.write_text(json.dumps(data, indent=4) + "\n")


@router.get("/buttons", tags=["Keymaps"])
def list_buttons():
    """Buttons of the RF remote: the ones a keymap can assign, and the activity buttons for scenes."""
    return {"command_buttons": command_buttons(), "activity_buttons": ACTIVITY_BUTTONS,
            "long_press_suffix": LONG_SUFFIX, "long_press_seconds": LONG_PRESS_S}


@router.get("/", tags=["Keymaps"])
def list_keymaps(request: Request):
    controller: RemoteController = request.state.controller
    names = sorted(p.stem.removeprefix("keymap_") for p in CONFIG.glob("keymap_*.json"))
    return {"keymaps": [n for n in names if n != "scenes"], "active": controller.active_keymap_name}


@router.get("/activities/", tags=["Keymaps"])
def get_activities():
    data = _read(CONFIG / "keymap_scenes.json")
    return {k: data.get(k) for k in ACTIVITY_KEYS}


@router.put("/activities/", tags=["Keymaps"])
def set_activities(activities: dict[str, int | None], session: SessionDep, request: Request):
    unknown = set(activities) - set(ACTIVITY_KEYS)
    if unknown:
        raise HTTPException(status_code=400, detail=f"Unknown activity buttons: {sorted(unknown)}")
    for button, scene_id in activities.items():
        if scene_id is not None and session.get(Scene, scene_id) is None:
            raise HTTPException(status_code=404, detail=f"Scene {scene_id} for {button} not found")
    data = {k: activities.get(k) for k in ACTIVITY_KEYS}
    _write(CONFIG / "keymap_scenes.json", data)
    controller: RemoteController = request.state.controller
    controller.reload_keymaps()
    return data


@router.post("/learn", tags=["Keymaps"])
async def learn_button(request: Request, timeout: float = 20):
    """Waits for the next button press on the RF remote and returns its name; the press does nothing else."""
    controller: RemoteController = request.state.controller
    if controller.rf_manager is None:
        raise HTTPException(status_code=503, detail="RF remote is not available.")
    button = await controller.learn_button(min(max(timeout, 1), 60))
    if button is None:
        raise HTTPException(status_code=408, detail="No button pressed.")
    return {"button": button}


@router.get("/{name}", tags=["Keymaps"])
def get_keymap(name: str):
    path = _path(name)
    data = _read(path)
    return {"name": name, "exists": path.exists(), "keys": {b: data.get(b) for b in command_buttons()}}


@router.put("/{name}", tags=["Keymaps"])
def set_keymap(name: str, keys: dict[str, int | None], session: SessionDep, request: Request):
    path = _path(name)
    buttons = command_buttons()
    unknown = set(keys) - set(buttons)
    if unknown:
        raise HTTPException(status_code=400, detail=f"Unknown or reserved buttons: {sorted(unknown)}")
    for button, command_id in keys.items():
        if command_id is not None and session.get(Command, command_id) is None:
            raise HTTPException(status_code=404, detail=f"Command {command_id} for {button} not found")
    data = {b: keys.get(b) for b in buttons}
    _write(path, data)

    controller: RemoteController = request.state.controller
    if controller.active_keymap_name == name:
        controller.reload_keymaps()
    return {"name": name, "exists": True, "keys": data}
