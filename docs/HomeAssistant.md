# Home Assistant actions

Commands of `type: "integration"` call Home Assistant (configured via `config/ha_credentials.json`: url and long-lived token).

| `integration_action` | Calls | `integration_entity` |
|---|---|---|
| `toggle_light` | `light.toggle`, remembers the light for brightness | required |
| `brightness_up` / `brightness_down` | `light.turn_on` ±10 % on the last toggled light | – |
| `turn_on` / `turn_off` / `toggle` | `homeassistant.turn_on/turn_off/toggle`: works for switch, light, fan, input_boolean, media_player, ... | required |

Example: switch a smart plug when a scene starts (put the command into the scene's start macro, the `turn_off`
command into its stop macro):

```bash
curl -X POST http://equilibrium:8000/commands/ -H 'Content-Type: application/json' -d '{
  "name": "Kodi-Steckdose ein", "button": "power_on", "command_group": "power",
  "type": "integration", "integration_action": "turn_on", "integration_entity": "switch.hyperion_switch"
}'
```

Existing databases need the migration: `alembic upgrade head`.
