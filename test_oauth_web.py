import configparser
import html
import http.client
import importlib
import io
import json
import os
import stat
import sys
import tempfile
import threading
import time
import types
import unittest
import urllib.parse
from html.parser import HTMLParser
from pathlib import Path
from unittest import mock

import oauth_web


class CopyFieldParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.fields = {}
        self.label = None
        self.in_code = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "button" and attrs.get("aria-label", "").startswith("Copy "):
            self.label = attrs["aria-label"]
            self.fields[self.label] = ""
        elif tag == "code" and self.label:
            self.in_code = True

    def handle_data(self, data):
        if self.in_code:
            self.fields[self.label] += data

    def handle_endtag(self, tag):
        if tag == "code":
            self.in_code = False
        elif tag == "button":
            self.label = None


class TokenIniParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_textarea = False
        self.value = ""

    def handle_starttag(self, tag, attrs):
        if tag == "textarea" and dict(attrs).get("id") == "token-ini":
            self.in_textarea = True

    def handle_data(self, data):
        if self.in_textarea:
            self.value += data

    def handle_endtag(self, tag):
        if tag == "textarea":
            self.in_textarea = False


class OAuthWebTests(unittest.TestCase):
    def setUp(self):
        self.server = oauth_web.OAuthServer(("127.0.0.1", 0), "http://127.0.0.1")
        self.origin = "http://127.0.0.1:" + str(self.server.server_port)
        self.server.public_url = self.origin
        self.server.redirect_uri = self.origin + "/callback.html"
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def request(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        result = response.status, dict(response.getheaders()), response.read().decode()
        connection.close()
        return result

    def start(self):
        body = urllib.parse.urlencode({
            "client_id": "vid-test", "client_secret": "secret%20&", "vcc_api_key": "key%20&=",
        })
        return self.request("POST", "/start", body, {
            "Origin": self.origin,
            "Content-Type": "application/x-www-form-urlencoded",
        })

    def test_home_shows_registration_information(self):
        status, headers, content = self.request("GET", "/")
        self.assertEqual(status, 200)
        fields = CopyFieldParser()
        fields.feed(content)
        self.assertEqual(fields.fields, {
            "Copy Redirect URI to clipboard": self.origin + "/callback.html",
            "Copy Suggested purpose to clipboard": "Connect my Volvo vehicle to the Domoticz home automation system to monitor vehicle status and control supported functions.",
            "Copy Terms and conditions URL to clipboard": self.origin + "/terms.html",
            "Copy Privacy policy URL to clipboard": self.origin + "/privacy.html",
        })
        self.assertNotIn('name="scope"', content)
        self.assertNotIn(oauth_web.DEFAULT_SCOPES, content)
        self.assertIn('href="https://developer.volvocars.com/account/" target="_blank" rel="noopener noreferrer"', content)
        self.assertIn("publish it with the exact", content)
        self.assertIn("Primary VCC API Key", content)
        self.assertIn('name="vcc_api_key" type="password" required', content)
        self.assertIn("script-src 'nonce-", headers["Content-Security-Policy"])

    def test_registration_pages_support_get_and_head(self):
        for path in ("/", "/terms.html", "/privacy.html", "/callback.html", "/terms", "/privacy"):
            with self.subTest(path=path):
                self.assertEqual(self.request("GET", path)[0], 200)
                status, _, body = self.request("HEAD", path)
                self.assertEqual(status, 200)
                self.assertEqual(body, "")
        self.assertEqual(self.request("GET", "/callback.html?code=invalid")[0], 400)
        self.assertEqual(self.request("HEAD", "/callback.html?code=invalid")[0], 405)

    def test_oauth_round_trip_and_one_use_session(self):
        status, headers, _ = self.start()
        self.assertEqual(status, 303)
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(headers["Location"]).query)
        self.assertEqual(query["redirect_uri"], [self.server.redirect_uri])
        self.assertEqual(query["code_challenge_method"], ["S256"])
        self.assertEqual(query["scope"], [oauth_web.DEFAULT_SCOPES])
        self.assertNotIn("key%20", headers["Location"])
        state = query["state"][0]
        cookie = headers["Set-Cookie"].split(";", 1)[0]
        self.assertIn("Path=/callback.html", headers["Set-Cookie"])
        path = "/callback.html?" + urllib.parse.urlencode({"state": state, "code": "test-code"})
        self.assertEqual(self.request("GET", path)[0], 400)
        token = {"access_token": "access", "refresh_token": "refresh", "expires_in": 300}
        with mock.patch.object(oauth_web, "exchange_code", return_value=token) as exchange:
            status, response_headers, content = self.request("GET", path, headers={"Cookie": cookie})
        self.assertEqual(status, 200)
        self.assertEqual(response_headers["Cache-Control"], "no-store")
        self.assertIn("secret%20&amp;", content)
        self.assertIn("refresh_token = refresh", html.unescape(content))
        parser = TokenIniParser()
        parser.feed(content)
        config = configparser.ConfigParser(interpolation=None)
        config.read_string(parser.value)
        self.assertEqual(config["CREDENTIALS"]["voc_api_key"], "key%20&=")
        self.assertEqual(config["OAUTH"]["client_secret"], "secret%20&")
        self.assertIn('id="download-ini"', content)
        self.assertIn("script-src 'nonce-", response_headers["Content-Security-Policy"])
        self.assertEqual(exchange.call_args.args[0], "test-code")
        self.assertEqual(self.request("GET", path, headers={"Cookie": cookie})[0], 400)
        self.assertFalse(self.server.sessions)

    def test_submitted_scope_cannot_change_requested_permissions(self):
        body = urllib.parse.urlencode({
            "client_id": "id", "client_secret": "secret", "vcc_api_key": "key", "scope": "openid",
        })
        status, headers, _ = self.request("POST", "/start", body, {
            "Origin": self.origin,
            "Content-Type": "application/x-www-form-urlencoded",
        })
        self.assertEqual(status, 303)
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(headers["Location"]).query)
        self.assertEqual(query["scope"], [oauth_web.DEFAULT_SCOPES])

    def test_api_key_is_required_and_must_be_single_line(self):
        for key in ("", "key\ninjected"):
            with self.subTest(key=key):
                body = urllib.parse.urlencode({
                    "client_id": "id", "client_secret": "secret", "vcc_api_key": key,
                })
                status, _, _ = self.request("POST", "/start", body, {
                    "Origin": self.origin,
                    "Content-Type": "application/x-www-form-urlencoded",
                })
                self.assertEqual(status, 400)
                self.assertFalse(self.server.sessions)

    def test_rejects_cross_origin_and_handles_volvo_errors(self):
        status, _, _ = self.request("POST", "/start", "x=y", {"Origin": "https://other.example"})
        self.assertEqual(status, 403)
        _, headers, _ = self.start()
        state = urllib.parse.parse_qs(urllib.parse.urlsplit(headers["Location"]).query)["state"][0]
        cookie = headers["Set-Cookie"].split(";", 1)[0]
        path = "/callback.html?" + urllib.parse.urlencode({"state": state, "error": "access_denied"})
        self.assertEqual(self.request("GET", path, headers={"Cookie": cookie})[0], 400)
        self.assertFalse(self.server.sessions)

    def test_token_ini_requires_refresh_token(self):
        with self.assertRaises(ValueError):
            oauth_web.token_ini({"access_token": "a", "expires_in": 300}, "id", "secret", "key")
        with self.assertRaises(ValueError):
            oauth_web.token_ini([], "id", "secret", "key")

    def test_expired_session_is_rejected(self):
        _, headers, _ = self.start()
        state = urllib.parse.parse_qs(urllib.parse.urlsplit(headers["Location"]).query)["state"][0]
        self.server.sessions[state]["expires"] = time.monotonic() - 1
        cookie = headers["Set-Cookie"].split(";", 1)[0]
        path = "/callback.html?" + urllib.parse.urlencode({"state": state, "code": "test-code"})
        with mock.patch.object(oauth_web, "exchange_code") as exchange:
            self.assertEqual(self.request("GET", path, headers={"Cookie": cookie})[0], 400)
        exchange.assert_not_called()

    def test_exchange_uses_basic_auth_and_pkce(self):
        response = mock.MagicMock()
        response.__enter__.return_value = io.BytesIO(b'{"access_token":"a"}')
        session = {"client_id": "id", "client_secret": "secret%20&", "verifier": "verifier"}
        with mock.patch.object(oauth_web.urllib.request, "build_opener") as build:
            build.return_value.open.return_value = response
            result = oauth_web.exchange_code("code", session, "https://example.com/oauth/callback")
        request = build.return_value.open.call_args.args[0]
        self.assertEqual(request.get_header("Authorization"), "Basic aWQ6c2VjcmV0JTI1MjAlMjY=")
        self.assertEqual(urllib.parse.parse_qs(request.data.decode())["code_verifier"], ["verifier"])
        self.assertEqual(result["access_token"], "a")


class PluginRefreshTests(unittest.TestCase):
    def setUp(self):
        self.domoticz = types.ModuleType("DomoticzEx")
        self.domoticz.Log = mock.Mock()
        self.domoticz.Error = mock.Mock()
        self.domoticz.Debug = mock.Mock()
        self.module_patcher = mock.patch.dict(sys.modules, {"DomoticzEx": self.domoticz})
        self.module_patcher.start()
        sys.modules.pop("plugin", None)
        self.plugin = importlib.import_module("plugin")
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.addCleanup(self.module_patcher.stop)
        self.addCleanup(sys.modules.pop, "plugin", None)
        self.path = Path(self.directory.name) / "token.ini"
        self.plugin.Parameters = {"HomeFolder": self.directory.name + "/"}
        self.plugin.access_token = "old-access"
        self.plugin.refresh_token = "old-refresh"

    def write_ini(self, oauth=False):
        config = configparser.ConfigParser(interpolation=None)
        config["TOKEN"] = {"access_token": "old-access", "refresh_token": "old-refresh", "expirytimestamp": "0"}
        if oauth:
            config["OAUTH"] = {"client_id": "id", "client_secret": "secret%20&"}
        config["CREDENTIALS"] = {"voc_api_key": "existing"}
        with self.path.open("w") as file:
            config.write(file)

    def refresh(self):
        response = mock.MagicMock()
        response.status = 200
        response.read.return_value = json.dumps({
            "access_token": "new-access", "refresh_token": "new-refresh", "expires_in": 300,
        }).encode()
        with mock.patch.object(self.plugin.urllib.request, "urlopen", return_value=response) as urlopen:
            self.plugin.RefreshVOCToken()
        config = configparser.ConfigParser(interpolation=None)
        config.read(self.path)
        return urlopen.call_args.args[0], config

    def start_plugin(self, configured_key):
        self.plugin.Parameters.update({
            "Mode1": configured_key, "Mode2": "900", "Mode4": "",
            "Mode5": "", "Mode6": "0", "Username": "", "Name": "Volvo",
        })
        with mock.patch.object(self.plugin, "Heartbeat"):
            self.plugin.BasePlugin().onStart()

    def test_generated_key_is_used_for_api_requests_and_preserved_on_refresh(self):
        self.path.write_text(oauth_web.token_ini(
            {"access_token": "old-access", "refresh_token": "old-refresh", "expires_in": 300},
            "id", "secret", "key%20&=",
        ))
        self.start_plugin("old-configured-key")
        response = mock.MagicMock()
        response.status = 200
        response.read.return_value = b"{}"
        with mock.patch.object(self.plugin.urllib.request, "urlopen", return_value=response) as urlopen, \
                mock.patch.object(self.plugin, "UpdateTextSensor"):
            self.plugin.VolvoAPI("https://api.volvocars.com/test", "application/json")
        self.assertEqual(urlopen.call_args.args[0].get_header("Vcc-api-key"), "key%20&=")
        _, config = self.refresh()
        self.assertEqual(config["CREDENTIALS"]["voc_api_key"], "key%20&=")

    def test_legacy_configured_key_keeps_precedence(self):
        self.write_ini()
        self.start_plugin("configured")
        self.assertEqual(self.plugin.vccapikey, "configured")
        self.start_plugin("")
        self.assertEqual(self.plugin.vccapikey, "existing")

    def test_missing_api_key_is_reported(self):
        self.write_ini()
        config = configparser.ConfigParser(interpolation=None)
        config.read(self.path)
        config.remove_section("CREDENTIALS")
        with self.path.open("w") as file:
            config.write(file)
        self.start_plugin("")
        self.assertTrue(any("VCC API key missing" in str(call) for call in self.domoticz.Log.call_args_list))

    def test_new_credentials_refresh_and_persist(self):
        self.write_ini(oauth=True)
        request, config = self.refresh()
        self.assertEqual(request.full_url, oauth_web.TOKEN_URL)
        self.assertEqual(urllib.parse.parse_qs(request.data.decode()), {
            "grant_type": ["refresh_token"], "refresh_token": ["old-refresh"],
        })
        self.assertEqual(request.get_header("Authorization"), oauth_web.basic_auth("id", "secret%20&"))
        self.assertEqual(config["TOKEN"]["refresh_token"], "new-refresh")
        self.assertEqual(config["OAUTH"]["client_secret"], "secret%20&")
        self.assertEqual(config["CREDENTIALS"]["voc_api_key"], "existing")

    @unittest.skipUnless(os.name == "posix", "POSIX file permissions required")
    def test_existing_token_file_is_restricted_on_read_and_refresh(self):
        self.write_ini(oauth=True)
        self.path.chmod(0o644)
        self.assertTrue(self.plugin.ReadTokenFromIniFile())
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        self.path.chmod(0o666)
        _, config = self.refresh()
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        self.assertEqual(config["OAUTH"]["client_secret"], "secret%20&")

    @unittest.skipUnless(os.name == "posix", "POSIX file permissions required")
    def test_new_token_file_is_restricted(self):
        self.plugin.expirytimestamp = 123
        self.plugin.WriteTokenToIniFile()
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)

    @unittest.skipUnless(os.name == "posix", "POSIX file permissions required")
    def test_permission_failure_does_not_truncate_token_file(self):
        self.write_ini(oauth=True)
        before = self.path.read_text()
        with mock.patch.object(self.plugin.os, "fchmod", side_effect=PermissionError("denied")):
            with self.assertRaises(PermissionError):
                self.plugin.WriteTokenToIniFile()
            self.assertFalse(self.plugin.ReadTokenFromIniFile())
        self.assertEqual(self.path.read_text(), before)
        self.assertTrue(any("denied" in str(call) for call in self.domoticz.Log.call_args_list))

    def test_legacy_refresh_is_preserved(self):
        self.write_ini()
        request, config = self.refresh()
        self.assertEqual(request.full_url, "https://volvoid.eu.volvocars.com/as/token.oauth2")
        self.assertEqual(urllib.parse.parse_qs(request.data.decode())["client_id"], ["mo2qy9h_10"])
        self.assertIsNone(request.get_header("Authorization"))
        self.assertEqual(config["TOKEN"]["refresh_token"], "new-refresh")

    def test_incomplete_oauth_does_not_fall_back_to_legacy(self):
        self.write_ini(oauth=True)
        config = configparser.ConfigParser(interpolation=None)
        config.read(self.path)
        config.remove_option("OAUTH", "client_secret")
        with self.path.open("w") as file:
            config.write(file)
        with mock.patch.object(self.plugin.urllib.request, "urlopen") as urlopen:
            self.plugin.RefreshVOCToken()
        urlopen.assert_not_called()
        self.assertTrue(any("incomplete OAuth client credentials" in str(call) for call in self.domoticz.Log.call_args_list))


if __name__ == "__main__":
    unittest.main()
