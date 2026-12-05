import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

import yaml

from forgemyspec import board, recheck

TESTS = "import unittest\nfrom calc import keep\n\n\nclass T(unittest.TestCase):\n"
ABOVE = "    def test_above(self):\n        self.assertTrue(keep(20))\n"
BELOW = "    def test_below(self):\n        self.assertFalse(keep(10))\n"
REQ = """
- id: {rid}
  status: done
  name: {name}
  model: {{}}
  flow:
  - {{step: {flow}}}
  examples:
  - {{given: {given}, then: fica}}
  steps:
{steps}"""


class RecheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        (self.root / "tests").mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def _tests(self, *bodies):
        (self.root / "tests" / "test_calc.py").write_text(TESTS + "\n".join(bodies))

    def _reqs(self, *reqs):
        shutil.rmtree(self.root / "forgemyspec-bundle", ignore_errors=True)
        for rid, name, checks, given, flow in reqs:
            steps = "".join(f"  - {{do: passo, check: 'test: test_calc.T.{c}', case: 1}}\n" for c in checks)
            r = yaml.safe_load(REQ.format(rid=rid, name=name, steps=steps, given=given, flow=flow))[0]
            spec = {("success_criteria" if k == "steps" else k): v for k, v in r.items() if k != "id"}
            folder = self.root / "forgemyspec-bundle" / rid
            folder.mkdir(parents=True)
            (folder / "spec.yaml").write_text(yaml.safe_dump(spec, allow_unicode=True, sort_keys=False))

    def _r(self, rid):
        return next(r for r in board.load(self.root) if r["id"] == rid)

    def _say(self, text):
        time.sleep(0.01)
        board.hook_prompt({"cwd": str(self.root), "prompt": text})

    def _approved(self, *reqs):
        """Requirements written, approved by the user and locked with the tests as they are."""
        self._reqs(*reqs)
        for rid, *_ in reqs:
            self._say(f"aprovo {rid} {board.intake_hash(self._r(rid))}")
            self.assertEqual(board.approval(self.root, self._r(rid)), "approved")
        time.sleep(0.01)

    R7 = ("R7", "Acima de dez", ["test_above"], 20, "MEDIR")
    R8 = ("R8", "Abaixo de dez", ["test_below"], 10, "MEDIR")
    WEAK = "    def test_above(self):\n        self.assertTrue(True)\n"

    def test_only_the_check_changed_shows_the_short_box_and_not_the_form(self):
        self._tests(ABOVE, BELOW)
        self._approved(self.R7)
        self._tests(self.WEAK, BELOW)
        form = board.intake(self.root, "R7")
        self.assertEqual(form.splitlines()[0], "TESTES ALTERADOS · 1 requisito")
        self.assertIn(" R7 Acima de dez\n   test: test_calc.T.test_above\n"
                      "   - self.assertTrue(keep(20))\n   + self.assertTrue(True)\n", form)
        self.assertNotIn("CASOS", form)
        self.assertNotIn("COMO FUNCIONA", form)
        self.assertLessEqual(max(len(line) for line in form.splitlines()), board.NARROW)

    def test_every_requirement_with_a_changed_check_is_in_the_same_box(self):
        self._tests(ABOVE, BELOW)
        self._approved(self.R7, self.R8)
        self._tests(self.WEAK, BELOW.replace("keep(10)", "keep(9)"))
        box = board.check_box(self.root)
        self.assertEqual(box.count("TESTES ALTERADOS"), 1)
        self.assertIn("TESTES ALTERADOS · 2 requisitos", box)
        self.assertIn(" R7 Acima de dez\n   test: test_calc.T.test_above\n   - self.assertTrue(keep(20))", box)
        self.assertIn(" R8 Abaixo de dez\n   test: test_calc.T.test_below\n"
                      "   - self.assertFalse(keep(10))\n   + self.assertFalse(keep(9))", box)
        self.assertEqual(box.count("CERTO?"), 1)

    def test_one_yes_to_the_box_approves_every_requirement_in_it(self):
        self._tests(ABOVE, BELOW)
        self._approved(self.R7, self.R8)
        self._tests(self.WEAK, BELOW.replace("keep(10)", "keep(9)"))
        self.assertEqual([board.approval(self.root, self._r(rid)) for rid in ("R7", "R8")], ["tampered"] * 2)
        line = board.check_box(self.root).splitlines()[-2]
        self.assertTrue(line.startswith("CERTO?   aprovo testes "))
        self._say(line.replace("CERTO?", "").strip())
        self.assertEqual([board.approval(self.root, self._r(rid)) for rid in ("R7", "R8")], ["approved"] * 2)
        self.assertEqual(board.check_box(self.root), "")

    def test_a_yes_to_another_box_or_with_errado_approves_nothing(self):
        self._tests(ABOVE, BELOW)
        self._approved(self.R7)
        self._tests(self.WEAK, BELOW)
        line = board.check_box(self.root).splitlines()[-2].replace("CERTO?", "").strip()
        self._say(line + " errado")
        self.assertEqual(board.approval(self.root, self._r("R7")), "tampered")
        self._tests(self.WEAK.replace("True)", "1)"), BELOW)            # changed again after the box was shown
        self._say(line)
        self.assertEqual(board.approval(self.root, self._r("R7")), "tampered")
        self.assertNotIn(line, board.check_box(self.root))

    def test_changed_cases_ask_for_the_whole_form(self):
        self._tests(ABOVE, BELOW)
        self._approved(self.R7)
        self._tests(self.WEAK, BELOW)
        self._reqs(("R7", "Acima de dez", ["test_above"], 21, "MEDIR"))
        form = board.intake(self.root, "R7")
        self.assertIn("CASOS\n 1 21", form)
        self.assertIn(f"CERTO?   aprovo R7 {board.intake_hash(self._r('R7'))}", form)
        self.assertNotIn("TESTES ALTERADOS", form)
        self.assertEqual(board.check_box(self.root), "")               # out of the short box

    def test_a_changed_flow_asks_for_the_whole_form(self):
        self._tests(ABOVE, BELOW)
        self._approved(self.R7)
        self._reqs(("R7", "Acima de dez", ["test_above"], 20, "PESAR"))
        form = board.intake(self.root, "R7")
        self.assertIn("COMO FUNCIONA", form)
        self.assertIn("PESAR", form)
        self.assertIn("CERTO?   aprovo R7 ", form)
        self.assertNotIn("TESTES ALTERADOS", form)

    def test_of_two_checks_only_the_one_that_changed_is_shown(self):
        self._tests(ABOVE, BELOW)
        self._approved(("R7", "Acima de dez", ["test_above", "test_below"], 20, "MEDIR"))
        self._tests(self.WEAK, BELOW)
        box = board.check_box(self.root)
        self.assertIn("test: test_calc.T.test_above", box)
        self.assertNotIn("test_below", box)
        self.assertNotIn("keep(10)", box)

    def test_a_check_removed_or_added_is_a_line_with_minus_or_plus(self):
        self._tests(ABOVE, BELOW)
        self._approved(self.R7)
        self._reqs(("R7", "Acima de dez", ["test_below"], 20, "MEDIR"))
        box = board.check_box(self.root)
        self.assertIn(" R7 Acima de dez\n   - test: test_calc.T.test_above\n   + test: test_calc.T.test_below\n", box)

    def test_swapped_gives_only_the_lines_that_changed_old_then_new(self):
        self.assertEqual(recheck.swapped("a\n  b\nc\n", "a\n  x\nc\n"), ["- b", "+ x"])
        self.assertEqual(recheck.swapped("a\nb\n", "a\nb\n"), [])
        self.assertEqual(recheck.swapped("a\n", "a\nb\n"), ["+ b"])
        self.assertEqual(recheck.swapped("a\n\nb\n", "a\n"), ["- b"])
        self.assertEqual(recheck.swapped("a\nb\nc\nd\n", "a\nx\nc\ny\n"), ["- b", "+ x", "- d", "+ y"])

    def test_changes_leaves_out_what_is_the_same_and_says_when_the_old_text_is_unknown(self):
        locked, now = {"k": "1", "same": "2", "gone": "3"}, {"k": "9", "same": "2", "came": "4"}
        found = recheck.changes(locked, now, lambda c: None, lambda c: "new")
        self.assertEqual(found, [("", ["- gone", "+ came"]), ("k", [recheck.UNKNOWN])])
        self.assertEqual(recheck.changes(locked, now, lambda c: "old", lambda c: "new")[1], ("k", ["- old", "+ new"]))
        self.assertEqual(recheck.changes({"a": "1"}, {"a": "1"}, lambda c: None, lambda c: ""), [])
        self.assertEqual(recheck.changes({"a": "1"}, {"a": "1", "b": "2"}, lambda c: None, lambda c: ""),
                         [("", ["+ b"])])
        self.assertEqual(recheck.changes({"a": "1", "b": "2"}, {"a": "1"}, lambda c: None, lambda c: ""),
                         [("", ["- b"])])

    def test_the_hash_of_the_box_follows_what_it_shows(self):
        one = [("R7", "Nome", [("k", ["- a", "+ b"])])]
        self.assertEqual(recheck.digest(one), recheck.digest([("R7", "Outro nome", [("k", ["- a", "+ b"])])]))
        self.assertNotEqual(recheck.digest(one), recheck.digest([("R7", "Nome", [("k", ["- a", "+ c"])])]))
        self.assertNotEqual(recheck.digest(one), recheck.digest([("R8", "Nome", [("k", ["- a", "+ b"])])]))
        self.assertNotEqual(recheck.digest(one), recheck.digest([("R7", "Nome", [("j", ["- a", "+ b"])])]))
        self.assertNotEqual(recheck.digest(one), recheck.digest(one + [("R8", "Nome", [("k", [])])]))
        self.assertEqual(len(recheck.digest(one)), 6)
        self.assertEqual(recheck.box([], board._wrap, board.RULE), "")
        box = recheck.box(one, board._wrap, board.RULE).splitlines()
        self.assertEqual(box[0], "TESTES ALTERADOS · 1 requisito")
        self.assertEqual(box[-2:], [f"CERTO?   aprovo testes {recheck.digest(one)}", " um único sim aprova todos"])

    def test_the_approved_text_comes_from_the_lock_or_from_the_history_of_the_test_file(self):
        self._tests(ABOVE, BELOW)
        check, old = "test: test_calc.T.test_above", ABOVE.strip()
        self.assertEqual(recheck.segment(TESTS + ABOVE + "\n" + BELOW, ["T", "test_above"]), old)
        self.assertEqual(recheck.segment("x = 1\n", []), "x = 1\n")
        self.assertEqual(recheck.segment("x = 1\n", ["T"]), "")
        self.assertEqual(recheck.segment("def (:\n", ["T"]), "def (:\n")
        locked = recheck.mark(old)
        self.assertEqual(recheck.approved_source(self.root, check, locked, {check: old}), old)
        self.assertIsNone(recheck.approved_source(self.root, check, locked, {check: "other"}))   # not in history
        self.assertIsNone(recheck.approved_source(self.root, "cmd: true", locked, {}))
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
        subprocess.run(git + ["add", "tests"], cwd=self.root, check=True)
        subprocess.run(git + ["commit", "-qm", "one"], cwd=self.root, check=True)
        self._tests(self.WEAK, BELOW)
        subprocess.run(git + ["commit", "-qam", "two"], cwd=self.root, check=True)
        self.assertEqual(recheck.approved_source(self.root, check, locked, {}), old)
        self.assertIsNone(recheck.approved_source(self.root, check, recheck.mark("never"), {}))


if __name__ == "__main__":
    unittest.main()
