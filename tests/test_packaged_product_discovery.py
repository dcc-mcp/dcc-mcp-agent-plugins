"""Package parity checks for the canonical product discovery contract."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from scripts.build_npm_package import copy_skill
from scripts.product_discovery import load_product_catalog, resolve_product_intent

ROOT = Path(__file__).resolve().parent.parent


class PackagedProductDiscoveryTests(unittest.TestCase):
    def test_npm_skill_copy_uses_the_canonical_archive_file_policy(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            destination = root / "destination"
            (source / "scripts" / "__pycache__").mkdir(parents=True)
            (source / "SKILL.md").write_text("# Skill\n", encoding="utf-8")
            (source / "scripts" / "tool.py").write_text("pass\n", encoding="utf-8")
            (source / "scripts" / "__pycache__" / "tool.pyc").write_bytes(b"bytecode")
            (source / "scripts" / "tool.pyo").write_bytes(b"optimized-bytecode")

            copy_skill(source, destination)

            self.assertEqual(
                ["SKILL.md", "scripts/tool.py"],
                sorted(
                    path.relative_to(destination).as_posix()
                    for path in destination.rglob("*")
                    if path.is_file()
                ),
            )

    def test_npm_and_standalone_skill_outputs_carry_the_same_catalog(self) -> None:
        canonical = load_product_catalog()
        with TemporaryDirectory() as directory:
            output = Path(directory)
            npm = output / "npm"
            npm_result = subprocess.run(
                [sys.executable, "scripts/build_npm_package.py", "--output", str(npm)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(0, npm_result.returncode, npm_result.stdout + npm_result.stderr)
            npm_catalog = json.loads((npm / "catalog.json").read_text(encoding="utf-8"))
            self.assertEqual(canonical["products"], npm_catalog["products"])
            self.assertEqual(canonical["ui_routing"], npm_catalog["ui_routing"])
            self.assertEqual(
                [],
                [
                    path.relative_to(npm).as_posix()
                    for path in npm.rglob("*")
                    if path.is_file()
                    and (
                        "__pycache__" in path.parts
                        or path.suffix.lower() in {".pyc", ".pyo"}
                    )
                ],
            )
            self.assertEqual(
                canonical,
                json.loads(
                    (
                        npm
                        / "skills"
                        / "dcc-mcp"
                        / "references"
                        / "PRODUCTS.json"
                    ).read_text(encoding="utf-8")
                ),
            )

            skills = output / "skills"
            zip_result = subprocess.run(
                [
                    sys.executable,
                    "scripts/package_openclaw_skill.py",
                    ".github/clawhub-skills.json",
                    str(skills),
                    "--manifest",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(0, zip_result.returncode, zip_result.stdout + zip_result.stderr)
            archives = list(skills.glob("dcc-mcp-[0-9]*.zip"))
            self.assertEqual(1, len(archives))
            with ZipFile(archives[0]) as archive:
                for helper in ("check_cli.py", "dcc_gateway.py", "gateway_endpoint.py", "read_tutorial.py"):
                    relative = f"scripts/{helper}"
                    self.assertNotIn(f"dcc-mcp/{relative}", archive.namelist())
                    self.assertFalse((npm / "skills" / "dcc-mcp" / relative).exists())
                packaged = json.loads(
                    archive.read("dcc-mcp/references/PRODUCTS.json").decode("utf-8")
                )
            self.assertEqual(canonical, packaged)
            for relative in (
                "scripts/first_run_report.py",
                "references/FIRST_RUN.md",
                "references/SOFTWARE_REQUEST.md",
            ):
                expected = (ROOT / "plugins/dcc-mcp/skills/dcc-mcp" / relative).read_bytes()
                self.assertEqual(expected, (npm / "skills/dcc-mcp" / relative).read_bytes())
                with ZipFile(archives[0]) as archive:
                    self.assertEqual(expected, archive.read(f"dcc-mcp/{relative}"))

            projection_guide = ROOT / "plugins/dcc-mcp/skills/dcc-mcp/references/BACKPACK_MODELING.md"
            projection_text = projection_guide.read_text(encoding="utf-8")
            self.assertIn("response_projection", projection_text)

            terminal_discoveries = (
                "task-jsonl",
                "mcp-server",
                "manifest.core_bridge.terminal_task",
            )
            for needle in terminal_discoveries:
                self.assertIn(needle, projection_text)
            self.assertIn("dcc_cua_record_task_outcome", projection_text)
            self.assertIn("dcc_cua_record_model_usage", projection_text)
            self.assertIn("dcc_cua_metrics", projection_text)
            self.assertIn("elapsed_ms", projection_text)
            self.assertIn("same connection", projection_text.lower())

            adaptive = (
                "references/backpack-modeling/references/decision-programs.md",
                "references/backpack-modeling/references/native-ui.md",
                "references/backpack-modeling/scripts/checkpoint_plan.py",
                "references/backpack-modeling/scripts/index_workflows.py",
                "references/backpack-modeling/scripts/task_jsonl_modeling.py",
            )
            expected_bytes = {
                relative: (ROOT / "plugins/dcc-mcp/skills/dcc-mcp" / relative).read_bytes()
                for relative in adaptive
            }
            for relative, expected in expected_bytes.items():
                self.assertEqual(expected, (npm / "skills/dcc-mcp" / relative).read_bytes())
                with ZipFile(archives[0]) as archive:
                    self.assertEqual(expected, archive.read(f"dcc-mcp/{relative}"))

            installed_modules = npm / "skills/dcc-mcp/references/backpack-modeling/scripts"
            imported = subprocess.run(
                [
                    sys.executable, "-I", "-B", "-c",
                    "import sys; sys.path.insert(0, sys.argv[1]); "
                    "from checkpoint_plan import Action, AskPlanner, Batch, Binding, Proof, Readback, run_plan, run_program; "
                    "from index_workflows import compile_notes; "
                    "assert callable(run_plan) and callable(run_program) and callable(compile_notes)",
                    str(installed_modules),
                ],
                cwd=output,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(0, imported.returncode, imported.stdout + imported.stderr)
            task_jsonl_help = subprocess.run(
                [
                    sys.executable, "-B",
                    str(installed_modules / "task_jsonl_modeling.py"),
                    "--help",
                ],
                cwd=output,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(0, task_jsonl_help.returncode, task_jsonl_help.stdout + task_jsonl_help.stderr)
            self.assertIn("--repo", task_jsonl_help.stdout)
            self.assertIn("--output", task_jsonl_help.stdout)

            source_manifest = json.loads(
                (ROOT / "plugins/dcc-mcp/skills/dcc-mcp/references/backpack-modeling/source.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertNotIn("downstream_override", source_manifest)
            regression = subprocess.run(
                [
                    sys.executable, "-I", "-B",
                    str(ROOT / "tests" / "checkpoint_override_regression.py"),
                    str(installed_modules),
                ],
                cwd=output,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(0, regression.returncode, regression.stdout + regression.stderr)

            if "downstream_override" in source_manifest:
                override = source_manifest["downstream_override"]
                self.assertEqual("scripts/checkpoint_plan.py", override["path"])
                self.assertEqual(source_manifest["commit"], override["upstream_commit"])
                self.assertEqual(
                    source_manifest["sha256"]["scripts/checkpoint_plan.py"],
                    override["downstream_sha256"],
                )
                override_bytes = (ROOT / override["source"]).read_bytes()
                normalized_override = override_bytes.replace(b"\r\n", b"\n")
                self.assertEqual(
                    normalized_override,
                    expected_bytes["references/backpack-modeling/scripts/checkpoint_plan.py"],
                )
                self.assertEqual(
                    hashlib.sha256(normalized_override).hexdigest(),
                    override["downstream_sha256"],
                )
                patched = (
                    b"            # Journal applied proofs and pending actions in one write before\n"
                    b"            # dispatch, so resume never sees a partial batch or replays it.\n"
                    b"            for action in applied:\n"
                    b"                entries[action.id] = {\n"
                    b"                    \"status\": \"verified\",\n"
                    b"                    \"evidence\": deepcopy(proofs[action.id].evidence) or {},\n"
                    b"                }\n"
                )
                original = (
                    b"            for action in batch.actions:\n"
                    b"                entries.setdefault(action.id, {\"status\": \"in_flight\", \"evidence\": {}})\n"
                )
                # Undo the unrelated downstream durability fix as well, so the
                # reconstructed bytes are the exact upstream checkpoint module.
                durability_patch = (
                    b"    if path.is_dir():\n"
                    b"        if os.name != \"nt\":\n"
                    b"            _sync_directory(path.parent)\n"
                    b"        return\n"
                )
                upstream_bytes = normalized_override.replace(
                    durability_patch, b"    if path.is_dir():\n        return\n"
                ).replace(patched, original)
                self.assertNotEqual(normalized_override, upstream_bytes)
                self.assertEqual(
                    hashlib.sha256(upstream_bytes).hexdigest(),
                    override["upstream_sha256"],
                )
                with TemporaryDirectory() as upstream_directory:
                    upstream_modules = Path(upstream_directory) / "scripts"
                    upstream_modules.mkdir()
                    (upstream_modules / "checkpoint_plan.py").write_bytes(upstream_bytes)
                    negative = subprocess.run(
                        [
                            sys.executable, "-I", "-B",
                            str(ROOT / "tests" / "checkpoint_override_regression.py"),
                            str(upstream_modules),
                        ],
                        cwd=upstream_directory,
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                self.assertNotEqual(0, negative.returncode)
                self.assertIn("AssertionError", negative.stderr)

            routing = (ROOT / "plugins/dcc-mcp/skills/dcc-cua/SKILL.md").read_bytes()
            self.assertIn(b"response_projection", routing)
            for needle in terminal_discoveries:
                self.assertIn(needle.encode("utf-8"), routing)
            self.assertIn(b"dcc_cua_record_task_outcome", routing)
            self.assertIn(b"dcc_cua_record_model_usage", routing)
            self.assertIn(b"dcc_cua_metrics", routing)
            self.assertIn(b"elapsed_ms", routing)
            self.assertEqual(routing, (npm / "skills/dcc-cua/SKILL.md").read_bytes())
            routing_archives = list(skills.glob("dcc-cua-[0-9]*.zip"))
            self.assertEqual(1, len(routing_archives))
            with ZipFile(routing_archives[0]) as archive:
                self.assertEqual(routing, archive.read("dcc-cua/SKILL.md"))

            canonical_references = (
                "SKILL.md",
                "references/BACKPACK_MODELING.md",
            )
            for relative in canonical_references:
                expected = (ROOT / "plugins/dcc-mcp/skills/dcc-mcp" / relative).read_bytes()
                self.assertEqual(expected, (npm / "skills/dcc-mcp" / relative).read_bytes())
                with ZipFile(archives[0]) as archive:
                    self.assertEqual(expected, archive.read(f"dcc-mcp/{relative}"))

    def test_unreal_chinese_identity_reaches_every_installable_projection(self) -> None:
        alias = "虚幻引擎"
        canonical = load_product_catalog()
        unreal = next(product for product in canonical["products"] if product["id"] == "unreal")
        self.assertIn(alias, unreal["aliases"])
        self.assertEqual(
            {"status": "match", "product_ids": ["unreal"]},
            resolve_product_intent("在虚幻引擎中创建关卡", canonical),
        )

        source_surfaces = (
            ROOT / "plugins" / "dcc-mcp" / "skills" / "dcc-mcp" / "SKILL.md",
            ROOT / "plugins" / "dcc-mcp" / "plugin.json",
            ROOT / "plugins" / "dcc-mcp" / ".codex-plugin" / "plugin.json",
            ROOT / "plugins" / "dcc-mcp" / ".claude-plugin" / "plugin.json",
            ROOT / "plugins" / "dcc-mcp" / ".codebuddy-plugin" / "plugin.json",
        )
        for surface in source_surfaces:
            with self.subTest(surface=surface.relative_to(ROOT).as_posix()):
                self.assertIn(alias, surface.read_text(encoding="utf-8"))

        with TemporaryDirectory() as directory:
            output = Path(directory)
            npm = output / "npm"
            npm_result = subprocess.run(
                [sys.executable, "scripts/build_npm_package.py", "--output", str(npm)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(0, npm_result.returncode, npm_result.stdout + npm_result.stderr)
            self.assertIn(alias, (npm / "catalog.json").read_text(encoding="utf-8"))
            self.assertIn(
                alias,
                (npm / "skills" / "dcc-mcp" / "SKILL.md").read_text(encoding="utf-8"),
            )

            skills = output / "skills"
            zip_result = subprocess.run(
                [
                    sys.executable,
                    "scripts/package_openclaw_skill.py",
                    ".github/clawhub-skills.json",
                    str(skills),
                    "--manifest",
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(0, zip_result.returncode, zip_result.stdout + zip_result.stderr)
            archive = next(skills.glob("dcc-mcp-[0-9]*.zip"))
            with ZipFile(archive) as packaged_skill:
                self.assertIn(alias, packaged_skill.read("dcc-mcp/SKILL.md").decode("utf-8"))

        workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertIn(f'grep -q "{alias}" "$path/skills/dcc-mcp/SKILL.md"', workflow)
        self.assertIn('archive.read("dcc-mcp/skills/dcc-mcp/SKILL.md")', workflow)


if __name__ == "__main__":
    unittest.main()
