#!/usr/bin/env python3
import requests
import json
import datetime
import configparser
import logging
import os
import sys
import time
import math
import urllib.parse

# Constantes voor bestandsnamen
TOKEN_FILE = "token.ini"
API_CONFIG_FILE = "volvo_api.ini"
TOKEN_URL = "https://auth.volvocars.com/realms/volvocars/protocol/openid-connect/token"
AUTHORIZE_URL = "https://akamming.github.io/Domoticz_VolvoRecharge_Plugin/authorize.html"
TIMEOUT = 60

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger(__name__)

# Globale variabelen
access_token = None
vin = None
vccapikey = None
api_commands = {}

# Standaard endpoints en methodes voor ini file
DEFAULT_ENDPOINTS = {
    "available commands": "https://api.volvocars.com/connected-vehicle/v2/vehicles/{vin}/commands",
    "command accessibility": "https://api.volvocars.com/connected-vehicle/v2/vehicles/{vin}/command-accessibility",
    "diagnostics": "https://api.volvocars.com/connected-vehicle/v2/vehicles/{vin}/diagnostics",
    "door status": "https://api.volvocars.com/connected-vehicle/v2/vehicles/{vin}/doors",
    "engine (extra)": "https://api.volvocars.com/connected-vehicle/v2/vehicles/{vin}/engine",
    "engine status": "https://api.volvocars.com/connected-vehicle/v2/vehicles/{vin}/engine-status",
    "get vehicle info": "https://api.volvocars.com/connected-vehicle/v2/vehicles/{vin}",
    "list vehicles": "https://api.volvocars.com/connected-vehicle/v2/vehicles",
    "lock vehicle": "https://api.volvocars.com/connected-vehicle/v2/vehicles/{vin}/commands/lock",
    "odometer": "https://api.volvocars.com/connected-vehicle/v2/vehicles/{vin}/odometer",
    "recharge status (energy v2)": "https://api.volvocars.com/energy/v2/vehicles/{vin}/state",
    "energy capabilities": "https://api.volvocars.com/energy/v2/vehicles/{vin}/capabilities",
    "start climatization": "https://api.volvocars.com/connected-vehicle/v2/vehicles/{vin}/commands/climatization-start",
    "stop climatization": "https://api.volvocars.com/connected-vehicle/v2/vehicles/{vin}/commands/climatization-stop",
    "tyre status": "https://api.volvocars.com/connected-vehicle/v2/vehicles/{vin}/tyres",
    "unlock vehicle": "https://api.volvocars.com/connected-vehicle/v2/vehicles/{vin}/commands/unlock",
    "vehicle location": "https://api.volvocars.com/location/v1/vehicles/{vin}/location",
    "warning status": "https://api.volvocars.com/connected-vehicle/v2/vehicles/{vin}/warnings",
    "window status": "https://api.volvocars.com/connected-vehicle/v2/vehicles/{vin}/windows"
}

DEFAULT_HTTP_METHODS = {
    "available commands": "GET",
    "command accessibility": "GET",
    "diagnostics": "GET",
    "door status": "GET",
    "engine (extra)": "GET",
    "engine status": "GET",
    "get vehicle info": "GET",
    "list vehicles": "GET",
    "lock vehicle": "POST",
    "odometer": "GET",
    "recharge status (energy v2)": "GET",
    "energy capabilities": "GET",
    "start climatization": "POST",
    "stop climatization": "POST",
    "tyre status": "GET",
    "unlock vehicle": "POST",
    "vehicle location": "GET",
    "warning status": "GET",
    "window status": "GET"
}


def create_default_api_config():
    """Maak een volvo_api.ini aan met standaard endpoints."""
    logger.info(f"{API_CONFIG_FILE} niet gevonden. Aanmaken met standaard endpoints.")
    config = configparser.ConfigParser()
    config['CAR'] = {'vin': ''}
    config['ENDPOINTS'] = {k: v for k, v in DEFAULT_ENDPOINTS.items()}
    config['HTTP_METHODS'] = {k: v for k, v in DEFAULT_HTTP_METHODS.items()}

    with open(API_CONFIG_FILE, 'w') as f:
        config.write(f)
    logger.info(f"{API_CONFIG_FILE} aangemaakt met standaard configuratie.")


def OpenTokenIni(write=False):
    descriptor = os.open(TOKEN_FILE, os.O_RDWR if write else os.O_RDONLY)
    try:
        if os.name == "posix":
            os.fchmod(descriptor, 0o600)
        return os.fdopen(descriptor, "r+" if write else "r", encoding="utf-8")
    except (OSError, ValueError):
        os.close(descriptor)
        raise


def LoadToken():
    global access_token, vccapikey

    access_token = vccapikey = None
    config = configparser.ConfigParser(interpolation=None)
    with OpenTokenIni() as file:
        config.read_file(file)
    try:
        token = config["TOKEN"]["access_token"].strip()
        refresh = config["TOKEN"]["refresh_token"].strip()
        expiry = float(config["TOKEN"]["expirytimestamp"])
        client_id = config["OAUTH"]["client_id"].strip()
        client_secret = config["OAUTH"]["client_secret"].strip()
        key = config["CREDENTIALS"]["voc_api_key"].strip()
    except (KeyError, ValueError) as error:
        raise ValueError("token.ini bevat onvolledige of ongeldige credentials") from error
    if not all((token, refresh, client_id, client_secret, key)) or not math.isfinite(expiry):
        raise ValueError("token.ini bevat onvolledige of ongeldige credentials")

    if expiry <= time.time() + 60:
        response = requests.post(
            TOKEN_URL,
            data={"grant_type": "refresh_token", "refresh_token": refresh},
            auth=(urllib.parse.quote_plus(client_id, safe="~"),
                  urllib.parse.quote_plus(client_secret, safe="~")),
            headers={"Accept": "application/json"},
            timeout=TIMEOUT,
            allow_redirects=False,
        )
        response.raise_for_status()
        if response.status_code != 200:
            raise ValueError(f"Volvo token endpoint gaf HTTP {response.status_code}")
        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError("Volvo gaf een ongeldig tokenantwoord")
        token = payload.get("access_token")
        new_refresh = payload.get("refresh_token", refresh)
        expires_in = payload.get("expires_in")
        if (not isinstance(token, str) or not token.strip()
                or not isinstance(new_refresh, str) or not new_refresh.strip()
                or isinstance(expires_in, bool) or not isinstance(expires_in, (int, float))
                or not math.isfinite(expires_in) or expires_in <= 0
                or any(c in token or c in new_refresh for c in "\r\n")):
            raise ValueError("Volvo gaf onvolledige of ongeldige tokens")
        with OpenTokenIni(write=True) as file:
            current = configparser.ConfigParser(interpolation=None)
            current.read_file(file)
            if current.get("TOKEN", "refresh_token", fallback="") != refresh:
                raise ValueError("token.ini is gelijktijdig gewijzigd; probeer opnieuw")
            current["TOKEN"] = {
                "access_token": token,
                "refresh_token": new_refresh,
                "expirytimestamp": str(time.time() + expires_in),
            }
            file.seek(0)
            file.truncate()
            current.write(file)
        logger.info("Volvo access token ververst en opgeslagen in token.ini")

    access_token, vccapikey = token, key


def LoadConfiguration():
    global vin

    LoadToken()
    if not os.path.exists(API_CONFIG_FILE):
        create_default_api_config()

    # Laad volvo_api.ini
    config = configparser.ConfigParser()
    config.optionxform = str  # behoud case voor keys in ini
    config.read(API_CONFIG_FILE)

    vin = config.get('CAR', 'vin', fallback='').strip()

    # Endpoints in dict zetten, normaliseren naar lower case keys voor consistentie
    if 'ENDPOINTS' in config and 'HTTP_METHODS' in config:
        api_commands.clear()
        for name in config['ENDPOINTS']:
            url = config['ENDPOINTS'][name]
            method = config['HTTP_METHODS'].get(name, 'GET').upper()
            api_commands[name.lower()] = (url, method)
        logger.info(f"{len(api_commands)} API endpoints geladen uit {API_CONFIG_FILE}")
    else:
        raise ValueError(f"Secties [ENDPOINTS] en/of [HTTP_METHODS] ontbreken in {API_CONFIG_FILE}")
    if not api_commands:
        raise ValueError(f"Geen API endpoints in {API_CONFIG_FILE}")


def reauthorize():
    logger.error(f"Maak een nieuwe token.ini via {AUTHORIZE_URL} en start opnieuw.")
    raise SystemExit(1)


def GetVin():
    global access_token, vin, vccapikey

    if vin:
        logger.info(f"VIN opgehaald uit configuratiebestand: {vin}")
        return True

    url = "https://api.volvocars.com/connected-vehicle/v2/vehicles"
    logger.info("Ophalen van VIN via API...")

    try:
        LoadToken()
        response = requests.get(
            url,
            headers={
                "accept": "application/json",
                "vcc-api-key": vccapikey,
                "Authorization": f"Bearer {access_token}"
            },
            timeout=TIMEOUT,
        )
        response.raise_for_status()
        vjson = response.json()

        vin = vjson["data"][0]["vin"]
        logger.info(f"VIN opgehaald via API: {vin}")

        opslaan = input("VIN niet in config. Wil je deze opslaan in volvo_api.ini? (j/n): ").strip().lower()
        if opslaan == "j":
            config = configparser.ConfigParser()
            config.read(API_CONFIG_FILE)
            if "CAR" not in config:
                config["CAR"] = {}
            config["CAR"]["vin"] = vin
            with open(API_CONFIG_FILE, "w") as configfile:
                config.write(configfile)
            logger.info(f"VIN opgeslagen in {API_CONFIG_FILE}")
        return True
    except requests.exceptions.HTTPError as e:
        if e.response.status_code == 401:
            logger.error("Access token ongeldig of verlopen (401).")
            reauthorize()
        else:
            logger.error(f"HTTP fout bij ophalen van VIN: {e}")
    except (requests.exceptions.RequestException, OSError, ValueError, KeyError, IndexError, TypeError, configparser.Error) as e:
        logger.error(f"Fout bij ophalen van VIN: {e}")
    return False


def APIcommand(name, url, method, accept="application/json"):
    global vin, vccapikey, access_token

    if not vin:
        logger.error("Geen VIN beschikbaar om API aan te roepen")
        return

    url = url.replace("{vin}", vin)
    logger.info(f"Commando: {name}")
    try:
        LoadToken()
        start = datetime.datetime.now()
        headers = {
            "accept": accept,
            "vcc-api-key": vccapikey,
            "Authorization": f"Bearer {access_token}"
        }
        if method == "GET":
            response = requests.get(url, headers=headers, timeout=TIMEOUT)
        elif method == "POST":
            response = requests.post(url, headers=headers, timeout=TIMEOUT)
        else:
            logger.error(f"HTTP methode '{method}' wordt niet ondersteund")
            return

        response.raise_for_status()
        logger.info(f"Status: {response.status_code}")
        logger.info(f"Tijd: {datetime.datetime.now() - start}")
        try:
            logger.info(f"Response:\n{json.dumps(response.json(), indent=4)}")
        except json.JSONDecodeError:
            logger.info(f"Response niet JSON:\n{response.text}")
    except requests.exceptions.HTTPError as e:
        if e.response.status_code == 401:
            logger.error("Access token ongeldig of verlopen (401).")
            reauthorize()
        else:
            logger.error(f"HTTP fout bij '{name}': {e}")
    except requests.exceptions.RequestException as error:
        logger.error(f"Fout bij '{name}': {error}")
    except (OSError, ValueError, configparser.Error) as error:
        logger.error(f"Fout bij laden of verversen van token.ini: {error}")


def show_menu():
    keys_sorted = sorted(api_commands.keys())
    # Bepaal kolombreedtes
    col1_width = max(len("Nummer"), 6)
    col2_width = max(len("Command"), max(len(k) for k in keys_sorted))
    col3_width = max(len("URL"), max(len(api_commands[k][0]) for k in keys_sorted))

    # Print header
    print()
    print(f"{'Nummer':<{col1_width}} | {'Command':<{col2_width}} | {'URL':<{col3_width}}")
    print("-" * (col1_width + col2_width + col3_width + 6))

    for i, key in enumerate(keys_sorted, 1):
        url, _ = api_commands[key]
        print(f"{i:<{col1_width}} | {key:<{col2_width}} | {url:<{col3_width}}")

    print("-" * (col1_width + col2_width + col3_width + 6))
    print("0      | Exit")

    while True:
        keuze = input("Maak je keuze: ").strip()
        if keuze == "0":
            logger.info("Programma wordt afgesloten.")
            break

        try:
            keuze_index = int(keuze) - 1
            if 0 <= keuze_index < len(keys_sorted):
                key = keys_sorted[keuze_index]
                url, method = api_commands[key]
                APIcommand(key, url, method)
                break  # na 1 commando uitvoeren stop je menu, of haal break weg om menu te herhalen
            else:
                print("Ongeldige keuze, probeer opnieuw.")
        except ValueError:
            print("Voer een getal in.")

def main():
    try:
        LoadConfiguration()
    except (OSError, ValueError, configparser.Error, requests.exceptions.RequestException) as error:
        logger.error(f"Fout bij laden of verversen van token.ini: {error}")
        reauthorize()
        return 1

    if not GetVin():
        return 1

    # Start menu
    show_menu()
    return 0


if __name__ == "__main__":
    sys.exit(main())

