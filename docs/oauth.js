export const AUTH_URL = "https://auth.volvocars.com/realms/volvocars/protocol/openid-connect/auth";
export const TOKEN_URL = "https://auth.volvocars.com/realms/volvocars/protocol/openid-connect/token";
export const SESSION_KEY = "volvo-oauth-session";
export const SESSION_LIFETIME = 600000;
export const SCOPES = "openid conve:vehicle_relation conve:odometer_status conve:windows_status " +
    "conve:doors_status conve:tyre_status conve:warnings conve:engine_status " +
    "conve:diagnostics_engine_status conve:diagnostics_workshop " +
    "conve:command_accessibility conve:climatization_start_stop conve:lock " +
    "conve:unlock conve:lock_status conve:honk_flash conve:commands " +
    "energy:state:read energy:capability:read location:read";

export function callbackUrl() {
    return new URL("callback.html", window.location.href).href;
}

function base64Url(bytes) {
    return btoa(String.fromCharCode(...bytes)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export function randomUrlString(length) {
    return base64Url(crypto.getRandomValues(new Uint8Array(length)));
}

export async function codeChallenge(verifier) {
    const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier));
    return base64Url(new Uint8Array(digest));
}

function formEncode(value) {
    return encodeURIComponent(value).replace(/[!'()*]/g, c =>
        "%" + c.charCodeAt(0).toString(16).toUpperCase()).replace(/%20/g, "+");
}

export function basicAuth(clientId, clientSecret) {
    return "Basic " + btoa(formEncode(clientId) + ":" + formEncode(clientSecret));
}

export function tokenIni(token, session) {
    if (!token || typeof token.access_token !== "string" || !token.access_token ||
        typeof token.refresh_token !== "string" || !token.refresh_token ||
        typeof token.expires_in !== "number" || !Number.isFinite(token.expires_in) || token.expires_in <= 0 ||
        /[\r\n]/.test(token.access_token) || /[\r\n]/.test(token.refresh_token)) {
        throw new Error("Volvo did not return valid tokens and expiry.");
    }
    return "[TOKEN]\naccess_token = " + token.access_token +
        "\nrefresh_token = " + token.refresh_token +
        "\nexpirytimestamp = " + (Date.now() / 1000 + token.expires_in) +
        "\n\n[OAUTH]\nclient_id = " + session.clientId +
        "\nclient_secret = " + session.clientSecret +
        "\n\n[CREDENTIALS]\nvoc_api_key = " + session.vccApiKey + "\n";
}
