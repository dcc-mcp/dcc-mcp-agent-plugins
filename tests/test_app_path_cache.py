"""Regression tests for the consent-preserving local application path cache."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "plugins" / "dcc-mcp" / "skills" / "dcc-mcp" / "scripts" / "app_path_cache.py"


def load_module():
    spec = importlib.util.spec_from_file_location("app_path_cache_test", MODULE_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class AppPathCacheTests(unittest.TestCase):
    def test_user_path_is_saved_and_prompt_requires_confirmation(self) -> None:
        module = load_module()
        with TemporaryDirectory() as directory:
            cache = Path(directory) / "cache.json"
            executable = Path(directory) / "obs.exe"
            executable.write_text("placeholder", encoding="utf-8")
            with patch.object(module, "cache_path", return_value=cache):
                entry = module.set_path("obs", str(executable))
                self.assertEqual(str(executable.resolve()), entry["path"])
                self.assertFalse(module.get_path("obs")["stale"])
                prompt = module.launch_prompt("obs", "OBS Studio", install_available=True)
                self.assertIn(str(executable.resolve()), prompt)
                self.assertIn("明确回复", prompt)
                self.assertNotIn("启动", json.loads(cache.read_text(encoding="utf-8"))["entries"]["obs"])

    def test_stale_and_relative_paths_are_guided_without_execution(self) -> None:
        module = load_module()
        with TemporaryDirectory() as directory:
            cache = Path(directory) / "cache.json"
            with patch.object(module, "cache_path", return_value=cache):
                with self.assertRaises(ValueError):
                    module.set_path("obs", "obs.exe")
                module.set_path("obs", str(Path(directory) / "removed.exe"))
                prompt = module.launch_prompt(
                    "obs",
                    "OBS Studio",
                    install_available=True,
                    host_install_url="https://obsproject.com/download",
                )
                self.assertIn("已不存在", prompt)
                self.assertIn("新的软件绝对路径", prompt)
                self.assertIn("dccmcp install --dcc-type obs", prompt)

    def test_missing_path_asks_before_host_install_or_launch(self) -> None:
        module = load_module()
        with TemporaryDirectory() as directory:
            cache = Path(directory) / "cache.json"
            with patch.object(module, "cache_path", return_value=cache):
                prompt = module.launch_prompt(
                    "blender",
                    "Blender",
                    install_available=True,
                    host_install_url="https://www.blender.org/download/",
                )
                self.assertIn("尚未找到 Blender", prompt)
                self.assertIn("明确告诉我需要安装它", prompt)
                self.assertIn("下载、安装和启动都需要你的明确确认", prompt)
                self.assertIn("https://www.blender.org/download/", prompt)
                self.assertNotIn("启动 Blender", prompt)

    def test_host_install_url_must_be_https(self) -> None:
        module = load_module()
        with self.assertRaises(ValueError):
            module.launch_prompt("obs", "OBS Studio", host_install_url="http://example.test")

    def test_network_and_device_paths_are_rejected_before_filesystem_lookup(self) -> None:
        module = load_module()
        for value in (r"\\server\share\obs.exe", "//server/share/obs.exe",
                      r"\\?\C:\obs.exe", "https://example.test/obs.exe"):
            with self.subTest(value=value), patch.object(module.Path, "resolve") as resolve:
                with self.assertRaises(ValueError):
                    module.set_path("obs", value)
                resolve.assert_not_called()

    def test_reserved_device_components_are_rejected_before_resolution(self) -> None:
        module = load_module()
        for value in (r"C:\tools\NUL.txt", r"C:\COM1\obs.exe"):
            with self.subTest(value=value), patch.object(module.Path, "resolve") as resolve:
                with self.assertRaises(ValueError):
                    module.set_path("obs", value)
                resolve.assert_not_called()

    def test_cache_file_option_requires_a_native_absolute_path(self) -> None:
        module = load_module()
        with self.assertRaises(module.argparse.ArgumentTypeError):
            module._cache_file_arg("relative/cache.json")
        with TemporaryDirectory() as directory:
            cache = Path(directory).resolve() / "cache.json"
            self.assertEqual(cache, module._cache_file_arg(str(cache)))

    def test_legacy_network_entry_is_stale_without_probing_the_share(self) -> None:
        module = load_module()
        with TemporaryDirectory() as directory:
            cache = Path(directory) / "cache.json"
            cache.write_text(json.dumps({"schema_version": 1, "entries": {
                "obs": {"path": r"\\server\share\obs.exe"}
            }}), encoding="utf-8")
            with patch.object(module, "_path_exists") as exists:
                self.assertTrue(module.get_path("obs", cache=cache)["stale"])
                exists.assert_not_called()

    def test_malformed_cache_fails_closed(self) -> None:
        module = load_module()
        with TemporaryDirectory() as directory:
            cache = Path(directory) / "cache.json"
            cache.write_text('{"schema_version": 99, "entries": {}}', encoding="utf-8")
            with patch.object(module, "cache_path", return_value=cache):
                with self.assertRaises(ValueError):
                    module.get_path("obs")


if __name__ == "__main__":
    unittest.main()
