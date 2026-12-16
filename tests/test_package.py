from __future__ import annotations

import importlib
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest


class PackageSmokeTests(unittest.TestCase):
    def test_package_modules_import(self) -> None:
        for module_name in (
            "web_intelligence",
            "web_intelligence.cli",
            "web_intelligence.config",
            "web_intelligence.crawler",
            "web_intelligence.models",
            "web_intelligence.notifier",
            "web_intelligence.parsers.spiegel",
            "web_intelligence.parsers.yahoo_finance",
            "web_intelligence.storage",
        ):
            self.assertIsNotNone(importlib.import_module(module_name))

    def test_state_path_can_be_configured_without_touching_live_state(self) -> None:
        from web_intelligence import config

        with TemporaryDirectory() as directory:
            configured = str(Path(directory) / "temporary.json")
            old = os.environ.get("WEB_INTELLIGENCE_STATE_PATH")
            os.environ["WEB_INTELLIGENCE_STATE_PATH"] = configured
            try:
                self.assertEqual(config.get_state_path(), Path(configured))
            finally:
                if old is None:
                    os.environ.pop("WEB_INTELLIGENCE_STATE_PATH", None)
                else:
                    os.environ["WEB_INTELLIGENCE_STATE_PATH"] = old


if __name__ == "__main__":
    unittest.main()
