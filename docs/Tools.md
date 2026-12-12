# Setup page (/tools)

`http://<pi>:8000/tools/` is a small setup page shipped with Equilibrium (plain HTML in `tools/`, independent of
the Flutter UI in `web/`). It uses these API endpoints:

| Endpoint | Purpose |
|---|---|
| `GET /keymaps/buttons` | Buttons of the RF remote (from `config/remote_keymap.json`), split into assignable and activity buttons |
| `GET /keymaps/`, `GET/PUT /keymaps/{name}` | List, read and write `config/keymap_{name}.json` (previous file kept as `.bak`); the active keymap is reloaded on save |
| `GET/PUT /keymaps/activities/` | Activity buttons (Music, TV, Movie) → scene, stored in `config/keymap_scenes.json` |
| `POST /keymaps/learn?timeout=20` | Waits for the next RF button and returns its name; that press does nothing else |
| `GET /cec/status`, `GET /cec/devices` | CEC adapter status; bus scan via `cec-ctl -S` (name, logical and physical address, vendor, power) |
| `GET /cec/actions`, `GET /cec/ui-commands` | Available CEC actions and User Control key names |
| `POST /cec/test` | Sends a CEC action once without saving it |

Recording CEC key presses from another remote is not possible on the Raspberry Pi: the TV sends them only to the
active source, and the vc4 CEC adapter does not support monitoring all traffic. The page therefore builds CEC
commands from a list and lets you test them on the device before saving.

"Off" always stops the current scene and the activity buttons only start scenes, so neither can be assigned in a keymap.
