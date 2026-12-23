import { TOKEN_URL, SESSION_KEY, callbackUrl, basicAuth, tokenIni } from "./oauth.js";

const status = document.querySelector("#status");
const params = new URLSearchParams(window.location.search);
const hasResponse = window.location.search !== "";
history.replaceState(null, "", window.location.pathname);

async function completeAuthorization() {
    if (!hasResponse) {
        status.textContent = "This page receives the authorization response from Volvo. Start from the authorization page.";
        return;
    }
    const state = params.get("state");
    if (!state || params.getAll("state").length !== 1 || params.getAll("code").length > 1 ||
        params.getAll("error").length > 1) {
        throw new Error("Invalid authorization response. Start again.");
    }
    const stored = sessionStorage.getItem(SESSION_KEY);
    let session;
    try {
        session = JSON.parse(stored);
    } catch {
        throw new Error("Invalid or expired session. Start again.");
    }
    if (session && (typeof session.expires !== "number" || session.expires <= Date.now())) {
        sessionStorage.removeItem(SESSION_KEY);
        throw new Error("Invalid or expired session. Start again in the same browser tab.");
    }
    if (!session || session.state !== state || session.redirectUri !== callbackUrl()) {
        throw new Error("Invalid or expired session. Start again in the same browser tab.");
    }
    sessionStorage.removeItem(SESSION_KEY);
    if (params.has("error")) {
        const hiddenParameters = new Set([
            "state", "session_state", "code", "access_token", "refresh_token",
            "id_token", "client_secret", "code_verifier",
        ]);
        const details = Array.from(params)
            .filter(([name]) => !hiddenParameters.has(name.toLowerCase()))
            .map(([name, value]) => JSON.stringify(name) + ": " + JSON.stringify(value));
        document.querySelector("#error-parameters").textContent = details.join("\n");
        document.querySelector("#error-details").hidden = false;
        throw new Error("Volvo denied or cancelled authorization. Start again.");
    }
    const code = params.get("code");
    if (!code) {
        throw new Error("Volvo did not return an authorization code. Start again.");
    }
    status.textContent = "Retrieving tokens from Volvo...";
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 30000);
    let response;
    try {
        response = await fetch(TOKEN_URL, {
            method: "POST",
            headers: {
                Authorization: basicAuth(session.clientId, session.clientSecret),
                Accept: "application/json",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            body: new URLSearchParams({
                grant_type: "authorization_code", code, redirect_uri: session.redirectUri,
                code_verifier: session.verifier,
            }),
            credentials: "omit", cache: "no-store", redirect: "error", signal: controller.signal,
        });
        if (!response.ok) {
            throw new Error("Volvo's token endpoint returned HTTP " + response.status + ". Check the client credentials and start again.");
        }
        const token = await response.json();
        document.querySelector("#token-ini").value = tokenIni(token, session);
    } finally {
        clearTimeout(timeout);
    }
    status.textContent = "Authorization complete.";
    document.querySelector("#result").hidden = false;
}

document.querySelector("#download-ini").addEventListener("click", () => {
    const downloadStatus = document.querySelector("#download-status");
    try {
        const content = document.querySelector("#token-ini").value;
        const url = URL.createObjectURL(new Blob([content], {type: "text/plain;charset=utf-8"}));
        const link = document.createElement("a");
        link.href = url;
        link.download = "token.ini";
        link.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
        downloadStatus.textContent = "Download started. Keep token.ini private.";
    } catch {
        downloadStatus.textContent = "Download failed. Copy the contents below manually.";
    }
});

document.querySelector("#close-window").addEventListener("click", () => {
    window.close();
    document.querySelector("#close-status").textContent =
        "If the window did not close, close this tab or private window manually.";
});

completeAuthorization().catch(error => {
    status.textContent = error.message || "Could not retrieve valid tokens from Volvo. Start again.";
});
