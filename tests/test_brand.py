"""Release asset contracts, independent of the optional Studio export tool."""

import json
import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

from scripts.build_geo_site import build

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "dcc-mcp"


class StudioAssetsTests(unittest.TestCase):
    def test_manifest_points_to_registered_pngs(self) -> None:
        manifest = json.loads((PLUGIN / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))
        interface = manifest["interface"]
        self.assertEqual(interface["brandColor"], "#1559BC")
        for key, size in (("logo", (1200, 560)), ("logoDark", (1200, 560)), ("composerIcon", (512, 512))):
            with self.subTest(key=key):
                data = (PLUGIN / interface[key]).read_bytes()
                self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
                self.assertEqual(struct.unpack(">II", data[16:24]), size)

    def test_vector_preserves_distribution_label_and_four_ports(self) -> None:
        svg = ElementTree.parse(ROOT / "brand/dcc-mcp-agent-plugins.svg").getroot()
        self.assertEqual(svg.get("viewBox"), "0 0 1200 560")
        self.assertEqual(
            svg.findtext("{*}desc"),
            "DIGITAL CONTENT CREATION | AGENT PLUGINS | MODEL CONTEXT PROTOCOL",
        )
        self.assertIsNotNone(svg.find("./*[@id='family']"))
        self.assertIsNotNone(svg.find("./*[@id='buddy']"))
        ports = svg.findall("./*[@data-capability-motif='four-port-distribution']/{*}circle")
        self.assertEqual(len(ports), 4)
        self.assertIsNone(svg.find(".//{*}image"))

    def test_site_uses_plugin_icon_and_names_the_installers(self) -> None:
        with TemporaryDirectory() as directory:
            output = Path(directory) / "site"
            catalog = build(output, ROOT)
            self.assertEqual((output / "icon.png").read_bytes(), (PLUGIN / "assets/icon.png").read_bytes())
            page = (output / "index.html").read_text(encoding="utf-8")
            self.assertIn('src="icon.png"', page)
            self.assertNotIn('class="agent-mark"', page)
            for agent in catalog["agent_installers"]:
                self.assertIn(f'data-agent-id="{agent["id"]}"', page)
