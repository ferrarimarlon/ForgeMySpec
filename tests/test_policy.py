from __future__ import annotations

import os
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest.mock import patch

from support import ROOT

from forgemyspec.nlp_policy import load_compiler_policy


class ConfigAndPolicyTests(unittest.TestCase):
    def test_load_compiler_policy_applies_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            policy_path = Path(tmp_dir) / "policy.yaml"
            policy_path.write_text(
                textwrap.dedent(
                    """
                    min_items:
                      actions: 3
                      hypotheses: 2
                    allowed_action_types:
                      - implement
                      - validate
                    lint_min_passing_score: 80
                    required_metadata_fields:
                      - source_prompt
                      - generator
                    """
                ).strip()
                + "\n",
                encoding="utf-8",
            )

            policy = load_compiler_policy(str(policy_path))

        self.assertEqual(policy.min_items["actions"], 3)
        self.assertEqual(policy.min_items["hypotheses"], 2)
        self.assertEqual(policy.allowed_action_types, {"implement", "validate"})
        self.assertEqual(policy.lint_min_passing_score, 80)
        self.assertEqual(policy.required_metadata_fields, {"source_prompt", "generator"})


if __name__ == "__main__":
    unittest.main()
