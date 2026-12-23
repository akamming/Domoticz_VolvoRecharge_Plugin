import configparser
import os
import stat
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import volvo_api


class VolvoApiTokenTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.token_path = Path(self.directory.name) / "token.ini"
        self.config_path = Path(self.directory.name) / "volvo_api.ini"
        self.token_patch = mock.patch.object(volvo_api, "TOKEN_FILE", str(self.token_path))
        self.config_patch = mock.patch.object(volvo_api, "API_CONFIG_FILE", str(self.config_path))
        self.token_patch.start()
        self.config_patch.start()
        self.addCleanup(self.token_patch.stop)
        self.addCleanup(self.config_patch.stop)
        volvo_api.vin = None
        volvo_api.access_token = None
        volvo_api.vccapikey = None
        volvo_api.api_commands.clear()

    def write_token(self, expiry=None):
        config = configparser.ConfigParser(interpolation=None)
        config["TOKEN"] = {
            "access_token": "old-access", "refresh_token": "old-refresh",
            "expirytimestamp": str(time.time() + 300 if expiry is None else expiry),
        }
        config["OAUTH"] = {"client_id": "id", "client_secret": "secret%20&"}
        config["CREDENTIALS"] = {"voc_api_key": "key%20&="}
        with self.token_path.open("w") as file:
            config.write(file)

    def response(self, payload):
        response = mock.Mock()
        response.status_code = 200
        response.json.return_value = payload
        return response

    def test_key_comes_from_token_not_api_config(self):
        self.write_token()
        volvo_api.create_default_api_config()
        config = configparser.ConfigParser()
        config.read(self.config_path)
        config["API"] = {"vccapikey": "other-key"}
        with self.config_path.open("w") as file:
            config.write(file)
        with mock.patch.object(volvo_api.requests, "post") as post:
            volvo_api.LoadConfiguration()
        post.assert_not_called()
        self.assertEqual(volvo_api.vccapikey, "key%20&=")
        self.assertEqual(volvo_api.access_token, "old-access")

    def test_default_api_config_does_not_request_or_store_key(self):
        with mock.patch("builtins.input") as prompt:
            volvo_api.create_default_api_config()
        prompt.assert_not_called()
        config = configparser.ConfigParser()
        config.read(self.config_path)
        self.assertFalse(config.has_section("API"))
        self.assertIn("list vehicles", config["ENDPOINTS"])

    def test_missing_token_key_is_an_error_not_a_fallback(self):
        self.write_token()
        config = configparser.ConfigParser(interpolation=None)
        config.read(self.token_path)
        config.remove_section("CREDENTIALS")
        with self.token_path.open("w") as file:
            config.write(file)
        volvo_api.vccapikey = "old-key"
        with self.assertRaisesRegex(ValueError, "token.ini"):
            volvo_api.LoadToken()
        self.assertIsNone(volvo_api.vccapikey)
        self.assertIsNone(volvo_api.access_token)

    def test_missing_oauth_credentials_do_not_use_old_token_endpoint(self):
        self.write_token(expiry=0)
        config = configparser.ConfigParser(interpolation=None)
        config.read(self.token_path)
        config.remove_section("OAUTH")
        with self.token_path.open("w") as file:
            config.write(file)
        with mock.patch.object(volvo_api.requests, "post") as post:
            with self.assertRaisesRegex(ValueError, "token.ini"):
                volvo_api.LoadToken()
        post.assert_not_called()

    def test_vin_discovery_uses_connected_vehicle_v2_and_token_credentials(self):
        self.write_token()
        response = self.response({"data": [{"vin": "test-vin"}]})
        with mock.patch.object(volvo_api.requests, "get", return_value=response) as get, \
                mock.patch("builtins.input", return_value="n"):
            self.assertTrue(volvo_api.GetVin())
        self.assertEqual(volvo_api.vin, "test-vin")
        self.assertEqual(get.call_args.args[0], "https://api.volvocars.com/connected-vehicle/v2/vehicles")
        self.assertEqual(get.call_args.kwargs["headers"]["vcc-api-key"], "key%20&=")
        self.assertEqual(get.call_args.kwargs["headers"]["Authorization"], "Bearer old-access")

    def test_api_commands_reload_key_from_token(self):
        self.write_token()
        volvo_api.vin = "test-vin"
        response = self.response({"data": {}})
        with mock.patch.object(volvo_api.requests, "get", return_value=response) as get:
            volvo_api.APIcommand("test", "https://api.volvocars.com/vehicles/{vin}", "GET")
        self.assertEqual(get.call_args.args[0], "https://api.volvocars.com/vehicles/test-vin")
        self.assertEqual(get.call_args.kwargs["headers"]["vcc-api-key"], "key%20&=")
        self.assertEqual(get.call_args.kwargs["headers"]["Authorization"], "Bearer old-access")

    def test_energy_command_uses_current_endpoint_and_token(self):
        self.write_token()
        volvo_api.LoadConfiguration()
        volvo_api.vin = "test-vin"
        url, method = volvo_api.api_commands["recharge status (energy v2)"]
        with mock.patch.object(volvo_api.requests, "get", return_value=self.response({"data": {}})) as get:
            volvo_api.APIcommand("energy", url, method)
        self.assertEqual(get.call_args.args[0], "https://api.volvocars.com/energy/v2/vehicles/test-vin/state")
        self.assertEqual(get.call_args.kwargs["headers"]["vcc-api-key"], "key%20&=")

    def test_post_command_uses_token_credentials(self):
        self.write_token()
        volvo_api.vin = "test-vin"
        response = self.response({"data": {}})
        with mock.patch.object(volvo_api.requests, "post", return_value=response) as post:
            volvo_api.APIcommand("lock", "https://api.volvocars.com/vehicles/{vin}/lock", "POST")
        self.assertEqual(post.call_args.kwargs["headers"]["vcc-api-key"], "key%20&=")
        self.assertEqual(post.call_args.kwargs["headers"]["Authorization"], "Bearer old-access")

    def test_expired_token_refreshes_via_new_endpoint_and_preserves_credentials(self):
        self.write_token(expiry=0)
        response = self.response({"access_token": "new-access", "refresh_token": "new-refresh", "expires_in": 300})
        with mock.patch.object(volvo_api.requests, "post", return_value=response) as post:
            volvo_api.LoadToken()
        self.assertEqual(post.call_args.args[0], "https://auth.volvocars.com/realms/volvocars/protocol/openid-connect/token")
        self.assertEqual(post.call_args.kwargs["auth"], ("id", "secret%2520%26"))
        self.assertEqual(post.call_args.kwargs["data"], {
            "grant_type": "refresh_token", "refresh_token": "old-refresh",
        })
        self.assertFalse(post.call_args.kwargs["allow_redirects"])
        config = configparser.ConfigParser(interpolation=None)
        config.read(self.token_path)
        self.assertEqual(config["TOKEN"]["refresh_token"], "new-refresh")
        self.assertEqual(config["OAUTH"]["client_secret"], "secret%20&")
        self.assertEqual(config["CREDENTIALS"]["voc_api_key"], "key%20&=")
        self.assertEqual(volvo_api.access_token, "new-access")
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(self.token_path.stat().st_mode), 0o600)

    def test_invalid_token_response_does_not_overwrite_file(self):
        self.write_token(expiry=0)
        before = self.token_path.read_text()
        response = self.response({"access_token": "new-access", "expires_in": -1})
        with mock.patch.object(volvo_api.requests, "post", return_value=response):
            with self.assertRaisesRegex(ValueError, "tokens"):
                volvo_api.LoadToken()
        self.assertEqual(self.token_path.read_text(), before)

    def test_concurrent_refresh_does_not_overwrite_updated_token(self):
        self.write_token(expiry=0)
        response = self.response({"access_token": "new-access", "refresh_token": "new-refresh", "expires_in": 300})

        def update_during_refresh(*args, **kwargs):
            config = configparser.ConfigParser(interpolation=None)
            config.read(self.token_path)
            config["TOKEN"]["refresh_token"] = "other-refresh"
            with self.token_path.open("w") as file:
                config.write(file)
            return response

        with mock.patch.object(volvo_api.requests, "post", side_effect=update_during_refresh):
            with self.assertRaisesRegex(ValueError, "gelijktijdig"):
                volvo_api.LoadToken()
        config = configparser.ConfigParser(interpolation=None)
        config.read(self.token_path)
        self.assertEqual(config["TOKEN"]["refresh_token"], "other-refresh")


if __name__ == "__main__":
    unittest.main()
