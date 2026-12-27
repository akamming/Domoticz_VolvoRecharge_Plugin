import configparser
import importlib
import json
import os
import stat
import sys
import tempfile
import time
import types
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock


class PluginTokenTests(unittest.TestCase):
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

    def write_ini(self, expiry=0):
        config = configparser.ConfigParser(interpolation=None)
        config["TOKEN"] = {"access_token": "old-access", "refresh_token": "old-refresh",
                           "expirytimestamp": str(expiry)}
        config["OAUTH"] = {"client_id": "id", "client_secret": "secret%20&"}
        config["CREDENTIALS"] = {"voc_api_key": "key%20&="}
        with self.path.open("w") as file:
            config.write(file)

    def start_plugin(self, configured_key=None):
        self.plugin.Parameters.update({
            "Mode2": "900", "Mode4": "",
            "Mode5": "", "Mode6": "0", "Username": "", "Name": "Volvo",
        })
        if configured_key is not None:
            self.plugin.Parameters["Mode1"] = configured_key
        with mock.patch.object(self.plugin, "Heartbeat"):
            self.plugin.BasePlugin().onStart()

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

    def test_api_key_comes_from_token_for_get_and_commands(self):
        self.write_ini()
        self.start_plugin("other-key")
        response = mock.MagicMock()
        response.status = 200
        response.read.return_value = b'{"data":{"invokeStatus":"COMPLETED"}}'
        with mock.patch.object(self.plugin.urllib.request, "urlopen", return_value=response) as urlopen, \
                mock.patch.object(self.plugin, "UpdateTextSensor"):
            self.plugin.VolvoAPI("https://api.volvocars.com/test", "application/json")
            self.plugin.InvokeCommand("https://api.volvocars.com/test", None, 10)
        self.assertEqual(len(urlopen.call_args_list), 2)
        for call in urlopen.call_args_list:
            self.assertEqual(call.args[0].get_header("Vcc-api-key"), "key%20&=")

    def test_missing_api_key_does_not_fall_back_to_domoticz(self):
        self.write_ini()
        config = configparser.ConfigParser(interpolation=None)
        config.read(self.path)
        config.remove_section("CREDENTIALS")
        with self.path.open("w") as file:
            config.write(file)
        self.start_plugin("other-key")
        self.assertIsNone(self.plugin.vccapikey)
        self.assertIsNone(self.plugin.access_token)
        self.assertTrue(any("token.ini" in str(call) for call in self.domoticz.Log.call_args_list))

    def test_plugin_starts_without_domoticz_api_key_setting(self):
        self.write_ini()
        self.start_plugin()
        self.assertEqual(self.plugin.vccapikey, "key%20&=")

    def test_refresh_uses_new_endpoint_and_preserves_credentials(self):
        self.write_ini()
        request, config = self.refresh()
        self.assertEqual(request.full_url, "https://auth.volvocars.com/realms/volvocars/protocol/openid-connect/token")
        self.assertEqual(urllib.parse.parse_qs(request.data.decode()), {
            "grant_type": ["refresh_token"], "refresh_token": ["old-refresh"],
        })
        self.assertEqual(request.get_header("Authorization"), "Basic aWQ6c2VjcmV0JTI1MjAlMjY=")
        self.assertEqual(config["TOKEN"]["refresh_token"], "new-refresh")
        self.assertEqual(config["OAUTH"]["client_secret"], "secret%20&")
        self.assertEqual(config["CREDENTIALS"]["voc_api_key"], "key%20&=")

    def test_incomplete_oauth_does_not_use_legacy_endpoint(self):
        self.write_ini()
        config = configparser.ConfigParser(interpolation=None)
        config.read(self.path)
        config.remove_section("OAUTH")
        with self.path.open("w") as file:
            config.write(file)
        with mock.patch.object(self.plugin.urllib.request, "urlopen") as urlopen:
            self.assertFalse(self.plugin.ReadTokenFromIniFile())
            self.plugin.RefreshVOCToken()
        urlopen.assert_not_called()
        self.assertTrue(any("OAuth" in str(call) or "OAUTH" in str(call)
                            for call in self.domoticz.Log.call_args_list))

    def test_invalid_refresh_response_preserves_previous_tokens(self):
        self.write_ini()
        before = self.path.read_text()
        response = mock.MagicMock()
        response.status = 200
        response.read.return_value = b'{"access_token":"new-access","expires_in":-1}'
        with mock.patch.object(self.plugin.urllib.request, "urlopen", return_value=response):
            self.plugin.RefreshVOCToken()
        self.assertEqual(self.path.read_text(), before)
        self.assertEqual(self.plugin.access_token, "old-access")
        self.assertEqual(self.plugin.refresh_token, "old-refresh")
        self.assertTrue(any("invalid tokens" in str(call) for call in self.domoticz.Log.call_args_list))

    def test_reuses_token_refreshed_by_another_process(self):
        self.write_ini(expiry=time.time() + 300)
        self.plugin.refresh_token = "previous-refresh"
        with mock.patch.object(self.plugin.urllib.request, "urlopen") as urlopen:
            self.plugin.RefreshVOCToken()
        urlopen.assert_not_called()
        self.assertEqual(self.plugin.access_token, "old-access")
        self.assertEqual(self.plugin.refresh_token, "old-refresh")
        self.assertEqual(self.plugin.vccapikey, "key%20&=")

    def test_refresh_does_not_overwrite_a_changed_file(self):
        self.write_ini()
        response = mock.MagicMock()
        response.status = 200
        response.read.return_value = b'{"access_token":"new-access","refresh_token":"new-refresh","expires_in":300}'

        def update_during_refresh(*args, **kwargs):
            config = configparser.ConfigParser(interpolation=None)
            config.read(self.path)
            config["TOKEN"]["refresh_token"] = "other-refresh"
            with self.path.open("w") as file:
                config.write(file)
            return response

        with mock.patch.object(self.plugin.urllib.request, "urlopen", side_effect=update_during_refresh):
            self.plugin.RefreshVOCToken()
        config = configparser.ConfigParser(interpolation=None)
        config.read(self.path)
        self.assertEqual(config["TOKEN"]["refresh_token"], "other-refresh")
        self.assertTrue(any("changed during token refresh" in str(call)
                            for call in self.domoticz.Log.call_args_list))

    @unittest.skipUnless(os.name == "posix", "POSIX file permissions required")
    def test_token_file_is_restricted_on_read_and_refresh(self):
        self.write_ini()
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
        self.write_ini()
        before = self.path.read_text()
        with mock.patch.object(self.plugin.os, "fchmod", side_effect=PermissionError("denied")):
            with self.assertRaises(PermissionError):
                self.plugin.WriteTokenToIniFile()
            self.assertFalse(self.plugin.ReadTokenFromIniFile())
        self.assertEqual(self.path.read_text(), before)
        self.assertTrue(any("denied" in str(call) for call in self.domoticz.Log.call_args_list))


if __name__ == "__main__":
    unittest.main()
