import contextlib
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("setup_helper", Path(__file__).resolve().parents[1] / "setup.py")
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)


class EnvironmentSetupTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        (self.root / ".env.example").write_text("# Local settings\nDATABASE_URL=local-db\nVITE_DATA_MODE=api\n")

    def configure(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            setup.configure_env(self.root)
        return output.getvalue()

    def test_fresh_setup_generates_private_secret_file(self):
        output = self.configure()
        path = self.root / ".env"
        content = path.read_text()
        secret = setup.assignments(content)["JWT_SECRET"][1]
        self.assertGreaterEqual(len(secret), 32)
        self.assertNotIn(secret, output)
        self.assertIn("VITE_DATA_MODE=api", content)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_rerunning_preserves_secret_and_custom_configuration(self):
        secret = "a-valid-custom-secret-" + "x" * 32
        path = self.root / ".env"
        original = f"# My settings\nDATABASE_URL=custom-db\nJWT_SECRET='{secret}' # keep me\nPROVIDER_TOKEN=private-token\n"
        path.write_text(original)
        self.configure()
        after = path.read_text()
        self.assertTrue(after.startswith(original))
        self.assertIn("VITE_DATA_MODE=api", after)
        self.configure()
        self.assertEqual(path.read_text(), after)

    def test_existing_demo_mode_is_preserved(self):
        path = self.root / ".env"
        path.write_text("VITE_DATA_MODE=demo\n")
        self.configure()
        self.assertEqual(setup.assignments(path.read_text())["VITE_DATA_MODE"][1], "demo")

    def test_hash_inside_unquoted_custom_secret_is_preserved(self):
        path = self.root / ".env"
        secret = "keep#" + "x" * 40
        path.write_text(f"JWT_SECRET={secret}\n")
        output = self.configure()
        self.assertEqual(setup.assignments(path.read_text())["JWT_SECRET"][1], secret)
        self.assertNotIn(secret, output)

    def test_blank_and_placeholder_secrets_are_filled(self):
        for secret in ("", "'    '", "change-me", "'changeme' # placeholder"):
            with self.subTest(secret=secret):
                path = self.root / ".env"
                path.write_text(f"DATABASE_URL=keep-db\nJWT_SECRET={secret}\n")
                self.configure()
                values = setup.assignments(path.read_text())
                self.assertGreaterEqual(len(values["JWT_SECRET"][1]), 32)
                self.assertEqual(values["DATABASE_URL"][1], "keep-db")

    def test_invalid_custom_secret_fails_without_modifying_file(self):
        path = self.root / ".env"
        original = "DATABASE_URL=keep-db\nJWT_SECRET=my-short-secret\n"
        path.write_text(original)
        with self.assertRaisesRegex(RuntimeError, "shorter than 32"):
            self.configure()
        self.assertEqual(path.read_text(), original)


if __name__ == "__main__":
    unittest.main()
