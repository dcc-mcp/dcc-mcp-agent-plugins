"""Smithery publication request contract tests."""

import unittest
import json
from tempfile import TemporaryDirectory
from pathlib import Path
from io import BytesIO
from unittest.mock import patch
from urllib.error import HTTPError

from scripts.product_discovery import _load_workflow_yaml

from scripts import smithery_sync


class SmitheryPublicationTests(unittest.TestCase):
    def test_existing_mixed_case_namespaces_remain_valid(self):
        with TemporaryDirectory() as temporary:
            manifest = Path(temporary) / "manifest.json"
            data = json.loads(smithery_sync.MANIFEST.read_text(encoding="utf-8"))
            for namespace in ("loonghao", "MUmerRazzaq", "../outside", "space name"):
                with self.subTest(namespace=namespace):
                    data["namespace"] = namespace
                    manifest.write_text(json.dumps(data), encoding="utf-8")
                    if namespace in ("loonghao", "MUmerRazzaq"):
                        self.assertTrue(smithery_sync.validate_manifest(manifest))
                    else:
                        with self.assertRaisesRegex(ValueError, "valid namespace"):
                            smithery_sync.validate_manifest(manifest)

    def test_publish_identifies_the_official_client(self):
        response = BytesIO(b'{"namespace":"dcc-mcp","slug":"dcc-cua"}')
        skill = {
            "slug": "dcc-cua",
            "git_url": "https://github.com/dcc-mcp/dcc-mcp-agent-plugins",
        }

        with patch.object(smithery_sync, "urlopen", return_value=response) as open_url:
            result = smithery_sync.publish("dcc-mcp", skill, "test-token")

        request = open_url.call_args.args[0]
        self.assertEqual(smithery_sync.USER_AGENT, request.get_header("User-agent"))
        self.assertEqual("dcc-cua", result["slug"])

    def test_existing_namespace_does_not_require_provisioning(self):
        with patch.object(smithery_sync, "publish", return_value={}) as publish, \
                patch.object(smithery_sync, "ensure_namespace") as ensure:
            smithery_sync.publish_all("loonghao", [{"slug": "dcc-cua"}], "token")
        publish.assert_called_once()
        ensure.assert_not_called()

    def test_only_missing_namespace_is_provisioned_then_retried(self):
        missing = HTTPError("https://api.smithery.ai/skills/loonghao/dcc-cua", 404,
                            "Not Found", {}, BytesIO(b'{"code":"NAMESPACE_NOT_FOUND"}'))
        skills = [{"slug": "dcc-cua"}, {"slug": "dcc-mcp"}]
        with patch.object(smithery_sync, "publish", side_effect=[missing, {}, {}]) as publish, \
                patch.object(smithery_sync, "ensure_namespace") as ensure:
            smithery_sync.publish_all("loonghao", skills, "token")
        ensure.assert_called_once_with("loonghao", "token")
        self.assertEqual([call.args[1] for call in publish.call_args_list],
                         [skills[0], skills[0], skills[1]])

    def test_other_failures_preserve_details_and_do_not_provision(self):
        for status, body in ((403, b'{"code":"FORBIDDEN"}'),
                             (404, b'{"code":"SKILL_NOT_FOUND"}'),
                             (503, b"temporarily unavailable")):
            with self.subTest(status=status):
                error = HTTPError("https://api.smithery.ai/skills/loonghao/dcc-cua",
                                  status, "Failed", {}, BytesIO(body))
                with patch.object(smithery_sync, "publish", side_effect=error), \
                        patch.object(smithery_sync, "ensure_namespace") as ensure:
                    with self.assertRaises(HTTPError) as raised:
                        smithery_sync.publish_all("loonghao", [{"slug": "dcc-cua"}], "token")
                ensure.assert_not_called()
                self.assertEqual(raised.exception.read(), body)

    def test_namespace_creation_checks_identity(self):
        with patch.object(smithery_sync, "urlopen", return_value=BytesIO(b'{"name":"loonghao"}')) as open_url:
            smithery_sync.ensure_namespace("loonghao", "token")
        request = open_url.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.smithery.ai/namespaces/loonghao")
        self.assertEqual(request.get_method(), "PUT")
        with patch.object(smithery_sync, "urlopen", return_value=BytesIO(b'{"name":"someone-else"}')):
            with self.assertRaisesRegex(ValueError, "namespace identity"):
                smithery_sync.ensure_namespace("loonghao", "token")

    def test_recovery_workflow_only_publishes_on_explicit_dispatch(self):
        path = smithery_sync.REPO_ROOT / ".github/workflows/publish-smithery.yml"
        workflow = _load_workflow_yaml(path.read_text(encoding="utf-8"), str(path))
        self.assertEqual(workflow["permissions"], {"contents": "read"})
        steps = workflow["jobs"]["sync"]["steps"]
        publish = next(step for step in steps if step.get("name") == "Publish Skills")
        self.assertEqual(publish["if"],
                         "github.event_name == 'workflow_dispatch' && inputs.publish")
        self.assertEqual(publish["env"], {"SMITHERY_API_KEY": "${{ secrets.SMITHERY_API_KEY }}"})
        self.assertFalse(any("env" in step for step in steps if step != publish))
