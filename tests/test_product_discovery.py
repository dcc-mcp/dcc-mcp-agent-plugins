"""Executable discovery contracts for every product in the released CLI catalog."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from copy import deepcopy
from pathlib import Path

import yaml

from scripts.distribution import build_catalog
from scripts.product_discovery import (
    load_product_catalog,
    normalize_term,
    product_terms,
    resolve_free_first_host,
    resolve_product_intent,
    validate_core_catalog_snapshot,
    validate_product_catalog,
    validate_released_cli_snapshot,
    validate_released_install_plan,
)
from scripts.sync_product_discovery import OPENAI_INTERFACE, rendered_outputs

ROOT = Path(__file__).resolve().parent.parent
PLUGIN_MANIFESTS = (
    ROOT / "plugins" / "dcc-mcp" / "plugin.json",
    ROOT / "plugins" / "dcc-mcp" / ".codex-plugin" / "plugin.json",
    ROOT / "plugins" / "dcc-mcp" / ".claude-plugin" / "plugin.json",
    ROOT / "plugins" / "dcc-mcp" / ".codebuddy-plugin" / "plugin.json",
)
SKILL_MD = ROOT / "plugins" / "dcc-mcp" / "skills" / "dcc-mcp" / "SKILL.md"


def _json_strings(value: object) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [text for item in value for text in _json_strings(item)]
    if isinstance(value, dict):
        return [text for item in value.values() for text in _json_strings(item)]
    return []


def _normalized_discovery_text(path: Path) -> str:
    if path.suffix == ".json":
        value = json.loads(path.read_text(encoding="utf-8"))
        text = " ".join(_json_strings(value))
    else:
        body = path.read_text(encoding="utf-8")
        _, frontmatter, _ = body.split("---", 2)
        text = frontmatter
    return normalize_term(text)


class ReleasedProductDiscoveryTests(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls) -> None:
        cls.catalog = load_product_catalog()

    def test_catalog_matches_the_captured_released_cli_identity_set(self) -> None:
        cli_types = self.catalog["sources"]["released_cli"]["dcc_types"]
        product_types = [product["id"] for product in self.catalog["products"]]
        extra = self.catalog["sources"]["released_cli"]["additional_types"]
        self.assertEqual(cli_types, sorted(product_types + [row["dcc_type"] for row in extra]))
        self.assertEqual(50, len(cli_types))

    def test_released_cli_snapshot_rejects_missing_or_misdirected_products(self) -> None:
        payload = {
            "total": len(self.catalog["products"]),
            "dcc_types": [
                {
                    "dcc_type": product["id"],
                    "adapters": [
                        {
                            "name": product["adapter"],
                            "url": product["repository"],
                            "catalog_install_available": product["catalog_install_available"],
                        }
                    ],
                }
                for product in self.catalog["products"]
            ],
        }
        source = self.catalog["sources"]["released_cli"]
        payload["dcc_types"].extend(deepcopy(source["additional_types"]))
        payload["dcc_types"].sort(key=lambda row: row["dcc_type"])
        payload["total"] = len(payload["dcc_types"])
        version = source["version"]
        for digest in source["bundled_catalog_sha256"].values():
            payload["catalog"] = {"source": "bundled", "sha256": digest}
            validate_released_cli_snapshot(self.catalog, version, payload)
        wrong_digest = deepcopy(payload)
        wrong_digest["catalog"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "pinned bundled catalog"):
            validate_released_cli_snapshot(self.catalog, version, wrong_digest)

        missing = deepcopy(payload)
        missing["dcc_types"].pop()
        missing["total"] -= 1
        with self.assertRaises(ValueError):
            validate_released_cli_snapshot(self.catalog, version, missing)

        misdirected = deepcopy(payload)
        misdirected["dcc_types"][0]["adapters"][0]["url"] = (
            "https://github.com/example/not-the-owner"
        )
        with self.assertRaises(ValueError):
            validate_released_cli_snapshot(self.catalog, version, misdirected)

        remote = deepcopy(payload)
        remote["catalog"]["source"] = "remote"
        with self.assertRaisesRegex(ValueError, "bundled catalog"):
            validate_released_cli_snapshot(self.catalog, version, remote)

        changed = deepcopy(payload)
        extra_id = source["additional_types"][0]["dcc_type"]
        extra = next(row for row in changed["dcc_types"] if row["dcc_type"] == extra_id)
        extra["adapters"][0]["url"] = "https://example.invalid/adapter"
        with self.assertRaisesRegex(ValueError, "adapter inventory"):
            validate_released_cli_snapshot(self.catalog, version, changed)

    def test_every_installable_surface_explicitly_names_every_released_product(self) -> None:
        missing_by_surface: dict[str, list[str]] = {}
        for path in (*PLUGIN_MANIFESTS, SKILL_MD):
            discovery_text = _normalized_discovery_text(path)
            missing = [
                product["id"]
                for product in self.catalog["products"]
                if not any(
                    normalize_term(term) in discovery_text for term in product_terms(product)
                )
            ]
            if missing:
                missing_by_surface[path.relative_to(ROOT).as_posix()] = missing
        self.assertEqual({}, missing_by_surface)

    def test_every_english_and_chinese_product_intent_resolves_uniquely(self) -> None:
        for product in self.catalog["products"]:
            for language in ("en", "zh"):
                with self.subTest(product=product["id"], language=language):
                    self.assertEqual(
                        {"status": "match", "product_ids": [product["id"]]},
                        resolve_product_intent(
                            product["intent_examples"][language], self.catalog
                        ),
                    )

    def test_current_route_intent_examples_resolve_uniquely(self) -> None:
        for product in self.catalog.get("application_routes", []):
            for language in ("en", "zh"):
                with self.subTest(product=product["id"], language=language):
                    self.assertEqual(
                        {"status": "match", "product_ids": [product["id"]]},
                        resolve_product_intent(
                            product["intent_examples"][language], self.catalog
                        ),
                    )

    def test_current_core_snapshot_includes_adapter_routes(self) -> None:
        payload = {
            "entries": [
                {
                    "name": product["adapter"],
                    "dcc": [product["id"]],
                    "url": product["repository"],
                    "tags": ["adapter"],
                    **({"install": {"type": "pip"}} if product["catalog_install_available"] else {}),
                }
                for product in [
                    *self.catalog["products"],
                    *[p for p in self.catalog["application_routes"] if p.get("core_catalog_required", True)],
                ]
            ]
        }
        validate_core_catalog_snapshot(self.catalog, payload)

    def test_bounded_aliases_resolve_to_one_canonical_identity(self) -> None:
        cases = {
            "Build the scene in Blender": "blender",
            "Create the gameplay scene in Godot": "godot",
            "Create a prop in 3dsmax": "3dsmax",
            "Retarget this in MoBu": "mobu",
            "Set up a level in UE": "unreal",
            "Package this UE4 project": "unreal",
            "在虚幻引擎中创建关卡": "unreal",
            "Check the task in ShotGrid": "shotgrid",
            "Inspect this file in OpenUSD": "openusd",
            "Review the frame in RenderDoc": "renderdoc",
            "Author this in Substance Designer": "substance3d_designer",
            "Paint this in Substance Painter": "substance3d_painter",
        }
        for query, expected in cases.items():
            with self.subTest(query=query):
                self.assertEqual(
                    {"status": "match", "product_ids": [expected]},
                    resolve_product_intent(query, self.catalog),
                )

    def test_routed_products_cover_obs_liquigen_office_and_powerpoint_requests(self) -> None:
        cases = {
            "帮我用 OBS 录屏": "obs",
            "Start a recording in OBS Studio": "obs",
            "在 Excel 中做表": "office-suite",
            "Create a spreadsheet in Microsoft Excel": "office-suite",
            "Create a spreadsheet": "office-suite",
            "Inspect the simulation in LiquiGen": "liquigen",
        }
        for query, expected in cases.items():
            with self.subTest(query=query):
                self.assertEqual(
                    {"status": "match", "product_ids": [expected]},
                    resolve_product_intent(query, self.catalog),
                )

    def test_maya_catalog_version_matches_the_released_cli(self) -> None:
        maya = next(
            product for product in self.catalog["products"] if product["id"] == "maya"
        )
        for language in ("en", "zh"):
            with self.subTest(language=language):
                intent = maya["intent_examples"][language]
                self.assertNotIn("AssetSync v2", intent)
                self.assertEqual(
                    {"status": "match", "product_ids": ["maya"]},
                    resolve_product_intent(intent, self.catalog),
                )
        self.assertEqual("0.9.42", maya["catalog_adapter_version"])
        self.assertEqual([], maya["versioned_capabilities"])

        good_plan = {
            "dcc_type": "maya",
            "version": "0.9.42",
            "adapter": {
                "name": "dcc-mcp-maya",
                "version": "0.9.42",
                "url": "https://github.com/dcc-mcp/dcc-mcp-maya",
            },
            "steps": [
                {
                    "action": {
                        "type": "PipInstall",
                        "package": "dcc-mcp-maya",
                        "version": "0.9.42",
                    }
                }
            ],
        }
        validate_released_install_plan(maya, good_plan)
        current_plan = deepcopy(good_plan)
        current_plan["version"] = None
        del current_plan["steps"][0]["action"]["version"]
        validate_released_install_plan(maya, current_plan)
        mutations = []
        for path, value in (
            (("dcc_type",), "blender"),
            (("version",), "0.9.26"),
            (("adapter", "version"), "0.9.26"),
            (("adapter", "name"), "attacker"),
            (("adapter", "url"), "https://github.com/attacker/dcc-mcp-maya"),
            (("steps", 0, "action", "version"), "0.9.26"),
            (("steps", 0, "action", "package"), "attacker"),
        ):
            mutation = deepcopy(good_plan)
            target = mutation
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value
            mutations.append(mutation)
        for mutation in mutations:
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                validate_released_install_plan(maya, mutation)

    def test_free_open_source_products_expose_official_host_install_sources(self) -> None:
        expected = {
            "blender",
            "godot",
        }
        products = {
            product["id"]: product
            for product in [*self.catalog["products"], *self.catalog["application_routes"]]
            if product.get("host_install")
        }
        self.assertEqual(expected, set(products))
        for product_id, product in products.items():
            with self.subTest(product=product_id):
                self.assertEqual("free_open_source", product["host_install"]["kind"])
                self.assertTrue(product["host_install"]["official_url"].startswith("https://"))

    def test_host_install_metadata_rejects_non_official_sources(self) -> None:
        invalid_kind = deepcopy(self.catalog)
        invalid_kind["products"][0]["host_install"] = {
            "kind": "commercial",
            "official_url": "https://example.com/install",
        }
        invalid_url = deepcopy(self.catalog)
        invalid_url["products"][0]["host_install"] = {
            "kind": "free_open_source",
            "official_url": "http://example.com/install",
        }
        for mutation in (invalid_kind, invalid_url):
            with self.subTest(mutation=mutation["products"][0]["host_install"]):
                with self.assertRaises(ValueError):
                    validate_product_catalog(mutation)

    def test_generic_words_and_non_product_uses_do_not_hijack_routing(self) -> None:
        queries = (
            "maximize the browser window",
            "team unity matters",
            "nuke the build cache",
            "the movie premiere starts at eight",
            "the price is ten USD",
            "open the office document",
            "count every word in this paragraph",
            "I excel at solving puzzles",
            "hire an illustrator for the poster",
            "the katana was forged by hand",
            "this floor is tiled already",
            "Maya civilization exhibit tickets",
            "Mari sent a message",
            "render the design after painting",
            "I bought a blender for smoothies",
            "We are waiting for Godot at the theatre",
            "The coalition stands with unity",
        )
        for query in queries:
            with self.subTest(query=query):
                self.assertEqual(
                    {"status": "none", "product_ids": []},
                    resolve_product_intent(query, self.catalog),
                )

    def test_multiple_product_names_are_ambiguous_instead_of_shadowed(self) -> None:
        self.assertEqual(
            {"status": "ambiguous", "product_ids": ["blender", "maya"]},
            resolve_product_intent(
                "Move the model from Blender to Autodesk Maya.", self.catalog
            ),
        )

    def test_mutations_cannot_delete_rename_duplicate_or_broaden_products(self) -> None:
        mutations: list[dict] = []

        deleted = deepcopy(self.catalog)
        deleted["products"].pop()
        mutations.append(deleted)

        renamed = deepcopy(self.catalog)
        renamed["products"][0]["id"] = "3ds-max-renamed"
        mutations.append(renamed)

        duplicate = deepcopy(self.catalog)
        duplicate["products"][15]["aliases"].append("Blender")
        mutations.append(duplicate)

        broad = deepcopy(self.catalog)
        broad["products"][15]["aliases"].append("render")
        mutations.append(broad)

        missing_ui_term = deepcopy(self.catalog)
        missing_ui_term["ui_routing"]["search_terms"] = ["DCC-CUA"]
        mutations.append(missing_ui_term)

        missing_ui_scope = deepcopy(self.catalog)
        missing_ui_scope["ui_routing"]["scope"].remove("browser UI")
        mutations.append(missing_ui_scope)

        missing_fallback = deepcopy(self.catalog)
        missing_fallback["ui_routing"]["forbidden_fallbacks"].remove("@oai/sky")
        mutations.append(missing_fallback)

        missing_action = deepcopy(self.catalog)
        missing_action["ui_routing"]["action_contract"].remove("post-action state readback")
        mutations.append(missing_action)

        missing_continuation = deepcopy(self.catalog)
        missing_continuation["ui_routing"]["continuation_contract"].remove(
            "never synthesize or silently replace process, window, instance, session, or document identifiers"
        )
        mutations.append(missing_continuation)

        missing_handoff = deepcopy(self.catalog)
        missing_handoff["ui_routing"]["human_handoff"].remove("CAPTCHA")
        mutations.append(missing_handoff)

        for mutation in mutations:
            with self.subTest(), self.assertRaises(ValueError):
                validate_product_catalog(mutation)

    def test_ui_route_is_one_fail_closed_project_provider(self) -> None:
        route = self.catalog["ui_routing"]
        self.assertEqual("dcc-cua", route["canonical_provider"])
        self.assertEqual(["DCC-CUA", "ui-control"], route["search_terms"])
        self.assertTrue(route["typed_tools_first"])
        self.assertFalse(route["hard_skill_dependency"])
        self.assertEqual(["provider", "runtime", "pid", "hwnd"], route["required_attestation"])
        self.assertIn("post-action state readback", route["action_contract"])
        self.assertIn(
            "a continuation resumes the same authorized process and application document or scene",
            route["continuation_contract"],
        )
        self.assertIn(
            "never synthesize or silently replace process, window, instance, session, or document identifiers",
            route["continuation_contract"],
        )
        self.assertIn("CAPTCHA", route["human_handoff"])
        forbidden = " ".join(route["forbidden_fallbacks"])
        for provider in ("Computer Use", "computer-use", "@oai/sky", "Browser", "Chrome"):
            self.assertIn(provider, forbidden)

    def test_default_skill_body_contains_the_complete_ui_action_contract(self) -> None:
        body = SKILL_MD.read_text(encoding="utf-8").casefold()
        required = (
            "provider=dcc-cua",
            "runtime",
            "pid",
            "hwnd",
            "fresh observation",
            "latest snapshot",
            "post-action readback",
            "interruption",
            "permission",
            "captcha",
            "authentication",
            "security challenge",
        )
        for term in required:
            with self.subTest(term=term):
                self.assertIn(term, body)

    def test_default_ui_route_supports_generic_unbound_discovery(self) -> None:
        dcc_cua = (ROOT / "plugins" / "dcc-mcp" / "skills" / "dcc-cua" / "SKILL.md").read_text(
            encoding="utf-8"
        ).casefold()
        ui_workflows = (
            ROOT / "plugins" / "dcc-mcp" / "skills" / "dcc-mcp" / "references" / "UI_WORKFLOWS.md"
        ).read_text(encoding="utf-8").casefold()
        for document in (dcc_cua, ui_workflows):
            for term in ("list_apps", "list_windows", "launch_app", "metadata-only"):
                with self.subTest(term=term):
                    self.assertIn(term, document)
        self.assertIn("exact pid/hwnd", ui_workflows)
        self.assertIn("authorized `launch_app`", ui_workflows)
        self.assertIn("exact pid and hwnd", dcc_cua)
        self.assertNotIn("figma", dcc_cua)

    def test_ui_prompts_allow_existing_windows_without_a_launch(self) -> None:
        prompts = (
            ROOT / "plugins/dcc-mcp/skills/dcc-cua/agents/openai.yaml",
            OPENAI_INTERFACE,
        )
        for path in prompts:
            prompt = yaml.safe_load(path.read_text(encoding="utf-8"))["interface"]["default_prompt"]
            with self.subTest(path=path.relative_to(ROOT).as_posix()):
                self.assertIn("without launching an application", prompt)
                self.assertIn(
                    "Use launch_app only when the user requests a launch and the task grant permits it",
                    prompt,
                )
                self.assertIn(
                    "Discovery must not capture pixels, read a DOM or accessibility tree, or send input",
                    prompt,
                )
                if path == OPENAI_INTERFACE:
                    self.assertIn("A continuation reattaches the same authorized process/document", prompt)
                    self.assertIn("zero registry rows do not prove the app is closed", prompt)
                    self.assertIn("Never synthesize identifiers", prompt)
                    self.assertIn("explicit independent new task may use a new instance", prompt)

    def test_snapshot_guidance_requires_both_bound_identifiers(self) -> None:
        workflow = (
            ROOT / "plugins/dcc-mcp/skills/dcc-mcp/references/UI_WORKFLOWS.md"
        ).read_text(encoding="utf-8")
        step = next(line for line in workflow.splitlines() if line.startswith("1. `ui_control__snapshot`"))
        self.assertIn("bound exact `process_id` and `window_handle`", step)
        self.assertNotIn("or `window_title`", step)

    def test_generated_discovery_surfaces_are_current(self) -> None:
        result = subprocess.run(
            [sys.executable, "scripts/sync_product_discovery.py", "--check"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_generated_interface_counts_are_derived_from_the_catalog(self) -> None:
        reduced_catalog = deepcopy(self.catalog)
        reduced_catalog["products"].pop()
        outputs = rendered_outputs(reduced_catalog)

        for path in PLUGIN_MANIFESTS:
            manifest = json.loads(outputs[path])
            with self.subTest(path=path.relative_to(ROOT).as_posix()):
                self.assertIn(
                    f"{len(reduced_catalog['products'])} released creative applications",
                    manifest["description"],
                )

        codex_manifest = json.loads(outputs[PLUGIN_MANIFESTS[1]])
        self.assertIn(
            f"{len(reduced_catalog['products'])} creative products",
            codex_manifest["interface"]["shortDescription"],
        )
        self.assertIn(
            f"{len(reduced_catalog['products'])} released creative applications",
            codex_manifest["interface"]["longDescription"],
        )
        self.assertIn(
            f"Route {len(reduced_catalog['products'])} released creative products",
            outputs[OPENAI_INTERFACE],
        )

    def test_public_distribution_catalog_projects_the_canonical_contract(self) -> None:
        public_catalog = build_catalog(ROOT)
        self.assertEqual(self.catalog["products"], public_catalog["products"])
        self.assertEqual(
            self.catalog["application_routes"], public_catalog["application_routes"]
        )
        self.assertEqual(self.catalog["ui_routing"], public_catalog["ui_routing"])
        self.assertEqual(
            self.catalog["sources"]["released_cli"],
            public_catalog["released_product_source"],
        )

    def test_generated_distribution_document_has_the_complete_product_matrix(self) -> None:
        document = (ROOT / "docs" / "DISTRIBUTION.md").read_text(encoding="utf-8")
        for product in self.catalog["products"]:
            with self.subTest(product=product["id"]):
                self.assertIn(product["display_name"], document)
                self.assertIn(product["repository"], document)
        self.assertIn("DCC-CUA", document)
        self.assertIn("ui-control", document)

    def test_free_first_routing_generic_intent_prefers_available_open_source_host(self) -> None:
        cases = (
            ("Retouch this photo", {"krita", "gimp", "photoshop"}, "image-editing", "krita"),
            ("Edit a video timeline", {"kdenlive", "premiere"}, "video-editing", "kdenlive"),
            ("Video editing for a demo", {"kdenlive", "premiere"}, "video-editing", "kdenlive"),
            ("Edit a video", {"kdenlive", "premiere"}, "video-editing", "kdenlive"),
            ("3D texture painting", {"material-maker", "substance3d_painter"}, "texture-materials", "material-maker"),
            ("3D procedural material", {"material-maker", "substance3d_designer"}, "texture-materials", "material-maker"),
            ("Create a 3D model", {"blender", "maya", "3dsmax"}, "3d-modeling-animation", "blender"),
            (
                "Build a procedural material",
                {"material-maker", "substance3d_designer"},
                "texture-materials",
                "material-maker",
            ),
            ("在三维建模场景中制作道具", {"blender", "maya"}, "3d-modeling-animation", "blender"),
        )
        for query, available, expected_domain, expected_host in cases:
            with self.subTest(query=query):
                result = resolve_free_first_host(
                    query,
                    available_hosts=available,
                    catalog=self.catalog,
                )
                self.assertEqual("preferred_open_source", result["status"])
                self.assertEqual(expected_domain, result["domain_id"])
                self.assertEqual(expected_host, result["product_id"])
                self.assertFalse(result["disclosure_required"])

    def test_free_first_routing_explicit_commercial_host_always_overrides(self) -> None:
        cases = (
            ("Retouch this photo in Adobe Photoshop", {"krita", "gimp", "photoshop"}, "photoshop"),
            ("Create a 3D model in Autodesk Maya", {"blender", "maya"}, "maya"),
            ("Create a model in 3ds Max", {"blender", "3dsmax"}, "3dsmax"),
            ("Edit a video in Premiere Pro", {"kdenlive", "premiere"}, "premiere"),
            ("Composite in After Effects", {"aftereffects"}, "aftereffects"),
            ("Composite a shot in Nuke", {"nuke"}, "nuke"),
            (
                "Paint textures in Substance 3D Painter",
                {"material-maker", "substance3d_painter"},
                "substance3d_painter",
            ),
            (
                "Author a material in Substance Designer",
                {"material-maker", "substance3d_designer"},
                "substance3d_designer",
            ),
            ("Edit this vector in Illustrator", {"illustrator"}, "illustrator"),
            ("Edit this vector in Adobe Illustrator", {"illustrator"}, "illustrator"),
            ("用 Adobe Illustrator 画矢量图", {"illustrator"}, "illustrator"),
            ("Retouch this photo with GIMP", {"krita", "gimp"}, "gimp"),
            ("Create a 3D model in FreeCAD", {"freecad", "blender"}, "freecad"),
            ("在 Excel 中做表", {"office-suite"}, "office-suite"),
        )
        for query, available, expected_host in cases:
            with self.subTest(query=query):
                result = resolve_free_first_host(
                    query,
                    available_hosts=available,
                    catalog=self.catalog,
                )
                self.assertEqual("explicit", result["status"])
                self.assertEqual([expected_host], result["product_ids"])
                self.assertTrue(result["override"])

        non_dcc = resolve_free_first_host(
            "hire an illustrator for the poster",
            available_hosts={"illustrator"},
            catalog=self.catalog,
        )
        self.assertEqual("none", non_dcc["status"])

    def test_free_first_routing_merges_hosts_discloses_unavailability_and_unknown_inventory(
        self,
    ) -> None:
        mixed_hosts = resolve_free_first_host(
            "Retouch this photo in GIMP and Photoshop",
            available_hosts={"gimp", "photoshop"},
            catalog=self.catalog,
        )
        self.assertEqual("ambiguous", mixed_hosts["status"])
        self.assertEqual(["gimp", "photoshop"], mixed_hosts["product_ids"])
        self.assertTrue(mixed_hosts["override"])
        self.assertTrue(mixed_hosts["disclosure_required"])

        curated_ambiguous = resolve_free_first_host(
            "Move the model from Blender to Autodesk Maya.",
            available_hosts={"blender", "maya"},
            catalog=self.catalog,
        )
        self.assertEqual("ambiguous", curated_ambiguous["status"])
        self.assertEqual(["blender", "maya"], curated_ambiguous["product_ids"])
        self.assertTrue(curated_ambiguous["override"])
        self.assertTrue(curated_ambiguous["disclosure_required"])

        for query, host_id in (
            ("Retouch this photo in Photoshop", "photoshop"),
            ("Retouch this photo in GIMP", "gimp"),
        ):
            with self.subTest(query=query):
                missing_host = resolve_free_first_host(
                    query,
                    available_hosts={"krita"},
                    catalog=self.catalog,
                )
                self.assertEqual("explicit_unavailable", missing_host["status"])
                self.assertEqual([host_id], missing_host["product_ids"])
                self.assertTrue(missing_host["override"])
                self.assertTrue(missing_host["disclosure_required"])

        unknown_inventory = resolve_free_first_host(
            "Build a procedural material",
            catalog=self.catalog,
        )
        self.assertEqual("verification_required", unknown_inventory["status"])
        self.assertIsNone(unknown_inventory["product_id"])
        self.assertEqual(["material-maker"], unknown_inventory["candidates"])
        self.assertTrue(unknown_inventory["disclosure_required"])

        unknown_motion = resolve_free_first_host(
            "Build a motion graphics composition",
            catalog=self.catalog,
        )
        self.assertEqual("unavailable", unknown_motion["status"])
        self.assertIsNone(unknown_motion["product_id"])
        self.assertTrue(unknown_motion["disclosure_required"])

    def test_free_first_routing_multi_domain_requests_are_ambiguous(self) -> None:
        cases = (
            (
                "Edit a video timeline of this image",
                {"krita", "kdenlive"},
                ["image-editing", "video-editing"],
                ["kdenlive", "krita"],
            ),
            (
                "Model a 3D character and paint its texture",
                {"blender", "material-maker"},
                ["texture-materials", "3d-modeling-animation"],
                ["blender", "material-maker"],
            ),
            (
                "Cut the video timeline and retouch the photo",
                {"kdenlive"},
                ["image-editing", "video-editing"],
                ["kdenlive"],
            ),
        )
        for query, available, expected_domains, expected_candidates in cases:
            with self.subTest(query=query):
                result = resolve_free_first_host(
                    query,
                    available_hosts=available,
                    catalog=self.catalog,
                )
                self.assertEqual("ambiguous", result["status"])
                self.assertEqual(expected_domains, result["domain_ids"])
                self.assertIsNone(result["product_id"])
                self.assertEqual(expected_candidates, result["candidates"])
                self.assertTrue(result["disclosure_required"])

    def test_free_first_routing_never_reports_non_live_adapters_as_live(self) -> None:
        readiness = self.catalog["free_first_routing"]["host_readiness"]
        for host_id, expected_status in (
            ("photocraft", "experimental"),
            ("filmcraft", "experimental"),
            ("effectcraft", "design_notes"),
            ("deckcraft", "unreleased"),
            ("vectorcraft", "unreleased"),
            ("designcraft", "unreleased"),
            ("figcraft", "unreleased"),
            ("inkscape", "unreleased"),
            ("lightcraft", "released_external"),
        ):
            with self.subTest(host=host_id):
                self.assertEqual(expected_status, readiness[host_id]["status"])
                self.assertFalse(readiness[host_id]["live_eligible"])
                self.assertFalse(readiness[host_id]["catalog_install_available"])

        fallback = resolve_free_first_host(
            "Retouch this photo",
            available_hosts={"photocraft", "lightcraft", "photoshop"},
            catalog=self.catalog,
        )
        self.assertEqual("commercial_fallback_confirm", fallback["status"])
        self.assertIsNone(fallback["product_id"])
        self.assertEqual(["photoshop"], fallback["commercial_candidates"])
        self.assertTrue(fallback["disclosure_required"])

        motion_unavailable = resolve_free_first_host(
            "Build a motion graphics composition",
            available_hosts={"effectcraft", "anicraft"},
            catalog=self.catalog,
        )
        self.assertEqual("unavailable", motion_unavailable["status"])
        self.assertIsNone(motion_unavailable["product_id"])
        self.assertTrue(motion_unavailable["disclosure_required"])

        video_unavailable = resolve_free_first_host(
            "Edit a video timeline",
            available_hosts={"filmcraft"},
            catalog=self.catalog,
        )
        self.assertEqual("unavailable", video_unavailable["status"])
        self.assertIsNone(video_unavailable["product_id"])
        self.assertTrue(video_unavailable["disclosure_required"])

        for query, host_id in (
            ("Edit this image in PhotoCraft", "photocraft"),
            ("Create slides in DeckCraft", "deckcraft"),
        ):
            with self.subTest(query=query):
                result = resolve_free_first_host(
                    query,
                    available_hosts={host_id},
                    catalog=self.catalog,
                )
                self.assertEqual("explicit_unavailable", result["status"])
                self.assertEqual([host_id], result["product_ids"])
                self.assertTrue(result["disclosure_required"])

    def test_free_first_routing_mutations_reject_false_live_status(self) -> None:
        missing = deepcopy(self.catalog)
        del missing["free_first_routing"]

        no_override = deepcopy(self.catalog)
        no_override["free_first_routing"]["explicit_host_override"] = False

        photocraft_live = deepcopy(self.catalog)
        photocraft_live["free_first_routing"]["host_readiness"]["photocraft"].update(
            {"status": "released", "live_eligible": True}
        )

        filmcraft_live = deepcopy(self.catalog)
        filmcraft_live["free_first_routing"]["host_readiness"]["filmcraft"]["live_eligible"] = True

        effectcraft_released = deepcopy(self.catalog)
        effectcraft_released["free_first_routing"]["host_readiness"]["effectcraft"]["status"] = (
            "released"
        )

        deckcraft_live = deepcopy(self.catalog)
        deckcraft_live["free_first_routing"]["host_readiness"]["deckcraft"].update(
            {"status": "released", "live_eligible": True}
        )

        material_maker_installable = deepcopy(self.catalog)
        material_maker_installable["free_first_routing"]["host_readiness"]["material-maker"][
            "catalog_install_available"
        ] = True

        for mutation in (
            missing,
            no_override,
            photocraft_live,
            filmcraft_live,
            effectcraft_released,
            deckcraft_live,
            material_maker_installable,
        ):
            with self.subTest(), self.assertRaises(ValueError):
                validate_product_catalog(mutation)


if __name__ == "__main__":
    unittest.main()
