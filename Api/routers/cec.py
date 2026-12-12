from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from starlette.requests import Request

from Api.models.CecAction import CecAction
from CecManager.CecManager import CecManager, CecError
from CecManager.ui_commands import UI_COMMANDS
from RemoteController.RemoteController import RemoteController

router = APIRouter(
    prefix="/cec",
    tags=["CEC"],
    responses={404: {"description": "Not found"}}
)


class CecTestCommand(BaseModel):
    cec_action: CecAction
    cec_target: int | None = None
    cec_param: str | None = None


def _manager(request: Request) -> CecManager:
    controller: RemoteController = request.state.controller
    if controller.cec_manager is None:
        raise HTTPException(status_code=503, detail="CEC is not available (no adapter, cec-ctl missing or dev mode).")
    return controller.cec_manager


@router.get("/status", tags=["CEC"])
def cec_status(request: Request):
    controller: RemoteController = request.state.controller
    manager = controller.cec_manager
    return {
        "available": manager is not None,
        "device": manager.device if manager else None,
        "physical_address": manager.physical_address if manager else None,
    }


@router.get("/actions", tags=["CEC"])
def cec_actions():
    return [action.value for action in CecAction]


@router.get("/ui-commands", tags=["CEC"])
def cec_ui_commands():
    return [{"name": name, "code": code} for name, code in UI_COMMANDS.items()]


@router.get("/devices", tags=["CEC"])
async def cec_devices(request: Request):
    """Scans the bus (takes a few seconds) and lists the other devices with name and addresses."""
    manager = _manager(request)
    try:
        return await manager.scan_bus()
    except CecError as e:
        raise HTTPException(status_code=502, detail=f"CEC scan failed: {e}")


@router.post("/test", tags=["CEC"])
async def cec_test(command: CecTestCommand, request: Request):
    """Sends a CEC action once without saving it, to try out what a device does with it."""
    manager = _manager(request)
    try:
        manager.build_args(command.cec_action, command.cec_target, command.cec_param)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    try:
        await manager.send(command.cec_action, command.cec_target, command.cec_param)
    except CecError as e:
        raise HTTPException(status_code=502, detail=f"Not delivered: {e}")
    return {"sent": True}
