"""Renaming the product must preserve users' settings and healthy environments."""

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from netscope.bootstrap import user_cache_root
from netscope.gui.preferences import Preferences


class BrandMigrationTests(unittest.TestCase):
    def test_old_settings_are_copied_once_and_never_overwrite_new_choices(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary)
            legacy = home / "JobsNetScope" / "config.json"  # legacy identity
            legacy.parent.mkdir()
            original = '{"language":"fr","theme":"dark","last_interface":"192.168.1.15"}'
            legacy.write_text(original, encoding="utf-8")
            with patch("netscope.gui.preferences.Path.home", return_value=home):
                settings = Preferences()
                self.assertEqual(home / "JobsNetScoper/config.json", settings.path)
                self.assertEqual("fr", settings.get("language"))
                self.assertEqual("dark", settings.get("theme"))
                self.assertEqual("192.168.1.15", settings.get("last_interface"))
                self.assertTrue(settings.path.is_file())
                settings.set("language", "ja")
                settings.flush()
                self.assertEqual("ja", Preferences().get("language"))
            self.assertEqual(original, legacy.read_text(encoding="utf-8"))

    def test_existing_environment_cache_is_reused_and_fresh_name_takes_precedence(self):
        with tempfile.TemporaryDirectory() as temporary, \
             patch("netscope.bootstrap.sys.platform", "linux"), \
             patch.dict(os.environ, {"XDG_CACHE_HOME": temporary}):
            root = Path(temporary)
            preferred = root / "JobsNetScoper"
            legacy = root / "JobsNetScope"  # legacy identity
            self.assertEqual(preferred, user_cache_root())
            legacy.mkdir()
            self.assertEqual(legacy, user_cache_root())
            preferred.mkdir()
            self.assertEqual(preferred, user_cache_root())


if __name__ == "__main__":
    unittest.main()
