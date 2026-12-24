import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class AuthorizeTests(unittest.TestCase):
    def test_instructions_use_script_directory_not_working_directory(self):
        script = Path(__file__).resolve().parent / "authorize.py"
        with tempfile.TemporaryDirectory() as working_directory:
            result = subprocess.run(
                [sys.executable, str(script)],
                cwd=working_directory,
                capture_output=True,
                text=True,
                check=True,
            )

        self.assertIn(
            "https://akamming.github.io/Domoticz_VolvoRecharge_Plugin/authorize.html",
            result.stdout,
        )
        self.assertIn("Save the token.ini file from step 1", result.stdout)
        self.assertIn("If a token.ini file already exists there, you can overwrite it.", result.stdout)
        self.assertIn(str(script.parent), result.stdout)
        self.assertNotIn(working_directory, result.stdout)
        self.assertLess(result.stdout.index("https://"), result.stdout.index("Stop Domoticz"))
        self.assertLess(result.stdout.index("Stop Domoticz"), result.stdout.index("Save the token.ini"))
        self.assertLess(result.stdout.index("Save the token.ini"), result.stdout.index("Start Domoticz again"))


if __name__ == "__main__":
    unittest.main()
