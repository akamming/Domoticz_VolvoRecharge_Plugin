# Domoticz Volvo Recharge Plugin

> This plugin is no longer maintained: I switched to Home Assistant. If you use
> the plugin and would like to become its maintainer, please contact me on the
> Domoticz forum.

This Domoticz plugin connects Volvo vehicles to home automation through the
[Volvo Cars APIs](https://developer.volvocars.com/apis/). It was developed for
fully electric and plug-in hybrid vehicles. Available data and commands depend
on the vehicle, its software, the Volvo APIs and the permissions granted.

## Features

### Vehicle data and commands

- [Connected Vehicle API](https://developer.volvocars.com/apis/connected-vehicle/v2/overview/):
  availability, odometer, doors, windows, locks, tyres, diagnostics, engine
  status and warnings.
- [Energy API 2.0](https://developer.volvocars.com/apis/energy/v2/endpoints/capabilities/):
  battery, range and charging data for supported electric and plug-in hybrid
  vehicles. Energy API 2.0 changed the data provided by version 1.0; check any
  scripts that use the plugin's energy devices.
- [Location API](https://developer.volvocars.com/apis/location/v1/overview/):
  vehicle location and distance to home.
- Commands to lock or unlock, start or stop climatization, honk, flash, honk
  and flash, or lock with reduced guard. Not all commands are supported by
  every car. Honk and flash require at least OTA 3.3.16 on AAOS cars.
- A **Force Update** button to request an immediate sensor update.

The climatization switch only tracks commands started by this plugin. It resets
after 30 minutes; this reset does not send a stop command. You can manually
stop climatization using the switch while it is on. The switch does not detect
climatization started in the Volvo app or the car.

### Other integrations

- Optionally send vehicle telemetry to
  [A Better Routeplanner (ABRP)](https://documenter.getpostman.com/view/7396339/SWTK5a8w).
- Estimate used and charged energy from changes in battery percentage and
  battery capacity. These values are estimates, not measured energy. Charging
  is classified as home charging within 50 metres of the configured Domoticz
  location; otherwise it is classified as public charging.
- Optionally retrieve temperature and wind near the car from OpenWeather.
- Record detected trips in `triplog.csv` in the plugin directory when the
  required location, odometer and EV energy devices are available. Addresses
  default to coordinates; an optional Google Geocoding API key provides
  readable addresses.

## Getting started

### 1. Install the plugin

From your Domoticz plugins directory, run:

```sh
git clone https://github.com/akamming/Domoticz_VolvoRecharge_Plugin.git
```

You need a Volvo ID linked to your vehicle. There is no Volvo username,
password or separate 2FA setting in the plugin: Volvo handles sign-in and any
verification in the browser. If Volvo asks you to select a region, choose the
one where you created your Volvo ID.

### 2. Authorize your Volvo account

1. Open the [Volvo authorization page](https://akamming.github.io/Domoticz_VolvoRecharge_Plugin/authorize.html)
   in a trusted browser. JavaScript and HTTPS are required.
2. In the [Volvo Cars Developer Portal](https://developer.volvocars.com/account/),
   create and publish an application using the exact redirect URI shown on the
   authorization page. The page also provides a suggested purpose and terms
   and privacy URLs. Enable the Connected Vehicle, Energy and Location APIs
   and select all available scopes for each, including `energy:capability:read`
   for energy capabilities; missing scopes can cause errors.
   These permissions can include vehicle data and controls. The terms and
   privacy pages are generic templates that the service operator must review
   for their deployment and applicable law.
3. Enter the application's **client ID**, **client secret** and **primary VCC
   API key** on the authorization page. Continue to Volvo, sign in and grant
   consent in the same browser tab within 10 minutes. Select **Remember me**
   if Volvo offers it.
4. On the callback page, download `token.ini` or copy its displayed contents.
   Stop Domoticz and save the file in the plugin directory, replacing any
   existing `token.ini`. Start Domoticz again.

The file contains the OAuth credentials, tokens and VCC API key. Both the
plugin and the standalone API explorer read them from `token.ini`. Older token
files without an `[OAUTH]` section must be replaced through the browser
authorization page. Reauthorize if the Volvo login session expires or to grant
the new `energy:capability:read` scope to an existing authorization.

`python3 authorize.py` is optional: it prints the authorization link and the
directory where `token.ini` belongs. It does not start a local server.

### 3. Add and configure the hardware

After restarting Domoticz, add **Volvo Recharge (Full EV or PHEV)** on the
Domoticz Hardware page. The plugin configuration contains:

| Setting | Description |
| --- | --- |
| update interval in secs | Sensor polling interval; defaults to 900 seconds. Values below 100 seconds are adjusted to approximately 100 seconds. Each update makes several Volvo API requests, with additional requests for commands and token operations. Choose an interval appropriate for your Volvo API quota. |
| VIN (optional) | Select a vehicle linked to your Volvo ID. Leave empty to use the first vehicle returned by Volvo. |
| Openwheater API (optional) | OpenWeather API key for weather near the vehicle. [Create an account](https://home.openweathermap.org/users/sign_up). |
| ABRP apikey:token (optional) | ABRP API key and live-data token separated by a colon. Obtain the token by selecting the generic live-data method in ABRP; see the [ABRP documentation](https://documenter.getpostman.com/view/7396339/SWTK5a8w) for the API key. |
| Google Maps Token (optional) | Google Geocoding API key for readable trip addresses. This field is for Google, not a Volvo username. |
| Debug | Logging level; choose **All** when troubleshooting, taking care to protect the resulting logs. |

Set the latitude and longitude in Domoticz settings to enable distance to home,
the EVCC connected status and the home/public charged-energy split. Without a
valid Domoticz location these distance-based updates are skipped.

Check the Domoticz log and the plugin's **API Status** device if the connection
fails. For troubleshooting, set **Debug** to **All** on the Hardware page. Debug
logs can contain credentials and location data; review and redact them before
sharing, and turn debug logging off afterwards.

### Optional dzVents script

`Volvo.lua` provides example notifications. Copy it into
`domoticz/scripts/dzVents/scripts` or the Domoticz events editor, then change
the device names or IDs at the top to match your own devices before enabling it.

## Updating

Stop Domoticz, change to the plugin directory and run:

```sh
git pull
```

Start Domoticz again. If upgrading from the old authentication method, follow
the browser authorization steps above to replace `token.ini`.

## Standalone API explorer

Run `python3 volvo_api.py` from the plugin directory; it requires the Python
`requests` package. It uses the same `token.ini` as the plugin and creates
`volvo_api.ini` with default endpoints if it does not exist. That file configures
the VIN and endpoints, not credentials; any old API keys in it are ignored.

Avoid refreshing tokens from both programs at the same time: simultaneous
refreshes can conflict if Volvo rotates the refresh token. Stop the plugin while
using the explorer if necessary, then restart it to reload the latest token.

## Security and privacy

- Protect your Domoticz installation: supported commands can unlock your car,
  and the plugin can access vehicle location and other data.
- `token.ini` grants access to your vehicle and contains client credentials.
  Never share or commit it. On POSIX systems the plugin restricts its
  permissions to the Domoticz process owner when reading or writing it; protect
  downloaded copies and backups separately.
- Authorization runs in the browser, without an application backend.
  Credentials, the PKCE verifier and state are temporarily held in the tab's
  session storage; close the tab to clear an unfinished session. Credentials
  and the authorization code are sent directly to Volvo's token endpoint.
  GitHub Pages and the browser may retain callback URLs in logs or history.
  Use a trusted device and browser; private browsing does not protect against a
  compromised device or extensions.
- The optional ABRP integration currently sends telemetry, including its API
  key and token, over HTTP. Consider this before enabling it.
- The optional Google and OpenWeather integrations send vehicle coordinates to
  those providers. Trip logs and debug logs may also contain location data.

## Supported cars

Support depends on Volvo's API availability, vehicle model, software and
region. For details see the Volvo
[Connected Vehicle API](https://developer.volvocars.com/apis/connected-vehicle/v2/overview/#availability)
and [Energy API](https://developer.volvocars.com/apis/energy/v2/overview/) documentation.

The plugin has been reported to work with:

- Volvo EX30 (climate and lock/unlock commands have been reported not to work)
- Volvo XC40 Pure Electric and Pure Electric Twin
- Volvo C40 Pure Electric and Pure Electric Twin
- Volvo XC60 PHEV
- Volvo V60 CC 2022 with B4 engine

Non-electric vehicle support is experimental. The plugin skips Energy API
polling when no battery capacity is reported, but still uses the Connected
Vehicle and Location APIs. Some EV-dependent features, including trip logging,
may not work.
