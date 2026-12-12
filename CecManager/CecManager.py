import asyncio
import logging
import re
import shlex
import shutil

from Api.models.CecAction import CecAction

# Logical addresses (HDMI-CEC spec)
CEC_TV = 0
CEC_AUDIO_SYSTEM = 5
CEC_BROADCAST = 15

# The spec asks the initiator to repeat <User Control Pressed> every 200-500 ms while a key is held.
# Followers assume the key was released after ~550 ms without a repeat.
REPEAT_INTERVAL_S = 0.4

COMMAND_TIMEOUT_S = 5
SCAN_TIMEOUT_S = 30
NOT_SENT_RETRIES = 5
NOT_SENT_DELAY_S = 1.0

PRESS_GAP_S = 0.1

DEFAULT_TARGETS = {
    CecAction.VOLUME_UP: CEC_AUDIO_SYSTEM,
    CecAction.VOLUME_DOWN: CEC_AUDIO_SYSTEM,
    CecAction.MUTE: CEC_AUDIO_SYSTEM,
    CecAction.USER_CONTROL: CEC_AUDIO_SYSTEM,
    CecAction.POWER_ON: CEC_TV,
    CecAction.STANDBY: CEC_BROADCAST,
    CecAction.SYSTEM_AUDIO_ON: CEC_AUDIO_SYSTEM,
    CecAction.SELECT_AV_INPUT: CEC_AUDIO_SYSTEM,
    CecAction.SELECT_AUDIO_INPUT: CEC_AUDIO_SYSTEM,
}

INPUT_FUNCTIONS = {
    CecAction.SELECT_AV_INPUT: ("select-av-input-function", "ui-function-select-av-input"),
    CecAction.SELECT_AUDIO_INPUT: ("select-audio-input-function", "ui-function-select-audio-input"),
}

UI_COMMANDS = {
    CecAction.VOLUME_UP: "volume-up",
    CecAction.VOLUME_DOWN: "volume-down",
    CecAction.MUTE: "mute",
}


class CecError(Exception):
    pass


class CecManager:
    """
    Sends HDMI-CEC messages through the Linux CEC framework using cec-ctl (package v4l-utils).

    On a Raspberry Pi with the vc4-kms-v3d overlay (default on Raspberry Pi OS Bookworm)
    the built-in CEC adapter is /dev/cec0.
    """

    logger = logging.getLogger(__package__)

    def __init__(self, device: str = "/dev/cec0", osd_name: str = "Equilibrium", device_type: str = "playback",
                 cec_ctl: str = "cec-ctl"):
        self.device = device
        self.osd_name = osd_name[:14]  # OSD names are limited to 14 characters
        self.device_type = device_type
        self.cec_ctl = cec_ctl
        self.repeat_task: asyncio.Task | None = None
        self.held_target: int | None = None
        self.physical_address: str | None = None

    async def setup(self) -> bool:
        """Claims a logical address on the bus. Returns False (and logs why) if CEC is unusable."""
        if shutil.which(self.cec_ctl) is None:
            self.logger.error(f"{self.cec_ctl} not found. Install it with 'sudo apt install v4l-utils'. CEC disabled.")
            return False
        try:
            # --playback/--tuner/--record claim a logical address of that type, -o sets the OSD name
            await self._run([f"--{self.device_type}", "-o", self.osd_name])
            info = await self._run([])
        except CecError as e:
            self.logger.error(f"CEC setup on {self.device} failed: {e}")
            return False

        self.physical_address = self._parse_physical_address(info)
        if self.physical_address is None or self.physical_address == "f.f.f.f":
            self.logger.warning(
                f"CEC adapter {self.device} has no valid physical address ({self.physical_address}). "
                "The Pi gets it from the HDMI sink (AVR/TV) via hotplug; messages will fail until it has one. "
                "Check the cable (CEC pin) and that the AVR keeps HDMI active in standby."
            )
        else:
            self.logger.info(f"CEC ready on {self.device}, physical address {self.physical_address}")
        return True

    @staticmethod
    def _parse_physical_address(info: str) -> str | None:
        for line in info.splitlines():
            stripped = line.strip()
            # The capability list also contains a bare "Physical Address" line without a value
            if stripped.startswith("Physical Address") and ":" in stripped:
                return stripped.split(":", 1)[1].strip()
        return None

    async def _run(self, args: list[str], timeout: float = COMMAND_TIMEOUT_S) -> str:
        cmd = [self.cec_ctl, "-d", self.device, *args]
        self.logger.debug(f"Running {' '.join(cmd)}")
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            proc.kill()
            raise CecError(f"timeout running {' '.join(cmd)}")
        except FileNotFoundError:
            raise CecError(f"{self.cec_ctl} not found")

        out = stdout.decode(errors="replace")
        if proc.returncode != 0:
            raise CecError(f"exit {proc.returncode}: {stderr.decode(errors='replace').strip() or out.strip()}")
        error = self.transmit_error(out)
        if error:
            raise CecError(error)
        return out

    @staticmethod
    def transmit_error(out: str) -> str | None:
        """
        cec-ctl exits 0 even when a message could not be sent, so the result is read from its output
        (v4l-utils cec-ctl.cpp): every message starts with "Transmit from ...". A message that went out
        gets a "Sequence: ..." line; a failed CEC_TRANSMIT ioctl (e.g. no physical address) gets none.
        A sent but not acknowledged message gets a status line like "Tx, Not Acknowledged (1), Max Retries".
        """
        for block in re.split(r"(?m)^Transmit from ", out)[1:]:
            header = block.splitlines()[0].strip() if block.strip() else "?"
            lines = [line.strip() for line in block.splitlines()]
            if not any(line.startswith("Sequence:") for line in lines):
                return f"not sent ({header}); adapter not configured or no physical address"
            for line in lines:
                if line.startswith("Tx,") and ", OK" not in line:
                    return f"{line} ({header})"
        return None

    async def _send(self, args: list[str]) -> str:
        # -s skips the adapter info dump that cec-ctl prints by default.
        # Right after the sink (AVR/TV) changes power state, the adapter can be without a physical address for
        # a moment (hotplug) and messages are not sent at all; wait for it to come back before giving up.
        for attempt in range(NOT_SENT_RETRIES + 1):
            try:
                return await self._run(["-s", *args])
            except CecError as e:
                if not str(e).startswith("not sent") or attempt == NOT_SENT_RETRIES:
                    raise
                self.logger.warning(f"CEC message not sent (no address yet), retrying in {NOT_SENT_DELAY_S} s")
                await asyncio.sleep(NOT_SENT_DELAY_S)

    async def scan_bus(self) -> list[dict]:
        """
        Lists the other devices on the bus via "cec-ctl -S" (show topology), which polls every logical
        address and asks each answering device for its name, address, type, vendor and power status.
        """
        out = await self._run(["-S"], timeout=SCAN_TIMEOUT_S)
        return self.parse_topology(out)

    @staticmethod
    def parse_topology(out: str) -> list[dict]:
        devices = []
        current = None
        fields = {
            "Physical Address": "physical_address",
            "Primary Device Type": "device_type",
            "Vendor ID": "vendor",
            "OSD Name": "name",
            "Power Status": "power",
            "CEC Version": "cec_version",
        }
        header = re.compile(r"System Information for device (\d+) \(([^)]*)\)")
        for line in out.splitlines():
            m = header.search(line)
            if m:
                current = {"logical_address": int(m.group(1)), "role": m.group(2)}
                devices.append(current)
                continue
            if current is None:
                continue
            stripped = line.strip()
            if not stripped:
                continue
            if ":" not in stripped:
                # Topology section ("Topology:" and the tree) ends the device blocks
                current = None
                continue
            key, value = (part.strip() for part in stripped.split(":", 1))
            if key in fields:
                current[fields[key]] = value.strip("'")
            elif key == "Topology":
                current = None
        return devices

    @staticmethod
    def resolve_target(action: CecAction, target: int | None) -> int | None:
        if target is not None:
            if not 0 <= target <= 15:
                raise ValueError(f"CEC target must be a logical address 0-15, got {target}")
            return target
        return DEFAULT_TARGETS.get(action)

    @staticmethod
    def build_args(action: CecAction, target: int | None, param: str | None) -> list[list[str]]:
        """
        Returns the cec-ctl argument lists (without -d/-s) that one key press sends.
        User-control actions return [pressed, released]; everything else a single message.
        """
        target = CecManager.resolve_target(action, target)

        match action:
            case CecAction.VOLUME_UP | CecAction.VOLUME_DOWN | CecAction.MUTE | CecAction.USER_CONTROL:
                ui_cmd = UI_COMMANDS.get(action, param)
                if not ui_cmd:
                    raise ValueError("user_control needs cec_param (ui-cmd name or code)")
                return [
                    ["--to", str(target), "--user-control-pressed", f"ui-cmd={ui_cmd}"],
                    ["--to", str(target), "--user-control-released"],
                ]
            case CecAction.POWER_ON:
                if target == CEC_TV:
                    return [["--to", str(target), "--image-view-on"]]
                return [
                    ["--to", str(target), "--user-control-pressed", "ui-cmd=power-on-function"],
                    ["--to", str(target), "--user-control-released"],
                ]
            case CecAction.SELECT_AV_INPUT | CecAction.SELECT_AUDIO_INPUT:
                try:
                    number = int(str(param).strip(), 0)
                except (TypeError, ValueError):
                    raise ValueError(f"{action.value} needs cec_param (input number 0-255)")
                if not 0 <= number <= 255:
                    raise ValueError(f"{action.value}: input number must be 0-255, got {number}")
                ui_cmd, operand = INPUT_FUNCTIONS[action]
                return [
                    ["--to", str(target), "--user-control-pressed",
                     f"ui-cmd={ui_cmd},has-opt-arg=1,{operand}={number}"],
                    ["--to", str(target), "--user-control-released"],
                ]
            case CecAction.STANDBY:
                return [["--to", str(target), "--standby"]]
            case CecAction.SYSTEM_AUDIO_ON:
                # phys-addr of the TV (0.0.0.0) asks the AVR to play the TV's audio
                return [["--to", str(target), "--system-audio-mode-request", f"phys-addr={param or '0.0.0.0'}"]]
            case CecAction.SET_STREAM_PATH:
                if not param:
                    raise ValueError("set_stream_path needs cec_param (physical address, e.g. 1.1.0.0)")
                return [["--to", str(CEC_BROADCAST), "--set-stream-path", f"phys-addr={param}"]]
            case CecAction.RAW:
                if not param:
                    raise ValueError("raw needs cec_param (cec-ctl arguments)")
                args = shlex.split(param)
                if "-d" in args or any(a.startswith("--device") for a in args):
                    raise ValueError("raw cec_param must not choose the device")
                return [args]
        raise ValueError(f"Unknown CEC action {action}")

    @staticmethod
    def is_repeatable(action: CecAction) -> bool:
        return action in (CecAction.VOLUME_UP, CecAction.VOLUME_DOWN, CecAction.MUTE, CecAction.USER_CONTROL)

    async def send(self, action: CecAction, target: int | None = None, param: str | None = None,
                   press_without_release: bool = False):
        """
        Sends one CEC action. With press_without_release, repeatable (user control) actions keep
        sending <User Control Pressed> until release() is called, mirroring a held remote button.
        Mute is never repeated: a held mute key would toggle it back and forth.
        """
        messages = self.build_args(action, target, param)

        if press_without_release and self.is_repeatable(action) and action != CecAction.MUTE:
            await self.release()
            pressed, _ = messages
            await self._send(pressed)
            self.held_target = self.resolve_target(action, target)
            self.repeat_task = asyncio.create_task(self._repeat(pressed))
            return

        for index, msg in enumerate(messages):
            if index:
                # Short gap between pressed and released, like a real key press
                await asyncio.sleep(PRESS_GAP_S)
            await self._send(msg)

    async def _repeat(self, pressed: list[str]):
        try:
            while True:
                await asyncio.sleep(REPEAT_INTERVAL_S)
                try:
                    await self._send(pressed)
                except CecError as e:
                    self.logger.warning(f"CEC repeat failed, stopping: {e}")
                    return
        except asyncio.CancelledError:
            pass

    async def release(self):
        """Stops a held key and sends <User Control Released>. No-op if nothing is held."""
        task, target = self.repeat_task, self.held_target
        self.repeat_task, self.held_target = None, None
        if task is None:
            return
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        try:
            await self._send(["--to", str(target), "--user-control-released"])
        except CecError as e:
            self.logger.warning(f"CEC release failed: {e}")
