# Setup page (/tools)

`http://<pi>:8000/tools/` is a small setup page (tabs: key assignment, scenes, activity buttons, CEC commands) shipped with Equilibrium (plain HTML in `tools/`, independent of
the Flutter UI in `web/`). It uses these API endpoints:

| Endpoint | Purpose |
|---|---|
| `GET /keymaps/buttons` | Buttons of the RF remote (from `config/remote_keymap.json`), split into assignable and activity buttons |
| `GET /keymaps/`, `GET/PUT /keymaps/{name}` | List, read and write `config/keymap_{name}.json` (previous file kept as `.bak`); the active keymap is reloaded on save |
| `GET/PUT /keymaps/activities/` | Activity buttons (Music, TV, Movie) → scene for a short press, `<button>@long` → scene for a long press (held ≥ 0.7 s), stored in `config/keymap_scenes.json` |
| `POST /keymaps/learn?timeout=20` | Waits for the next RF button and returns its name; that press does nothing else |
| `GET /cec/status`, `GET /cec/devices` | CEC adapter status; bus scan via `cec-ctl -S` (name, logical and physical address, vendor, power) |
| `GET /cec/actions`, `GET /cec/ui-commands` | Available CEC actions and User Control key names |
| `POST /cec/test` | Sends a CEC action once without saving it |

Recording CEC key presses from another remote is not possible on the Raspberry Pi: the TV sends them only to the
active source, and the vc4 CEC adapter does not support monitoring all traffic. The page therefore builds CEC
commands from a list and lets you test them on the device before saving.

"Off" always stops the current scene and the activity buttons only start scenes, so neither can be assigned in a keymap.

Scenes are edited on the page as two step lists (start and end), each step a command with a wait after it. They are
stored as the scene's start and stop macros via the existing `/macros` and `/scenes` endpoints.

An activity button without a long-press scene starts its scene immediately on press. With a long-press scene the
short-press scene starts on release, so it reacts slightly later.
