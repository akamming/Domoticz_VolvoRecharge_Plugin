import { AUTH_URL, SESSION_KEY, SESSION_LIFETIME, SCOPES, callbackUrl, randomUrlString, codeChallenge } from "./oauth.js";

document.querySelector("#redirect-uri").textContent = callbackUrl();
document.querySelector("#terms-url").textContent = new URL("terms.html", window.location.href).href;
document.querySelector("#privacy-url").textContent = new URL("privacy.html", window.location.href).href;

document.querySelectorAll("[data-copy]").forEach(button => {
    button.addEventListener("click", async () => {
        const field = button.querySelector("code");
        const status = button.parentElement.querySelector("[role=status]");
        try {
            await navigator.clipboard.writeText(field.textContent);
            status.textContent = "Copied to clipboard.";
        } catch {
            const range = document.createRange();
            range.selectNodeContents(field);
            const selection = window.getSelection();
            selection.removeAllRanges();
            selection.addRange(range);
            status.textContent = "Could not copy. Copy the selected text manually.";
        }
    });
});

document.querySelector("#authorization-form").addEventListener("submit", async event => {
    event.preventDefault();
    const error = document.querySelector("#error");
    const button = event.currentTarget.querySelector("button[type=submit]");
    let sessionStored = false;
    button.disabled = true;
    error.textContent = "";
    try {
        const clientId = document.querySelector("#client-id").value.trim();
        const clientSecret = document.querySelector("#client-secret").value.trim();
        const vccApiKey = document.querySelector("#vcc-api-key").value.trim();
        if ([clientId, clientSecret, vccApiKey].some(value => !value || /[\r\n]/.test(value))) {
            throw new Error("Client ID, client secret and VCC API key must be nonempty single-line values.");
        }
        if (!window.isSecureContext || !crypto.subtle) {
            throw new Error("A secure HTTPS connection is required.");
        }
        sessionStorage.removeItem(SESSION_KEY);
        const state = randomUrlString(32);
        const verifier = randomUrlString(64);
        const redirectUri = callbackUrl();
        const challenge = await codeChallenge(verifier);
        const query = new URLSearchParams({
            client_id: clientId, redirect_uri: redirectUri, response_type: "code",
            scope: SCOPES, state, code_challenge: challenge, code_challenge_method: "S256",
        });
        sessionStorage.setItem(SESSION_KEY, JSON.stringify({
            state, verifier, clientId, clientSecret, vccApiKey, redirectUri,
            expires: Date.now() + SESSION_LIFETIME,
        }));
        sessionStored = true;
        document.querySelector("#client-secret").value = "";
        document.querySelector("#vcc-api-key").value = "";
        window.location.assign(AUTH_URL + "?" + query);
    } catch (failure) {
        try {
            if (sessionStored) sessionStorage.removeItem(SESSION_KEY);
            error.textContent = failure.message || "Could not start authorization.";
        } catch {
            error.textContent = "Could not clear the authorization session. Close this tab and start again.";
        }
        button.disabled = false;
    }
});
