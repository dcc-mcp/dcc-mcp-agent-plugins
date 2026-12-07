"""Regression coverage for ClawHub publication."""

from __future__ import annotations

from pathlib import Path
import os
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from scripts import clawhub_sync
from scripts.product_discovery import _load_workflow_yaml


ROOT = Path(__file__).resolve().parent.parent


def workflow(relative: str) -> dict:
    path = ROOT / relative
    return _load_workflow_yaml(path.read_text(encoding="utf-8"), relative)


class SkillPublicationWorkflowTests(unittest.TestCase):
    def test_recovery_tag_is_validated_before_checkout(self) -> None:
        document = workflow(".github/workflows/release.yml")
        job = document["jobs"]["resolve-tag"]
        source = job["steps"][0]["run"].split("<<'PY'\n", 1)[1].rsplit("\nPY", 1)[0]
        for tag, accepted in (("v0.19.141", True), ("main", False),
                              ("v1.2.3-rc1", False), ("v01.2.3", False),
                              ("v1.2.3\nmain", False), ("v1.2.3; echo unsafe", False)):
            with self.subTest(tag=tag), TemporaryDirectory() as directory:
                output = Path(directory) / "outputs.txt"
                result = subprocess.run([sys.executable, "-c", source],
                                        env=dict(os.environ, RELEASE_TAG=tag, GITHUB_OUTPUT=str(output)),
                                        capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode == 0, accepted, result.stderr)
                if accepted:
                    self.assertEqual(output.read_text(), f"tag={tag}\n")
                else:
                    self.assertFalse(output.exists())

    def test_recovery_pins_publishers_to_the_validated_tag_source(self) -> None:
        document = workflow(".github/workflows/release.yml")
        jobs = document["jobs"]
        self.assertEqual(document["concurrency"]["group"],
                         "release-v2-${{ inputs.tag || github.ref_name }}")
        self.assertEqual(jobs["github-release"]["needs"], "resolve-tag")
        checkout = jobs["github-release"]["steps"][0]
        self.assertEqual(checkout["with"]["ref"], "refs/tags/${{ needs.resolve-tag.outputs.tag }}")
        source = "${{ needs.github-release.outputs.source-sha }}"
        for name in ("publish-clawhub", "publish-skillhub"):
            self.assertEqual(jobs[name]["with"]["checkout-ref"], source)
        for name in ("publish-smithery", "publish-npm", "verify-public-install"):
            self.assertEqual(jobs[name]["steps"][0]["with"]["ref"], source)
        commands = "\n".join(step.get("run", "") for step in jobs["github-release"]["steps"])
        self.assertIn('test "$(git rev-parse \'FETCH_HEAD^{commit}\')" = "$RELEASE_SOURCE"', commands)
        self.assertNotIn("--clobber", commands)

    def test_release_includes_the_versioned_shared_installer_archive(self) -> None:
        document = workflow(".github/workflows/release.yml")
        steps = document["jobs"]["github-release"]["steps"]
        commands = "\n".join(step.get("run", "") for step in steps)
        self.assertIn("npm pack ./dist/npm --pack-destination dist", commands)
        self.assertIn("dist/*.tgz", commands)

    def test_clawhub_pin_has_an_explicit_supported_node_runtime(self) -> None:
        document = workflow(".github/workflows/clawhub.yml")
        self.assertEqual("clawhub@0.24.1", document["env"]["CLAWHUB_CLI_PACKAGE"])
        steps = document["jobs"]["sync-skills"]["steps"]
        node = next(step for step in steps if step.get("uses", "").startswith("actions/setup-node@"))
        self.assertEqual("24", node["with"]["node-version"])
        self.assertLess(steps.index(node), next(i for i, step in enumerate(steps)
                                             if step.get("name") == "Login to ClawHub"))

    def test_main_publish_wrapper_requires_explicit_manual_opt_in(self) -> None:
        document = workflow(".github/workflows/publish-clawhub.yml")
        self.assertEqual({"main"}, set(document["on"]["push"]["branches"]))
        self.assertNotIn("pull_request", document["on"])
        publish = document["jobs"]["publish"]
        self.assertEqual("./.github/workflows/clawhub.yml", publish["uses"])
        self.assertEqual("${{ github.sha }}", publish["with"]["checkout-ref"])
        self.assertIs(True, publish["with"]["publish"])
        self.assertEqual("inherit", publish["secrets"])
        self.assertEqual(
            "${{ github.event_name == 'workflow_dispatch' && inputs.publish == true }}",
            publish["if"],
        )
        switch = document["on"]["workflow_dispatch"]["inputs"]["publish"]
        self.assertEqual("boolean", switch["type"])
        self.assertIs(False, switch["default"])
        self.assertIs(False, switch["required"])

    def test_manual_publication_defaults_off_on_all_entry_points(self) -> None:
        document = workflow(".github/workflows/clawhub.yml")
        for trigger in ("workflow_call", "workflow_dispatch"):
            switch = document["on"][trigger]["inputs"]["publish"]
            self.assertEqual("boolean", switch["type"])
            self.assertIs(False, switch["default"])
        wrapper = workflow(".github/workflows/publish-clawhub.yml")
        condition = wrapper["jobs"]["publish"]["if"]
        # Evaluate the constrained expression after the exact-shape assertion
        # above, covering malicious/stale true input on a push as well.
        expression = condition.removeprefix("${{ ").removesuffix(" }}")
        expression = expression.replace("github.event_name", "event").replace("inputs.publish", "publish")
        expression = expression.replace("&&", "and").replace("true", "True")
        for event, publish, expected in (
            ("push", False, False), ("push", True, False),
            ("workflow_dispatch", False, False), ("workflow_dispatch", True, True),
            ("pull_request", True, False),
        ):
            with self.subTest(event=event, publish=publish):
                self.assertIs(expected, eval(expression, {"__builtins__": {}}, {"event": event, "publish": publish}))

    def test_public_verification_can_retry_without_upload_credentials(self) -> None:
        document = workflow(".github/workflows/clawhub.yml")
        job = document["jobs"]["verify-public"]
        self.assertEqual("sync-skills", job["needs"])
        self.assertEqual("${{ needs.sync-skills.outputs.release-commit }}", job["steps"][0]["with"]["ref"])
        self.assertEqual("inputs.publish || inputs.verify-public", job["if"])
        self.assertEqual(["python -m scripts.verify_clawhub_release"],
                         [step["run"] for step in job["steps"] if "run" in step])
        self.assertNotIn("secrets.", str(job))

    def test_reusable_workflow_honors_explicit_publish_input(self) -> None:
        document = workflow(".github/workflows/clawhub.yml")
        steps = document["jobs"]["sync-skills"]["steps"]
        by_name = {step.get("name"): step for step in steps if step.get("name")}
        self.assertEqual("inputs.publish", by_name["Require ClawHub token"]["if"])
        self.assertEqual("inputs.publish", by_name["Login to ClawHub"]["if"])
        self.assertEqual("${{ !inputs.publish }}", by_name["Dry-run ClawHub publish"]["if"])
        self.assertEqual("inputs.publish", by_name["Publish Skills to ClawHub"]["if"])

        commands = [step.get("run", "") for step in steps]
        self.assertLess(
            commands.index("python -m unittest discover -s tests -q"),
            commands.index("python scripts/clawhub_sync.py --archive-dir dist/skills"),
        )
        self.assertIn("python scripts/clawhub_sync.py --dry-run --archive-dir dist/skills", commands)
        self.assertFalse(any("package_openclaw_skill.py" in command for command in commands))


class StagedSkillPublicationTests(unittest.TestCase):
    def test_archive_preview_and_upload_share_the_clean_payload(self) -> None:
        for dry_run in (False, True):
            with self.subTest(dry_run=dry_run), TemporaryDirectory() as temporary:
                root = Path(temporary).resolve()
                source = root / "fixture"
                expected = {
                    "SKILL.md": b"---\nname: fixture\nversion: 1.2.3\nlicense: MIT-0\n---\n",
                    "agents/openai.yaml": b"interface: {}\n",
                    "scripts/tool.py": b"print('legitimate source')\n",
                }
                generated = {
                    "scripts/__pycache__/tool.cpython-312.pyc": b"stale cache",
                    "scripts/legacy.PYC": b"old bytecode",
                    "scripts/optimized.pyo": b"optimized bytecode",
                    "scripts/__pycache__/nested.txt": b"cache auxiliary file",
                }
                for relative, content in {**expected, **generated}.items():
                    target = source / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(content)
                previews = []
                uploaded = []
                archive_dir = root / "archives"

                def payload(cmd):
                    stage = Path(cmd[cmd.index("publish") + 1])
                    self.assertNotEqual(stage, source)
                    return stage, {p.relative_to(stage).as_posix(): p.read_bytes()
                                   for p in stage.rglob("*") if p.is_file()}

                def preview(cmd, **kwargs):
                    stage, contents = payload(cmd)
                    previews.append((stage, contents))
                    return len(contents), "a" * 64

                def upload(cmd, **kwargs):
                    uploaded.append(payload(cmd))
                    return subprocess.CompletedProcess(cmd, 0, "{}", "")

                entry = {"path": "fixture", "slug": "fixture", "version": "1.2.3", "owner": "test-owner"}
                with patch.object(clawhub_sync, "REPO_ROOT", root), \
                     patch.object(clawhub_sync, "skill_version", return_value="1.2.3"), \
                     patch.object(clawhub_sync.dcc_mcp_core, "validate_skill") as validate, \
                     patch.object(clawhub_sync, "preview_publish_metadata", side_effect=preview), \
                     patch.object(clawhub_sync, "clawhub_file_fingerprint", return_value="a" * 64), \
                     patch.object(clawhub_sync, "verify_uploaded_version", return_value=True), \
                     patch.object(clawhub_sync.subprocess, "run", side_effect=upload):
                    self.assertEqual(
                        0, clawhub_sync.publish_one(entry, dry_run=dry_run, cli="unused", archive_dir=archive_dir)
                    )
                self.assertEqual(expected, previews[0][1])
                validate.assert_called_once_with(str(previews[0][0]))
                self.assertEqual([] if dry_run else previews, uploaded)
                self.assertFalse(previews[0][0].exists(), "temporary staging was not removed")
                with ZipFile(archive_dir / "fixture-1.2.3.zip") as archive:
                    self.assertEqual(
                        expected,
                        {name.partition("/")[2]: archive.read(name) for name in archive.namelist()},
                    )
                for relative, content in generated.items():
                    self.assertEqual(content, (source / relative).read_bytes())

    def test_preview_fingerprint_mismatch_blocks_archive_and_upload(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "SKILL.md").write_text("---\nlicense: MIT-0\n---\n", encoding="utf-8")
            with patch.object(clawhub_sync, "skill_version", return_value="1.2.3"), \
                 patch.object(clawhub_sync.dcc_mcp_core, "validate_skill"), \
                 patch.object(clawhub_sync, "clawhub_file_fingerprint", return_value="a" * 64), \
                 patch.object(clawhub_sync, "preview_publish_metadata", return_value=(1, "b" * 64)), \
                 patch.object(clawhub_sync.subprocess, "run") as upload:
                archive_dir = root / "archives"
                with self.assertRaisesRegex(ValueError, "fingerprint differs"):
                    clawhub_sync.publish_staged_skill(
                        root, "fixture", "owner", "1.2.3", dry_run=False, cli="unused", archive_dir=archive_dir,
                    )
                upload.assert_not_called()
                self.assertFalse(archive_dir.exists())

if __name__ == "__main__":
    unittest.main()
