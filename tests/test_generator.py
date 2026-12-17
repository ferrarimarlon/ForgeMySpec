from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from support import make_valid_spec_data

from forgemyspec.generator import load_spec, spec_to_yaml, write_spec
from forgemyspec.models import Action, Context, Hypothesis, Spec


class GeneratorTests(unittest.TestCase):
    def test_spec_yaml_round_trip(self) -> None:
        data = make_valid_spec_data()
        spec = Spec(
            version=data["version"], title=data["title"], objective=data["objective"],
            context=Context(**data["context"]), constraints=data["constraints"],
            success_criteria=data["success_criteria"],
            hypotheses=[Hypothesis(**item) for item in data["hypotheses"]],
            required_evidence=data["required_evidence"], actions=[Action(**item) for item in data["actions"]],
            decision_rules=data["decision_rules"], execution_mode=data["execution_mode"], metadata=data["metadata"],
        )

        with tempfile.TemporaryDirectory() as tmp_dir:
            spec_path = Path(tmp_dir) / "spec.yaml"
            write_spec(spec, str(spec_path))
            loaded = load_spec(str(spec_path))

        self.assertEqual(loaded["title"], spec.title)
        self.assertEqual(loaded["metadata"]["source_prompt"], data["metadata"]["source_prompt"])
        self.assertIn("objective:", spec_to_yaml(spec))


if __name__ == "__main__":
    unittest.main()
