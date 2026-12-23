import { AUTH_URL, SESSION_KEY, SESSION_LIFETIME, SCOPES, callbackUrl, randomUrlString, codeChallenge } from "./oauth.js";

document.querySelector("#redirect-uri").value = callbackUrl();
document.querySelector("#terms-url").value = new URL("terms.html", window.location.href).href;
document.querySelector("#privacy-url").value = new URL("privacy.html", window.location.href).href;

document.querySelectorAll("[data-copy]").forEach(button => {
    button.addEventListener("click", async () => {
        const field = document.getElementById(button.dataset.copy);
        const status = document.querySelector("#copy-status");
        try {
            await navigator.clipboard.writeText(field.value);
            status.textContent = "Copied to clipboard.";
        } catch {
            field.focus();
            field.select();
            status.textContent = "Could not copy. The text is selected for manual copying.";
        }
    });
});

document.querySelector("#authorization-form").addEventListener("submit", async event => {
    event.preventDefault();
    const error = document.querySelector("#error");
    const button = event.currentTarget.querySelector("button[type=submit]");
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
        window.location.assign(AUTH_URL + "?" + query);
    } catch (failure) {
        error.textContent = failure.message || "Could not start authorization.";
        button.disabled = false;
    }
});
