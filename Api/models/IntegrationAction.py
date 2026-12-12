from enum import Enum

class IntegrationAction(str, Enum):
    TOGGLE_LIGHT = "toggle_light"
    BRIGHTNESS_UP = "brightness_up"
    BRIGHTNESS_DOWN = "brightness_down"
    # Generic on/off for any HA entity that supports it (switch, light, fan, media_player, ...)
    TURN_ON = "turn_on"
    TURN_OFF = "turn_off"
    TOGGLE = "toggle"