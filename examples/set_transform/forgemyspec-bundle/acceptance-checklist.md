# Acceptance Checklist

## Scope
- [ ] Objective implemented exactly: Provide a Python function transform(a, b, c, path) that (1) makes the union of the sets a and b, (2) joins the union with the third parameter c by intersection into a third set, (3) selects into a fourth set only the values greater than 10, and (4) writes the fourth set to a txt file.
- [ ] No unrequested features were introduced
- [ ] All assumptions are explicit and justified

## Success Criteria
- [ ] With a = {1, 5, 12} and b = {5, 20, 30}, the union is {1, 5, 12, 20, 30}.
- [ ] With that union and c = {5, 12, 20, 99}, the third set is {5, 12, 20}.
- [ ] The values 1 and 30, present in the union and absent from c, are absent from the third set.
- [ ] The value 99, present only in c, is absent from the third set.
- [ ] The third set {5, 12, 20} gives the fourth set {12, 20}.
- [ ] A third set containing 10 and 11 gives the fourth set {11}.
- [ ] The fourth set {12, 20} gives a txt file whose content is exactly "12\n20\n".
- [ ] When the third set has zero values above 10, the txt file exists and has zero bytes.

## Required Evidence
- [ ] Output of python3 -m unittest tests/test_set_transform.py showing 9 tests passed, four for the flow steps and five for the approved examples.
- [ ] Content of the txt file produced by transform({1, 5, 12}, {5, 20, 30}, {5, 12, 20, 99}, path), showing the lines 12 and 20.
- [ ] Board R16 intake showing the status "approved by you" for the flow and the examples (hash 4f375a).

## Decision Rules Compliance
- [ ] If the approved flow or an approved example and the code disagree, the approved text wins; fix the code.
- [ ] If a step of the user's prompt is absent from the flow, stop and show the flow to the user before changing code.
- [ ] If the inputs hold non-integer values, stop and ask the user how to compare them with 10.
