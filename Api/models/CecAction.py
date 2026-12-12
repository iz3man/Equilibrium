from enum import Enum


class CecAction(str, Enum):
    """
    Actions a CEC command can perform. Sent via the Linux CEC framework (cec-ctl).

    cec_target is the CEC logical address the message goes to:
      0 = TV, 5 = Audio system (AVR), 15 = broadcast. Defaults per action are listed below.
    cec_param is only needed for the actions marked accordingly.
    """
    # User Control Pressed/Released to the audio system (default target 5).
    # Holding the remote button repeats the press until it is released.
    VOLUME_UP = "volume_up"
    VOLUME_DOWN = "volume_down"
    MUTE = "mute"

    # Wake a device. Target 0 (default): <Image View On> to the TV.
    # Any other target: User Control "power-on-function".
    POWER_ON = "power_on"

    # <Standby> to the target (default 15 = every device on the bus).
    STANDBY = "standby"

    # <System Audio Mode Request> to the AVR: wakes it and makes it play the TV's sound (ARC).
    SYSTEM_AUDIO_ON = "system_audio_on"

    # Any User Control code (cec_param = cec-ctl ui-cmd name or number, e.g. "volume-up", "0x41").
    # Repeats while held, like the volume actions. Default target 5.
    USER_CONTROL = "user_control"

    # Input selection on the AVR via User Control "select-av-input-function" / "select-audio-input-function"
    # (cec_param = input number 0-255, default target 5). The numbers are vendor-defined.
    # Denon AVR-X1300W, A/V input: 1 CBL/SAT, 2 DVD, 3 Media Player, 4 Blu-ray, 5 Game, 6 AUX (HDMI inputs only;
    # the tuner and network sources can't be selected this way). Audio input had no effect there.
    SELECT_AV_INPUT = "select_av_input"
    SELECT_AUDIO_INPUT = "select_audio_input"

    # <Set Stream Path> broadcast (cec_param = physical address, e.g. "1.1.0.0").
    # Asks the device at that address to become the active source; TV and AVR switch to it.
    SET_STREAM_PATH = "set_stream_path"

    # Arbitrary cec-ctl arguments after "-d <device>" (cec_param), e.g. "--to 5 --give-audio-status".
    RAW = "raw"
