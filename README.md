this plugin is no longer maintained (i switched to home assistant). 

if you are using the plugin and youbwant to become the maintainer, send me a message on the domoticz forum



# Domoticz VolvoRecharge Plugin
domoticz plugin for Volvo vehicles
domoticzwrapper around Volvo API (https://developer.volvocars.com/apis/) so your car sensors can be integrated into your home automation use cases.

NEW: Energy API 2.0 (had breaking changes with Energy API 1.0, so check you scripts!)


## Features

### Volvo API
- availability status (https://developer.volvocars.com/apis/connected-vehicle/v2/endpoints/commands/#get-accessibility-status)
- energy api (https://developer.volvocars.com/apis/energy/v2/endpoints/capabilities/)
- location api (https://developer.volvocars.com/apis/location/v1/overview/)
- doors, windows and lock status, including locking and unlocking of doors (https://developer.volvocars.com/apis/connected-vehicle/endpoints/doors-windows-locks/)
- tyrepressure status (https://developer.volvocars.com/apis/connected-vehicle/endpoints/tyres/)
- service status (https://developer.volvocars.com/apis/connected-vehicle/endpoints/diagnostics/#get-diagnostic-values)
- start/stop climatisation (https://developer.volvocars.com/apis/connected-vehicle/endpoints/climate/)
- Retrieve Vehicle location (https://developer.volvocars.com/apis/location/v1/endpoints/location/#get-location)
- Retrieves Vehicle warnings (https://developer.volvocars.com/apis/connected-vehicle/v2/endpoints/warnings/)
- Honk/Flash commands commands (https://developer.volvocars.com/apis/connected-vehicle/v2/endpoints/lights-sound/), this requires AAOS cars to be at least on OTA 3.3.16

### Other
- syncs SOC and charging status to ABRP (https://documenter.getpostman.com/view/7396339/SWTK5a8w)
- Estimates the number of kwh's used and charged (since the api only reports differences in battery percentage, this is only an estimation and not very accurate)
- Retrieves outsidetemp from openweather (if openweather token configured)
- Logs all trips in triplog.csv (located in the directory of the plugin), requires configuring a Google API key in the settings (https://support.google.com/googleapi/answer/6158862?hl=en)

### Devices
pls look at the above links to API for device descriptions

There are 2 devices which can send commands to the volvo
- The CarLock switch can lock and unlock your car
- The climatization switch can start and stop climatizion.  
This last switch has a very simple implementatiation. If you start climatisation the switch will go off after 30 mins. This is just a timer and during this 30 mins you can stop the climatisation which was started by the plugin. The switch will not detect climatisation status when it was started using the app or the car itself (Limitation by the API: There is no API to check for climatisation status..)

And then there are several energy devices. Since the API does not allow reading the used or charged energy, these are just estimations: If the battery percentage rises or drops, the plugin assumes charging or using and so updates the kwh devices accordingly. homecharging is assumed if the battery percentage is rising and the location is within 25 meters from home.

## Setup and Update instructions

### Installations instructions: 
- go to the plugin directory
- give the command git clone https://github.com/akamming/Domoticz_VolvoRecharge_Plugin  
- restart domoticz
- (if you don't have a volco on call account) Create a Volvo on Call Username/password, which is linked to your vehicle. (basically: install the follow on call app on your handset and follow instructions)
- follow the web authorization instructions below to register an app and create token.ini with the primary VCC API key
- Enter your username/password in the plugin config. (This seems to be depracated, currently Volvo enforces 2FA, see sector 2Factor authentication)
- Optional: 
   - Set a VIN if you connected more than one car to your volvo account. If empty the plugin will use the 1st car attached to your Volvo account
   - Set an update interval. If you don't pay Volvo for the API, you're only allowed to do 10.000 calls per day.. so make sure not to set the update interval too low. The plugin does 4 calls on every interval.
   - Set API_KEY and token of ABRP (format api_key:token) Token can be obtained from ABRP app (selecting Generic method at "live data" will give you the token). API_Key can bet obtained by contacting ABRP developer (see instructions at this link:  https://documenter.getpostman.com/view/7396339/SWTK5a8w )
   - Set a Google API Key for friendly names in the triplog
   - if in the domoticz settings the Longitude and Lattitude are correctly entered, the plugin will calculate the absolute distance to your car in km
   - if no Domoticz location is configured, distance-based sensors/logic (Distance2Home, EVCC home/public split, charged-at-home/public counters) are skipped
   - Set openweather token (can be obtained by creating an account on this url https://home.openweathermap.org/users/sign_up )
   - Copy the lua script to your scripts/dzVents/scripts editor for some basic fun with this plugin (notifying on charging status, notifying on open window status, notifying on forgot to lock)

### 2 Factor Authentication
For Volvo's new developer applications, use the browser authorization pages described
below. The existing `authorize.py` script uses the legacy Volvo login service and
does not support the new client credentials.

#### Browser authorization

Open [Volvo authorization](https://akamming.github.io/Domoticz_VolvoRecharge_Plugin/authorize.html)
after GitHub Pages has been enabled for the repository's `docs` folder. Create an
application in the [Volvo Cars Developer Portal](https://developer.volvocars.com/account/)
using the displayed callback, purpose, terms and privacy URLs, and publish it.
Enable the Connected Vehicle, Energy and Location APIs and select all available
scopes in each API; missing scopes can cause authorization or plugin errors.
These permissions may include vehicle data and control functions. The terms and
privacy pages are generic templates; the service operator must review them for
their deployment and applicable law.

Enter the application client ID, secret and primary VCC API key on the authorization
page. Sign in to Volvo in the same browser tab within 10 minutes and tick "Remember
me" if offered. Download `token.ini` into the plugin directory (or copy the displayed
contents there) and restart the plugin. No local authorization server is needed.

Authorization runs in the browser. The browser keeps credentials, PKCE verifier and
state temporarily in session storage until the callback is validated or a new login
starts; close the tab to clear an unfinished session. Credentials and the authorization
code are sent directly to Volvo's token endpoint, not to an application backend.
GitHub Pages and the browser may retain callback URLs in logs or history. Use a
trusted browser, and never commit or share credentials or `token.ini`.
On POSIX systems the plugin restricts its `token.ini` to the Domoticz process
owner when it reads or writes it. Secure the downloaded copy and any backups
separately; filesystem and platform protections can differ.

#### Alternative: standalone web authorization service

Run this standalone Python service behind an HTTPS reverse proxy:

```
python3 oauth_web.py --host 127.0.0.1 --port 8080 --public-url https://volvodomoticzplugin.arnoldkamminga.ddns.net
```

In a container, use `--host 0.0.0.0` and publish the chosen port only to the
reverse proxy. The public URL must be the external HTTPS origin without a path.
The proxy must forward `/`, `/start`, `/callback.html`, `/terms.html`, and `/privacy.html`.
Use the copyable fields for the callback URL, purpose, terms URL and privacy URL,
and publish the application with the exact displayed callback URL. Enable the
Connected Vehicle, Energy and Location APIs for the plugin. Existing applications
registered with the previous `/oauth/callback` URI must be updated or replaced
with one using the new callback URI. The `/terms.html` and `/privacy.html` pages are
generic templates; the service operator must review them for their deployment
and applicable law.

Enter the application client ID, secret and primary VCC API key on the home page.
The service requests the plugin's fixed scopes automatically. Sign in on Volvo's
site, tick "Remember me" if offered, and download `token.ini` to the plugin
directory (or copy the displayed contents there). Restart the plugin. The plugin
reads the key from the file and sends it with vehicle API requests, not OAuth
requests. For legacy token files, the Domoticz **Primary VCC API Key** setting
remains supported; if it is empty, the key saved by the old `authorize.py` is
used instead. The plugin uses the
`[OAUTH]` credentials in that file to refresh new tokens; legacy files continue
to use the legacy refresh endpoint. Reauthentication can be required when Volvo's
login session expires.

The service writes no application data to disk; credentials and authorization
state are held temporarily in memory. Configure the reverse proxy and hosting
environment not to log callback query strings, form bodies, cookies, or response
bodies: the callback URL contains an authorization code. Avoid caching pages,
request bodies, and responses. Restrict access to `token.ini`: it contains the
client secret, VCC API key and tokens, which can grant access to vehicle data and commands.
The browser and hosting environment may retain data independently of this service.

The old `authorize.py` remains available for legacy authentication only. Its
debug mode may include sensitive information; do not share its output.

### Update instructions
- go the directory of your volvo plugin
- give the "git pull" command

### Security Considerations
This is a normal domoticz plugin, so as secure as every other one. But there are 2 addtional things to consider:
- With this plugin you can lock and unlock your car, so check your if your domoticz install, especially if it's connected to the internet, if it is really secure. You don't want someone to hack your domoticz and then also have access to your car.
- The tokens for connections with your car are stored in a token.ini file in the plugin directory. Make sure this file is only accessible by the user which runs domoticz. With the tokens in this file you can lock and unlock your car, find out where the car is parked, etc...

## Supported cars

### (Semi)Electric vehicles

This car was developed for recharge cars. Every car which is supported by the Volvo Energy API should theoretically work. This support can be found here: https://developer.volvocars.com/apis/energy/v1/overview/#availability

The plugin has been reported to work for
- Volvo EX30 (although climate and (un)lock commands don't work yet)
- Volvo XC40 Pure Electric
- Volco XC40 Pure Electric Twin
- Volco C40 Pure Electric
- Volvo C40 Pure Electric Twin
- Volvo XC60 PHEV
- V60 CC -22 with B4 engine

### Non electric Vehicles

Experimental support was added for non electric cars, for which the plugin only uses  the Connected Vehicle API. Theoretically this should work for all Volvo car models model years as of 2015, but not in all countries, for details: See https://developer.volvocars.com/apis/connected-vehicle/v2/overview/#availability

If you own a non electric vehicle and the API works, pls me know by registring an "issue"

## TODO
(requires update of the API on Volvo side, but if they are there i would like to add)
- Check Climatization status 
- Open/Close Open windows
- Set Charging Limits (Amperage/Percentage)
- Start/Stop Charging
