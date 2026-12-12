import asyncio
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from Api.models.CecAction import CecAction  # noqa: E402
from CecManager.CecManager import CecManager, CecError, REPEAT_INTERVAL_S  # noqa: E402

FAKE = str(Path(__file__).parent / "fake-cec-ctl")


@pytest.fixture
def log(tmp_path, monkeypatch):
    p = tmp_path / "log"
    p.touch()
    monkeypatch.setenv("FAKE_CEC_LOG", str(p))
    monkeypatch.delenv("FAKE_CEC_MODE", raising=False)
    return p


def lines(p):
    return [l for l in p.read_text().splitlines() if l]


def mgr():
    return CecManager(device="/dev/cec0", cec_ctl=FAKE)


def test_build_args_defaults():
    assert CecManager.build_args(CecAction.VOLUME_UP, None, None) == [
        ["--to", "5", "--user-control-pressed", "ui-cmd=volume-up"], ["--to", "5", "--user-control-released"]]
    assert CecManager.build_args(CecAction.POWER_ON, None, None) == [["--to", "0", "--image-view-on"]]
    assert CecManager.build_args(CecAction.POWER_ON, 5, None)[0][-1] == "ui-cmd=power-on-function"
    assert CecManager.build_args(CecAction.STANDBY, None, None) == [["--to", "15", "--standby"]]
    assert CecManager.build_args(CecAction.SET_STREAM_PATH, None, "1.1.0.0") == [
        ["--to", "15", "--set-stream-path", "phys-addr=1.1.0.0"]]
    assert CecManager.build_args(CecAction.RAW, None, "--to 5 --give-audio-status") == [
        ["--to", "5", "--give-audio-status"]]


@pytest.mark.parametrize("action,target,param", [
    (CecAction.USER_CONTROL, None, None),
    (CecAction.SET_STREAM_PATH, None, None),
    (CecAction.RAW, None, None),
    (CecAction.RAW, None, "-d /dev/cec1 --to 0 --standby"),
    (CecAction.VOLUME_UP, 16, None),
])
def test_build_args_invalid(action, target, param):
    with pytest.raises(ValueError):
        CecManager.build_args(action, target, param)


def test_setup_reads_physical_address(log):
    m = mgr()
    assert asyncio.run(m.setup())
    assert m.physical_address == "1.4.0.0"
    assert lines(log)[0] == "-d /dev/cec0 --playback -o Equilibrium"


def test_setup_without_cec_ctl():
    assert not asyncio.run(CecManager(cec_ctl="does-not-exist-cec-ctl").setup())


def test_tap_sends_press_and_release(log):
    asyncio.run(mgr().send(CecAction.VOLUME_DOWN))
    assert lines(log) == ["-d /dev/cec0 -s --to 5 --user-control-pressed ui-cmd=volume-down",
                          "-d /dev/cec0 -s --to 5 --user-control-released"]


def test_hold_repeats_until_release(log):
    async def run():
        m = mgr()
        await m.send(CecAction.VOLUME_UP, press_without_release=True)
        await asyncio.sleep(REPEAT_INTERVAL_S * 2.5)
        await m.release()
        await m.release()  # second release is a no-op
    asyncio.run(run())
    sent = lines(log)
    presses = [l for l in sent if "pressed" in l]
    assert len(presses) == 3, sent  # initial + 2 repeats
    assert sent[-1].endswith("--user-control-released")
    assert sum("released" in l for l in sent) == 1


def test_mute_is_not_repeated(log):
    async def run():
        m = mgr()
        await m.send(CecAction.MUTE, press_without_release=True)
        await asyncio.sleep(REPEAT_INTERVAL_S * 1.5)
        await m.release()
    asyncio.run(run())
    assert lines(log) == ["-d /dev/cec0 -s --to 5 --user-control-pressed ui-cmd=mute",
                          "-d /dev/cec0 -s --to 5 --user-control-released"]


@pytest.mark.parametrize("mode,msg,attempts", [("nack", "Not Acknowledged", 1), ("nophys", "not sent", 6)])
def test_transmit_failures_raise(log, monkeypatch, mode, msg, attempts):
    import CecManager.CecManager as cm
    monkeypatch.setattr(cm, "NOT_SENT_DELAY_S", 0.01)
    monkeypatch.setenv("FAKE_CEC_MODE", mode)
    with pytest.raises(CecError, match=msg):
        asyncio.run(mgr().send(CecAction.STANDBY, 0))
    # "not sent" (no physical address yet) is retried, a NACK is not
    assert len(lines(log)) == attempts


def test_setup_warns_on_invalid_physical_address(log, monkeypatch, caplog):
    monkeypatch.setenv("FAKE_CEC_MODE", "nophys")
    m = mgr()
    assert asyncio.run(m.setup())
    assert m.physical_address == "f.f.f.f"
    assert "no valid physical address" in caplog.text


# Output of "cec-ctl -d /dev/cec0 -S" on the Pi 3B behind the Denon (shortened driver info)
TOPOLOGY = """Driver Info:
	Driver Name                : vc4_hdmi
	Physical Address           : 3.6.0.0
	Logical Address Mask       : 0x0010

	  Logical Address          : 4 (Playback Device 1)
	    Primary Device Type    : Playback

	System Information for device 5 (Audio System) from device 4 (Playback Device 1):
		CEC Version                : 1.4
		Physical Address           : 3.0.0.0
		Primary Device Type        : Audio System
		Vendor ID                  : 0x0005cd (Denon)
		OSD Name                   : 'AVR-X1300W'
		Power Status               : On

	Topology:

	    3.0.0.0: Audio System
	        3.6.0.0: Playback Device 1
"""


def test_parse_topology():
    devices = CecManager.parse_topology(TOPOLOGY)
    assert devices == [{
        "logical_address": 5, "role": "Audio System", "cec_version": "1.4",
        "physical_address": "3.0.0.0", "device_type": "Audio System",
        "vendor": "0x0005cd (Denon)", "name": "AVR-X1300W", "power": "On",
    }]


def test_ui_commands_cover_used_names():
    from CecManager.ui_commands import UI_COMMANDS
    for name in ("volume-up", "volume-down", "mute", "power-on-function", "select", "back",
                 "f2-red", "number-0-or-number-10", "media-context-sensitive-menu"):
        assert name in UI_COMMANDS


def test_select_av_input_args():
    assert CecManager.build_args(CecAction.SELECT_AV_INPUT, None, "3") == [
        ["--to", "5", "--user-control-pressed",
         "ui-cmd=select-av-input-function,has-opt-arg=1,ui-function-select-av-input=3"],
        ["--to", "5", "--user-control-released"]]
    assert CecManager.build_args(CecAction.SELECT_AUDIO_INPUT, 5, "0x02")[0][-1] == \
        "ui-cmd=select-audio-input-function,has-opt-arg=1,ui-function-select-audio-input=2"


@pytest.mark.parametrize("param", [None, "", "abc", "256", "-1"])
def test_select_av_input_invalid(param):
    with pytest.raises(ValueError):
        CecManager.build_args(CecAction.SELECT_AV_INPUT, None, param)


def test_select_av_input_is_not_repeated(log):
    async def run():
        m = mgr()
        await m.send(CecAction.SELECT_AV_INPUT, None, "5", press_without_release=True)
        await asyncio.sleep(1.0)
        await m.release()
    asyncio.run(run())
    sent = lines(log)
    assert len(sent) == 2 and "ui-function-select-av-input=5" in sent[0] and sent[1].endswith("--user-control-released")
