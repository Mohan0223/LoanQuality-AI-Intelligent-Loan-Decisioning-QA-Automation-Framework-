"""Do not expose masking values outside CI or allow injected workflow commands."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mask_ci_values import emit_masks  # noqa: E402


class CIMaskingTests(unittest.TestCase):
    def test_local_execution_never_emits_private_values(self):
        output = []
        self.assertEqual(
            emit_masks({"private-fixture-value"}, output.append, github_actions=False), 0
        )
        self.assertEqual(output, [])

    def test_newlines_cannot_inject_a_second_workflow_command(self):
        output = []
        emit_masks({"private-value\n::warning::injected"}, output.append, github_actions=True)
        self.assertEqual(len(output), 1)
        self.assertNotIn("\n", output[0])
        self.assertTrue(output[0].startswith("::add-mask::"))
