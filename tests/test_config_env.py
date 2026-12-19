import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class EnvironmentConfigTest(unittest.TestCase):
    def test_dotenv_loads_and_does_not_override_environment(self):
        source = Path(__file__).resolve().parents[1] / "app" / "config.py"
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "app").mkdir()
            shutil.copyfile(source, root / "app" / "config.py")
            (root / ".env").write_text(
                "APP_NAME=FromFile\nAPP_BASE_URL=https://file.example\n",
                encoding="utf-8",
            )
            env = os.environ.copy()
            env["APP_NAME"] = "FromEnvironment"
            env.pop("APP_BASE_URL", None)
            result = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    "from app.config import APP_NAME, APP_BASE_URL; "
                    "print(APP_NAME); print(APP_BASE_URL)",
                ],
                cwd=root,
                env=env,
                text=True,
                capture_output=True,
                check=True,
            )
            self.assertEqual(
                result.stdout.splitlines(), ["FromEnvironment", "https://file.example"]
            )


if __name__ == "__main__":
    unittest.main()
