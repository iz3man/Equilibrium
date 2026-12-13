# Stand Wohnzimmer-Steuerung (13.12.2026)

Übergabe für die Weiterarbeit mit Claude Code direkt am Pi bzw. per SSH.

## Ziel
Logitech-Harmony-Ersatz auf Equilibrium (Pi 3B, Host `equilibrium`, ~/Equilibrium, Start: `./.venv/bin/python main.py`)
mit der Harmony Companion (RF). Entscheidung 13.12.: **IR bleibt** (neuer Platz für den Sender gefunden).
Alle 3 Aktivitätstasten kurz/lang belegbar, Lautstärke immer an den Denon.

## Geräte
| Gerät | Adresse | Steuerung getestet |
|---|---|---|
| Samsung UE75JU6400 (2015, WLAN) | 192.168.1.76 | siehe unten |
| Denon AVR-X1300W (WLAN) | 192.168.1.8 | HTTP goform (`formiPhoneAppDirect.xml?SITUNER`) geht; WLAN war am 12.12. 6 h weg |
| Vontar X4, CoreELEC/Kodi | 192.168.1.93 | Strom über HA `switch.hyperion_switch` (~4 W aus, 8–11 W an) |
| Pi Bluetooth | B8:27:EB:41:96:88, Alias `equilibrium` | |

HDMI: Box → Denon (Eingang MEDIA PLAYER) → TV HDMI3. Pi hängt am Denon-Eingang GAME. Alle Videoquellen am Denon.

## Ergebnisse
- **CEC** (cec-ctl, /dev/cec0): TV ein (Image View On), TV Standby (Denon folgt, Kodi fährt runter),
  Denon Lautstärke/Mute/Ein, Set Stream Path 3.3.0.0, Kodi-Navigation an LA1 – alles ok.
  Denon-HDMI-Eingänge direkt: User Control „Select A/V Input Function“ Nr. 1 CBL/SAT, 2 DVD, 3 Media Player,
  4 Blu-ray, 5 Game, 6 AUX. Tuner, Denon-aus nur per Netzwerk. Adapter muss konfiguriert sein
  (`cec-ctl --playback -o Equilibrium`), sonst f.f.f.f.
- **Samsung per Netzwerk**: HA-Integration `samsungtv` (encrypted, Port 8000) – Tasten kommen an, werden aber
  meist ignoriert (1 von 5 ausgeführt). `KEY_HDMI1` wird nie ausgeführt.
  UPnP MainTVAgent2 (`http://192.168.1.76:7677/MainTVServer2/control/MainTVAgent2`, nur mit Python-urllib,
  curl wird abgewiesen): `GetCurrentExternalSource` ok (HDMI3 = ID 15, HDMI1 = ID 13),
  `SetMainTVSource` ok, holt den TV aber **nicht aus einer laufenden App** (Netflix).
  Offen: ob CEC Set Stream Path den TV aus Netflix holt.
- **Bluetooth-Tastatur an CoreELEC** (Equilibrium BleKeyboard, BLE): noch nicht gekoppelt.
  Adapter war rfkill-soft-blocked und Powered: no → `sudo rfkill unblock bluetooth; bluetoothctl power on`,
  danach `curl -X POST http://localhost:8000/bluetooth/start_advertisement` und in CoreELEC koppeln.
  Ungeprüft, ob CoreELEC auf der X4 BLE-Tastaturen (HOGP) annimmt.
- IR: Empfangen geht, Senden an den Samsung hat am 12.12. nicht reagiert (nicht untersucht).

## Code (Branch feature/hdmi-cec)
CEC-Befehlstyp inkl. select_av_input, HA-switch-Aktionen, Netzwerk-Retry, Tastenlernen, Langdruck auf
Aktivitätstasten, Setup-Seite /tools, BLE-Agent nur einmal registrieren. Migrationen bis e6a9c4d1b7f2.
Offen: Szenenwechsel wartet die komplette Endsequenz der alten Szene ab (Kodi-Ende enthält 60 s Wartezeit).

## Arbeitsweise
Ein Schritt nach dem anderen, Ergebnis abwarten. Alles Prüfbare vorher prüfen, Ungeprüftes kennzeichnen.
HA-Automationen nur nach ausdrücklicher Zustimmung ändern.
