# HDMI-CEC commands

Equilibrium can control TV and AV receiver over the HDMI cable instead of infrared.
The Raspberry Pi's built-in CEC adapter is used through the Linux CEC framework (`cec-ctl`).

## Hardware

- Connect the Pi's HDMI output to a **free HDMI input of the AV receiver** (or the TV).
- The cable/adapter must carry the CEC line (HDMI pin 13). Cheap mini-HDMI adapters for the Pi Zero often don't.
- Enable HDMI control on the receiver (Denon: *HDMI Control = On*). To use CEC while the receiver is in
  standby it must keep HDMI active in standby (Denon: *HDMI Pass Through = On/Last*), otherwise the Pi has
  no physical address and cannot transmit.

## Software

```bash
sudo apt install -y v4l-utils     # provides cec-ctl
ls /dev/cec*                       # expect /dev/cec0 (vc4-kms-v3d overlay, default on Raspberry Pi OS Bookworm)
cec-ctl -d /dev/cec0 --playback -o Equilibrium
cec-ctl -d /dev/cec0 -S            # show every device on the bus with logical and physical address
```

The user running Equilibrium needs access to `/dev/cec0` (group `video`): `sudo usermod -aG video $USER`.

Optional `config/cec.json` (see `Extras/Config Examples/cec.json`): `enabled`, `device`, `osd_name`, `device_type`.
Without the file, `/dev/cec0` is used. If `cec-ctl` or the adapter is missing, Equilibrium starts without CEC
and logs an error for each CEC command.

Existing databases need the migration: `alembic upgrade head`.

## Command fields

`type: "cec"` plus:

| Field | Meaning |
|---|---|
| `cec_action` | see table below |
| `cec_target` | logical address: 0 = TV, 5 = audio system (AVR), 15 = broadcast. Optional, defaults below |
| `cec_param` | only for the actions that need it |

| `cec_action` | Sends | Default target | `cec_param` |
|---|---|---|---|
| `volume_up`, `volume_down` | User Control Pressed/Released; repeats every 400 ms while the button is held | 5 | – |
| `mute` | User Control Mute (never repeated) | 5 | – |
| `power_on` | Image View On (target 0) or User Control power-on-function | 0 | – |
| `standby` | Standby | 15 (all) | – |
| `system_audio_on` | System Audio Mode Request: AVR on, playing the TV's audio | 5 | physical address, default `0.0.0.0` |
| `user_control` | any User Control code, repeats while held | 5 | ui-cmd name or code, e.g. `select-media-function` or `0x68` |
| `set_stream_path` | Set Stream Path broadcast: TV/AVR switch to the device at that address | 15 | physical address, e.g. `1.1.0.0` |
| `select_av_input` | User Control Select A/V Input Function with input number | 5 | input number 0–255 |
| `select_audio_input` | User Control Select Audio Input Function with input number | 5 | input number 0–255 |
| `raw` | any cec-ctl arguments | – | e.g. `--to 5 --give-audio-status` |

The input numbers of `select_av_input` are vendor-defined. Tested on a Denon AVR-X1300W: 1 CBL/SAT, 2 DVD,
3 Media Player, 4 Blu-ray, 5 Game, 6 AUX, 7 and higher no reaction. Only HDMI inputs can be reached; the tuner,
network sources and powering the AVR off alone need the AVR's network control (command type `network`, e.g.
`http://<avr>/goform/formiPhoneAppDirect.xml?SITUNER`, `?PWON`, `?PWSTANDBY`). `select_audio_input` had no effect.

Network commands retry connection errors and timeouts 3 times, 2 s apart, with a 4 s timeout per attempt.

Example:

```bash
curl -X POST http://equilibrium:8000/commands/ -H 'Content-Type: application/json' -d '{
  "name": "Denon Lauter", "button": "volume_up", "command_group": "volume", "device_id": 2,
  "type": "cec", "cec_action": "volume_up"
}'
```

## Failure handling

`cec-ctl` exits with 0 even when a message was not sent. Equilibrium reads its output instead: a message
without a `Sequence:` line was never transmitted (usually: no physical address), a `Tx, Not Acknowledged`
line means no device answered at that logical address. Both are logged as errors.

## Tests

```bash
pip install pytest
python -m pytest tests/test_cec.py    # uses tests/fake-cec-ctl, no CEC hardware needed
```
