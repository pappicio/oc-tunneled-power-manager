# OC Tunneled Power Manager

The [OpenCreator Power Manager](https://github.com/pappicio/opencreator_power_manager) for the **SBC** (Raspberry, Radxa, Orange Pi...)
of a Creator 5: it switches and automates smart plugs, relays, strips and hosts from one web page, with safe automatic OFF after
printing, triggers (macro called / printer event -> action on a device), energy and cost of each print. All in Python, standard
library only: nothing runs on the printer, nothing to compile.

> **Disclaimer**
>
> This plugin is provided "as is", without warranty of any kind, express or implied. Whoever installs or uses it does so entirely at
> their own risk and under their own full responsibility. To the maximum extent permitted by law, the author accepts no
> liability of any kind for any damage, loss or injury, direct or indirect, to the printer, to prints, to property, to data or
> to people, arising from installing it, using it or not being able to use it. By installing it you accept these terms.

```sh
oc-plugin install https://github.com/pappicio/oc-tunneled-power-manager
```

Page: `http://<SBC IP>:8890/`, also in the menu of Mainsail. Nothing is added to Moonraker.

## Printer or SBC?

| | on the printer | on the SBC (this one) |
|---|---|---|
| Works in SoC and in tunneled mode | yes | yes, it follows the Klipper in use |
| Switches the plug of the printer off | yes | yes |
| **Switches the plug of the printer on again** | no: it is off too | **yes** |
| Shuts the SBC down, then cuts its plug | yes | no: it runs there |

**One is enough**: the installer stops if the printer already has its own. Before stopping it copies devices, triggers and energy
history here, so to move it: install it here (it stops), `oc-plugin remove opencreator_power_manager` on the printer, install it here
again. **Passwords and tokens are not copied**: the installer lists the devices where they must be typed again.

## Supported devices and protocols

| Protocol | What it controls | Notes |
|---|---|---|
| Tasmota | Tasmota plugs/relays | HTTP, optional user/password |
| Shelly | Gen1 and Gen2/Gen3 | HTTP (also "Shelly HTTP" for custom URLs) |
| ESPHome | ESPHome switches | web_server REST |
| Home Assistant | any switch/light/... entity | REST + long-lived token |
| MQTT | anything on a broker | built-in client, MQTT 3.1.1, **no TLS**; command/state topics and payloads are yours |
| **Zigbee2MQTT** | Zigbee plugs | via the MQTT broker, topic `<base>/<name>/set` with `{"state":"ON"}` |
| **openHAB** | any item | REST, optional token or user/password |
| **Domoticz** | any switch (idx) | JSON API, optional user/password |
| **ioBroker** | any state | `simple-api` adapter |
| **Sonoff DIY** | Sonoff in DIY mode | local HTTP (port 8081), no cloud |
| TP-Link Kasa | HS1xx/HS3xx | legacy local protocol (older firmware only) |
| Philips Hue | light or group | bridge API v1, application key |
| Samsung SmartThings | any device | **cloud API** (token); the only cloud protocol |
| HomeSeer, Loxone | by reference/output | untested |
| WLED | a WLED controller | on/off through its JSON API |
| HTTP / webhook | anything with URLs | your own ON, OFF and status URLs |
| **Klipper macros** | whatever your macros do | pick the ON and OFF macro from the list read from Klipper (e.g. the macros that already switch your ESPHome plug); optional status object |
| **Klipper object** | `output_pin`, `fan_generic` | e.g. a relay on an MCU pin (SET_PIN / SET_FAN_SPEED) |
| **Existing Moonraker power device** | GPIO / RF / USB hub | only if *you* already defined it in `moonraker.conf`; the plugin just switches it by name, with its own protection. It never creates one |
| **Wake-on-LAN** | PC, NAS, SBC | **ON only** (magic packet); optional status check (host + TCP port) |
| **Shut down host** | another LAN host, not this SBC | **OFF only**: clean `/machine/shutdown` through that host's Moonraker. Refused while that host is printing |

Only LAN addresses are accepted (plus the fixed SmartThings host). "Test" reads the real state of the device before you save the automation.

---

## Devices page

For each device:

- **Enabled**, label, protocol and its fields (macro fields are drop-down lists filled from Klipper).
- **Automation mode**: manual · ON at print start · OFF after print · both.
- **At startup**: none / ON / OFF. Careful: OFF on the plug that powers the printer itself switches it off after every boot.
- **Print start**: action and optional hotend/bed thresholds to wait for.
- **After print**: action, delay, hotend threshold (and bed, if "use bed" is on). OFF happens only once everything is cooler than the thresholds (default 50 °C).
- **Protect OFF**, hotend/bed thresholds, "use bed".
- **Energy** (optional): see below.
- Manual **ON / OFF / Refresh** buttons.

All ON actions run before any OFF action. A failed automatic OFF is retried with a growing delay (up to 5 minutes).

## Triggers

A trigger runs ON or OFF on a saved device, with an optional delay, when:

- **a macro is called.** One line, `{action_respond_info("OCPM:<device_id>:ON")}`, is added to the `gcode:` block of the macro, at the
  start or at the end; it only prints a note in the console, and Power Manager waits for that note.
- **a printer event happens**: print started, paused, resumed, cancelled, complete, error; homing complete; Klipper error; printer idle.

The line is written in the config of **both machines**, through their Moonraker. The one of the printer is off in tunneled mode: there it
goes through the [API Server](https://github.com/pappicio/api-server) of the printer (1.24.5 or newer), so it is ready before the next
switch. With an older one, or with the printer off, the page says so and the line is written later by itself. Klipper is restarted where it is in use (after the print,
if one is running), and the change is undone if it does not start again; the other one reads the line when it starts. A `.ocpm.bak`
copy stays next to every edited file. Files of the plugins (`plugins/`) and backup folders are never touched. Macros with G-code on
the `gcode:` line itself are refused. Deleting the trigger or the device, or removing the plugin, removes the line.

## OFF safety

With **Protect OFF** (default), any OFF is refused when:
- Moonraker is unreachable;
- the print state is printing, paused or unknown;
- a detected hotend (or the bed, if enabled) is above its threshold or has a target set.

The check is done on the saved settings, so it cannot be bypassed from the web API (cross-origin and non-JSON requests are rejected). Limit: it cannot stop commands that do not go through this plugin (console, other plugins, the plug's own app).

## Energy

Each device can read its own cumulative meter (HTTP) or a Moonraker sensor. The meter is read only at print start and print end; kWh and cost (your price per kWh and currency) are stored per device.

## What it installs or checks

The OpenCreator plugins work together, so installing or updating any of them checks that these are present on both
machines, and installs the missing ones:

| Machine | Plugin | What it is for |
|---|---|---|
| Creator 5 | [api-server](https://github.com/pappicio/api-server) | dashboard of the Creator, SoC / tunneled switch, sync with the SBC |
| SBC | [oc-tunneled-mode-monitor](https://github.com/pappicio/oc-tunneled-mode-monitor) | dashboard of the SBC, SoC / tunneled switch, sync with the Creator |

The two machines find each other with OpenCreator's own link ([oc-plugin link](https://opencreatorcfw.github.io/cfw/rpi-klipper/link/)): mDNS is not needed any more. The plugins opencreator-mdns and oc-tunneled-mdns are removed when all the plugins on both machines are up to date.

For itself, this plugin also installs or checks:

- one line in the macros chosen as triggers, on the SBC and on the printer (only when you save a trigger)
- the Mainsail menu entry of the SBC

- After `oc-plugin link` nothing asks for a password. Without the link the installer asks user, SSH port and password of the
  other machine; the password goes to `ssh` only and is not stored.
- **An update asks nothing** when everything is there. During a print nothing is installed on the other machine.
- **Uninstalling** removes only this plugin, never the ones in the table.

## Files

- Settings, triggers, energy: `~/printer_data/oc_power_manager_data` (kept when the plugin is removed; only the user can read them)
- Log: `oc-plugin logs oc-tunneled-power-manager`

## On the touchscreen

With [HappyScreen](https://opencreatorcfw.github.io/happyscreen/) 0.8.0 or newer the printer's touchscreen can have a **Power Manager**
page. Turn on **Add to HappyScreen** in the settings page and tick the devices to show; both are saved at once. It is off until you
want it. On the screen: **Settings**, **HappyPlugins**, or hold a widget on the home screen and add **Power**.

- Turning a device **off takes two taps**. The protections are the same as here: not during a print, not with a hot nozzle, and the
  screen says why.
- Only the ticked devices can be switched from there. Their state is asked only while the page is open.
- The choice is kept on the printer, so it is the same for this plugin and for opencreator_power_manager.
- The page talks with this plugin through Moonraker, never through Klipper. The API Server of the printer (1.24.11 or newer) puts it
  there and takes it away.

## Honest limits

- Tested with simulated devices and two simulated machines, not with every real device. HomeSeer and Loxone are untested.
- Kasa: older firmware only. MQTT: no TLS.
- **Protect OFF** needs an answer from Klipper: if the printer is already without power, OFF is refused and ON works.
- Tests: `python3 tests/test_power.py` and `python3 tests/test_two_machines.py`.
