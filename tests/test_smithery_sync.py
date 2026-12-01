"""Smithery publication request contract tests."""

import unittest
from io import BytesIO
from unittest.mock import patch

from scripts import smithery_sync


class SmitheryPublicationTests(unittest.TestCase):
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
