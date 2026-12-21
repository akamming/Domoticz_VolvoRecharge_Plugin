# Volvo API Endpoints - Vergelijking Domoticz vs Home Assistant

## Home Assistant (volvocarsapi library)

**Base URL:** `https://api.volvocars.com`

### Connected Vehicle Endpoints (v2)
```
GET  /connected-vehicle/v2/vehicles                                      → List vehicles / Get vehicle details
GET  /connected-vehicle/v2/vehicles/{vin}/brakes                         → Get brakes status
GET  /connected-vehicle/v2/vehicles/{vin}/command-accessibility          → Get command availability
GET  /connected-vehicle/v2/vehicles/{vin}/commands                       → Get available commands
GET  /connected-vehicle/v2/vehicles/{vin}/diagnostics                    → Get diagnostics
GET  /connected-vehicle/v2/vehicles/{vin}/doors                          → Get doors status
GET  /connected-vehicle/v2/vehicles/{vin}/engine                         → Get engine warnings
GET  /connected-vehicle/v2/vehicles/{vin}/engine-status                  → Get engine status
GET  /connected-vehicle/v2/vehicles/{vin}/fuel                           → Get fuel status
GET  /connected-vehicle/v2/vehicles/{vin}/odometer                       → Get odometer
GET  /connected-vehicle/v2/vehicles/{vin}/statistics                     → Get statistics
GET  /connected-vehicle/v2/vehicles/{vin}/tyres                          → Get tyre states
GET  /connected-vehicle/v2/vehicles/{vin}/warnings                       → Get warnings
GET  /connected-vehicle/v2/vehicles/{vin}/windows                        → Get window states
POST /connected-vehicle/v2/vehicles/{vin}/commands/{command}             → Execute command
```

### Energy Endpoints
```
GET  /energy/v1/vehicles/{vin}/recharge-status                          → Get recharge status (v1)
GET  /energy/v2/vehicles/{vin}/state                                     → Get energy state (v2)
GET  /energy/v2/vehicles/{vin}/capabilities                              → Get energy capabilities (v2)
```

### Location Endpoints
```
GET  /location/v1/vehicles/{vin}/location                               → Get vehicle location
```

### Status Endpoint
```
GET  https://public-developer-portal-bff.weu-prod.ecpaz.volvocars.biz/api/v1/backend-status
                                                                         → Check API status
```

---

## Domoticz VolvoRecharge Plugin

### Base URL
- `https://api.volvocars.com` (for connected-vehicle, energy, location endpoints)

### Configureerbare Endpoints (volvo_api.ini)

**Connected Vehicle (v2):**
```
available commands         → /connected-vehicle/v2/vehicles/{vin}/commands
command accessibility      → /connected-vehicle/v2/vehicles/{vin}/command-accessibility
diagnostics               → /connected-vehicle/v2/vehicles/{vin}/diagnostics
door status               → /connected-vehicle/v2/vehicles/{vin}/doors
engine (extra)            → /connected-vehicle/v2/vehicles/{vin}/engine
engine status             → /connected-vehicle/v2/vehicles/{vin}/engine-status
get vehicle info          → /connected-vehicle/v2/vehicles/{vin}
list vehicles             → /connected-vehicle/v2/vehicles
lock vehicle              → /connected-vehicle/v2/vehicles/{vin}/commands/lock (POST)
odometer                  → /connected-vehicle/v2/vehicles/{vin}/odometer
start climatization       → /connected-vehicle/v2/vehicles/{vin}/commands/climatization-start (POST)
stop climatization        → /connected-vehicle/v2/vehicles/{vin}/commands/climatization-stop (POST)
tyre status               → /connected-vehicle/v2/vehicles/{vin}/tyres
unlock vehicle            → /connected-vehicle/v2/vehicles/{vin}/commands/unlock (POST)
warning status            → /connected-vehicle/v2/vehicles/{vin}/warnings
window status             → /connected-vehicle/v2/vehicles/{vin}/windows
```

**Energy:**
```
recharge status (energy v2) → /energy/v2/vehicles/{vin}/state (GET)
energy capabilities         → /energy/v2/vehicles/{vin}/capabilities (GET)
```

**Location:**
```
vehicle location → /location/v1/vehicles/{vin}/location (GET)
```

### Special Endpoint for VIN Retrieval
```
GET  /extended-vehicle/v1/vehicles                                       → Get VIN list
```
_Note: This endpoint is used by volvo_api.py's GetVin() function but not exposed in volvo_api.ini_

---

## Key Differences

| Feature | Domoticz Plugin | Home Assistant |
|---------|-----------------|-----------------|
| **VIN Retrieval** | `/extended-vehicle/v1/vehicles` | Not exposed in public library |
| **Configuration** | Configureerbaar via `volvo_api.ini` | Fixed in code |
| **Recharge Status** | Supports v1 (`/energy/v1/`) and v2 (`/energy/v2/`) | Supports both via separate methods |
| **Energy v1** | Configureerbaar | `async_get_recharge_status()` |
| **Energy v2** | Configureerbaar | `async_get_energy_state()` |
| **Command Execution** | Generic via `{vin}/commands/{command}` | Type-specific methods |
| **Brakes Status** | ❌ Not included | ✅ `async_get_brakes_status()` |

---

## Important Notes

1. **Extended Vehicle Endpoint (`/extended-vehicle/v1/vehicles`)**: 
   - Used by Domoticz plugin for VIN discovery
   - Not visible in Home Assistant's volvocarsapi library
   - Alternative: HA uses `/connected-vehicle/v2/vehicles` with same response

2. **Configurability**: 
   - Domoticz plugin makes all endpoints configurable via INI file
   - Home Assistant has fixed endpoints in code
   - This allows Domoticz plugin to adapt to API changes more easily

3. **Commands**:
   - Domoticz: Generic endpoint `{vin}/commands/{command}` with POST
   - Examples: `lock`, `unlock`, `climatization-start`, `climatization-stop`

4. **API Headers Required**:
   - `Authorization: Bearer {access_token}`
   - `vcc-api-key: {api_key}`
   - `Accept: application/json`
   - `Content-Type: application/json` (for POST requests)

5. **Scopes Required**:
   - See authorize.py for full list of scopes used during OAuth2 flow
   - Different endpoints require different scopes

---

## OAuth2 Endpoints (Used in authorize.py)

```
Authorization:  https://volvoid.eu.volvocars.com/as/authorization.oauth2
Token:          https://volvoid.eu.volvocars.com/as/token.oauth2
Redirect URI:   vca://www.volvocars.com/l/vca/oauth/callback
```

**Client ID:** `mo2qy9h_10`

---

## Sources

- **Home Assistant Integration:** 
  - https://github.com/thomasddn/volvo-cars-api (volvocarsapi library)
  - https://github.com/home-assistant/core/tree/dev/homeassistant/components/volvo

- **Domoticz Plugin:**
  - authorize.py: OAuth2 authentication flow
  - volvo_api.py: API endpoint definitions and configuration

