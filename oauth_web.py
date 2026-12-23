#!/usr/bin/env python3
"""Temporary Volvo OAuth authorization service; no application data is stored on disk."""

import argparse
import base64
import configparser
import hashlib
import html
import io
import json
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


AUTH_URL = "https://auth.volvocars.com/realms/volvocars/protocol/openid-connect/auth"
TOKEN_URL = "https://auth.volvocars.com/realms/volvocars/protocol/openid-connect/token"
DEFAULT_SCOPES = (
    "openid conve:vehicle_relation conve:odometer_status conve:windows_status "
    "conve:doors_status conve:tyre_status conve:warnings conve:engine_status "
    "conve:diagnostics_engine_status conve:diagnostics_workshop "
    "conve:command_accessibility conve:climatization_start_stop conve:lock "
    "conve:unlock conve:lock_status conve:honk_flash conve:commands "
    "energy:state:read location:read"
)
SESSION_LIFETIME = 600
MAX_SESSIONS = 512
MAX_BODY = 16384

COPY_SCRIPT = """
document.querySelectorAll(".copy-field button").forEach((button) => {
    button.addEventListener("click", async () => {
        const status = button.parentElement.querySelector("[role=status]");
        try {
            if (!navigator.clipboard) throw new Error("Clipboard unavailable");
            await navigator.clipboard.writeText(button.querySelector("code").textContent);
            status.textContent = "Copied to clipboard.";
        } catch (error) {
            status.textContent = "Could not copy. Select the text and copy it manually.";
        }
    });
});
"""

DOWNLOAD_SCRIPT = """
document.querySelector("#download-ini").addEventListener("click", () => {
    const status = document.querySelector("#download-status");
    try {
        const content = document.querySelector("#token-ini").value;
        const url = URL.createObjectURL(new Blob([content], {type: "text/plain;charset=utf-8"}));
        const link = document.createElement("a");
        link.href = url;
        link.download = "token.ini";
        link.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
        status.textContent = "Download started. Keep token.ini private.";
    } catch (error) {
        status.textContent = "Download failed. Copy the contents below manually.";
    }
});
"""


def copy_field(label, value):
    return f"""<div class="copy-field">
<span class="copy-label">{html.escape(label)}</span>
<button type="button" aria-label="Copy {html.escape(label, quote=True)} to clipboard">
<code>{html.escape(value)}</code>
<svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
<rect x="8" y="8" width="12" height="12" rx="2"></rect>
<path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"></path>
</svg></button><span class="copy-status" role="status" aria-live="polite"></span></div>"""


def basic_auth(client_id, client_secret):
    encoded_id = urllib.parse.quote_plus(client_id, safe="~")
    encoded_secret = urllib.parse.quote_plus(client_secret, safe="~")
    value = base64.b64encode(f"{encoded_id}:{encoded_secret}".encode()).decode()
    return "Basic " + value


def token_ini(token, client_id, client_secret, vcc_api_key):
    if not isinstance(token, dict):
        raise ValueError("Volvo did not return a valid token response.")
    access = token.get("access_token")
    refresh = token.get("refresh_token")
    expires = token.get("expires_in")
    if not isinstance(access, str) or not access or not isinstance(refresh, str) or not refresh:
        raise ValueError("Volvo did not return an access token and refresh token.")
    if isinstance(expires, bool) or not isinstance(expires, (int, float)) or expires <= 0:
        raise ValueError("Volvo did not return a valid token expiry.")
    config = configparser.ConfigParser(interpolation=None)
    config["TOKEN"] = {
        "access_token": access,
        "refresh_token": refresh,
        "expirytimestamp": str(time.time() + expires),
    }
    config["OAUTH"] = {"client_id": client_id, "client_secret": client_secret}
    config["CREDENTIALS"] = {"voc_api_key": vcc_api_key}
    output = io.StringIO()
    config.write(output)
    return output.getvalue()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def exchange_code(code, session, redirect_uri):
    body = urllib.parse.urlencode({
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "code_verifier": session["verifier"],
    }).encode()
    request = urllib.request.Request(
        TOKEN_URL,
        data=body,
        headers={
            "Authorization": basic_auth(session["client_id"], session["client_secret"]),
            "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )
    with urllib.request.build_opener(NoRedirect).open(request, timeout=30) as response:
        return json.load(response)


class OAuthServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, public_url):
        super().__init__(address, OAuthHandler)
        self.public_url = public_url
        self.redirect_uri = public_url + "/callback.html"
        self.secure_cookie = public_url.startswith("https://")
        self.sessions = {}
        self.session_lock = threading.Lock()
        self.shutdown_cleanup = threading.Event()
        self.cleanup_thread = threading.Thread(target=self.cleanup_sessions, daemon=True)
        self.cleanup_thread.start()

    def cleanup_sessions(self):
        while not self.shutdown_cleanup.wait(30):
            with self.session_lock:
                now = time.monotonic()
                for state in list(self.sessions):
                    if self.sessions[state]["expires"] <= now:
                        del self.sessions[state]

    def server_close(self):
        self.shutdown_cleanup.set()
        self.cleanup_thread.join()
        super().server_close()


class OAuthHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # Callback URLs contain authorization codes and must not enter access logs.
        return

    def send_page(self, title, content, status=200, extra_headers=(), script=None):
        nonce = secrets.token_urlsafe(16) if script else None
        script_tag = f'<script nonce="{nonce}">{script}</script>' if nonce else ""
        page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>{html.escape(title)}</title>
<style>body{{font:16px sans-serif;max-width:48rem;margin:2rem auto;padding:0 1rem}}
label,textarea,input{{display:block;box-sizing:border-box;width:100%;margin:.5rem 0 1rem}}
textarea{{min-height:12rem}} input,textarea,button{{font:inherit;padding:.5rem}}
code{{overflow-wrap:anywhere}} nav a{{margin-right:1rem}}
.copy-field{{margin:1rem 0}} .copy-label{{display:block;font-weight:bold;margin-bottom:.35rem}}
.copy-field button{{display:flex;align-items:center;justify-content:space-between;gap:1rem;
width:100%;text-align:left;background:#f6f8fa;border:1px solid #87909a;border-radius:.4rem;
cursor:pointer;color:inherit}} .copy-field button:hover{{background:#e8eef4}}
.copy-field button:focus-visible{{outline:3px solid #1769aa;outline-offset:2px}}
.copy-field svg{{flex:none}} .copy-status{{display:block;font-size:.9rem}}</style></head>
<body><nav><a href="/">Home</a><a href="/terms.html">Terms</a><a href="/privacy.html">Privacy</a></nav>
<h1>{html.escape(title)}</h1>{content}{script_tag}</body></html>""".encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        script_policy = f"; script-src 'nonce-{nonce}'" if nonce else ""
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'" + script_policy)
        for key, value in extra_headers:
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(page)

    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        path = url.path
        if path == "/":
            self.send_page("Volvo authorization", f"""
<p>In the <a href="https://developer.volvocars.com/account/" target="_blank" rel="noopener noreferrer">Volvo Cars Developer Portal</a>,
create a new application using the details below and publish it with the exact
redirect URI shown here. Click a field or its copy icon to copy its value into
Volvo's registration form.</p>
{copy_field("Redirect URI", self.server.redirect_uri)}
{copy_field("Suggested purpose", "Connect my Volvo vehicle to the Domoticz home automation system to monitor vehicle status and control supported functions.")}
{copy_field("Terms and conditions URL", self.server.public_url + "/terms.html")}
{copy_field("Privacy policy URL", self.server.public_url + "/privacy.html")}
<p>Enter your own client credentials and primary VCC API key from the Volvo portal.
The key will be included in the generated token.ini for the plugin.
Volvo will handle your login and consent.
Tick “Remember me” at Volvo if offered to extend the login session.</p>
<form method="post" action="/start">
<label>Client ID<input name="client_id" required autocomplete="off"></label>
<label>Client secret<input name="client_secret" type="password" required autocomplete="off"></label>
<label>Primary VCC API Key<input name="vcc_api_key" type="password" required autocomplete="off"></label>
<button type="submit">Continue to Volvo</button></form>
<p>The plugin uses the API key for vehicle requests, not for OAuth authorization.</p>""", script=COPY_SCRIPT)
        elif path in ("/terms.html", "/terms"):
            self.send_page("Terms and conditions", """
<p>This is an independent hobby project, provided as is and without warranty.
It is not affiliated with or endorsed by Volvo Cars.</p>
<p>Use is at your own risk. To the maximum extent permitted by applicable law,
the operator accepts no liability for loss or damage arising from use of this service.</p>
<p>You are responsible for protecting your credentials and complying with Volvo's terms.</p>""")
        elif path in ("/privacy.html", "/privacy"):
            self.send_page("Privacy", """
<p>This service uses your client credentials and VCC API key and temporarily keeps them and login
session information in server memory to complete authorization. The generated tokens
and credentials are shown to you and are not intentionally saved by the application.
Unfinished sessions expire after 10 minutes.</p>
<p>Volvo handles your login and has its own privacy policy. Your browser, server
environment or reverse proxy may retain data or logs; the operator must configure
them appropriately. Protect the resulting token.ini on your own system.</p>""")
        elif path == "/callback.html":
            if url.query:
                self.callback()
            else:
                self.send_page("Volvo authorization callback", """
<p>This page receives the authorization response from Volvo.
Start authorization from the home page.</p>""")
        else:
            self.send_page("Not found", "<p>Page not found.</p>", 404)

    def do_HEAD(self):
        url = urllib.parse.urlsplit(self.path)
        if url.path == "/callback.html" and url.query:
            self.send_page("Method not allowed", "<p>Use GET for authorization responses.</p>",
                           405, [("Allow", "GET")])
            return
        self.do_GET()

    def do_POST(self):
        if self.path != "/start":
            self.send_page("Not found", "<p>Page not found.</p>", 404)
            return
        if self.headers.get("Origin") != self.server.public_url:
            self.send_page("Invalid request", "<p>Invalid request origin. Start again from the home page.</p>", 403)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_BODY:
                raise ValueError("Invalid request size.")
            if self.headers.get_content_type() != "application/x-www-form-urlencoded":
                raise ValueError("Invalid form encoding.")
            form = urllib.parse.parse_qs(self.rfile.read(length).decode("utf-8"), max_num_fields=10)
            client_id = form.get("client_id", [""])[0].strip()
            client_secret = form.get("client_secret", [""])[0].strip()
            vcc_api_key = form.get("vcc_api_key", [""])[0].strip()
            if not client_id or not client_secret or not vcc_api_key:
                raise ValueError("Client ID, client secret and VCC API key are required.")
            if any("\n" in value or "\r" in value for value in (client_id, client_secret, vcc_api_key)):
                raise ValueError("Client credentials and VCC API key must be single-line values.")
        except (ValueError, UnicodeDecodeError) as error:
            self.send_page("Invalid request", "<p>" + html.escape(str(error)) + "</p>", 400)
            return
        state = secrets.token_urlsafe(32)
        browser = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(64)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        with self.server.session_lock:
            if len(self.server.sessions) >= MAX_SESSIONS:
                self.send_page("Service busy", "<p>Too many pending sessions. Try again later.</p>", 503)
                return
            self.server.sessions[state] = {
                "browser": browser, "client_id": client_id, "client_secret": client_secret,
                "vcc_api_key": vcc_api_key,
                "verifier": verifier, "expires": time.monotonic() + SESSION_LIFETIME,
            }
        query = urllib.parse.urlencode({
            "client_id": client_id, "redirect_uri": self.server.redirect_uri,
            "response_type": "code", "scope": DEFAULT_SCOPES, "state": state,
            "code_challenge": challenge, "code_challenge_method": "S256",
        })
        cookie = f"volvo_session={browser}; Path=/callback.html; HttpOnly; SameSite=Lax; Max-Age={SESSION_LIFETIME}"
        if self.server.secure_cookie:
            cookie += "; Secure"
        self.send_response(303)
        self.send_header("Location", AUTH_URL + "?" + query)
        self.send_header("Set-Cookie", cookie)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def callback(self):
        try:
            params = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query, max_num_fields=20)
        except ValueError:
            self.send_page("Invalid request", "<p>Invalid authorization response.</p>", 400)
            return
        state = params.get("state", [""])[0]
        jar = cookies.SimpleCookie()
        try:
            jar.load(self.headers.get("Cookie", ""))
        except cookies.CookieError:
            pass
        browser = jar["volvo_session"].value if "volvo_session" in jar else ""
        with self.server.session_lock:
            session = self.server.sessions.get(state)
            if not session or session["expires"] <= time.monotonic() or not secrets.compare_digest(session["browser"], browser):
                session = None
            else:
                del self.server.sessions[state]
        clear_cookie = "volvo_session=; Path=/callback.html; HttpOnly; SameSite=Lax; Max-Age=0"
        if self.server.secure_cookie:
            clear_cookie += "; Secure"
        headers = [("Set-Cookie", clear_cookie)]
        if session is None:
            self.send_page("Authorization failed", "<p>Invalid or expired session. Start again.</p>", 400, headers)
            return
        if params.get("error"):
            self.send_page("Authorization failed", "<p>Volvo denied or cancelled authorization. Start again.</p>", 400, headers)
            return
        code = params.get("code", [""])[0]
        if not code:
            self.send_page("Authorization failed", "<p>Volvo did not return an authorization code.</p>", 400, headers)
            return
        try:
            token = exchange_code(code, session, self.server.redirect_uri)
            ini = token_ini(token, session["client_id"], session["client_secret"], session["vcc_api_key"])
        except urllib.error.HTTPError as error:
            self.send_page("Authorization failed", f"<p>Volvo's token endpoint returned HTTP {error.code}. Check the client credentials and retry.</p>", 502, headers)
            return
        except (urllib.error.URLError, TimeoutError, ValueError, TypeError, json.JSONDecodeError):
            self.send_page("Authorization failed", "<p>Could not retrieve valid tokens from Volvo. Try again.</p>", 502, headers)
            return
        self.send_page("Authorization complete", f"""
<p>Download <code>token.ini</code> into the plugin directory, or copy the entire content below.
It contains secret credentials and grants access to your vehicle: protect it and do not share it.
Restart the plugin.</p>
<button type="button" id="download-ini">Download token.ini</button>
<span id="download-status" role="status" aria-live="polite"></span>
<textarea id="token-ini" readonly spellcheck="false" aria-label="token.ini">{html.escape(ini)}</textarea>""", 200, headers, script=DOWNLOAD_SCRIPT)


def main():
    parser = argparse.ArgumentParser(description="Volvo OAuth token.ini generator")
    parser.add_argument("--host", default="127.0.0.1", help="Listening address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8080, help="Listening port (default: 8080)")
    parser.add_argument("--public-url", required=True, help="External HTTPS origin, without a path")
    args = parser.parse_args()
    public = urllib.parse.urlsplit(args.public_url)
    if (public.scheme not in ("http", "https") or not public.hostname or public.username
            or public.password or public.path not in ("", "/") or public.query or public.fragment):
        parser.error("--public-url must be an origin such as https://example.com")
    if public.scheme != "https" and public.hostname not in ("localhost", "127.0.0.1", "::1"):
        parser.error("--public-url must use HTTPS except for local testing")
    url = urllib.parse.urlunsplit((public.scheme, public.netloc, "", "", ""))
    with OAuthServer((args.host, args.port), url) as server:
        print(f"Listening on {args.host}:{args.port}; public URL: {url}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
