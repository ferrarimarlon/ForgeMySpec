# Acceptance Checklist

## Scope
- [ ] Objective implemented exactly: Provide a Python function transform(a, b, path) that puts the intersection of the sets a and b in a third set, selects into a fourth set only the values greater than 10, and writes the fourth set to a txt file.
- [ ] No unrequested features were introduced
- [ ] All assumptions are explicit and justified

## Success Criteria
- [ ] transform({1, 5, 12, 20}, {5, 12, 20, 30}, path) returns the third set {5, 12, 20}.
- [ ] The value 1, present only in a, and the value 30, present only in b, are absent from the third set.
- [ ] A third set {5, 12, 20} gives the fourth set {12, 20}.
- [ ] A third set containing 10 and 11 gives the fourth set {11}.
- [ ] When the third set has zero values above 10, the txt file exists and has zero bytes.
- [ ] A fourth set {12, 20} gives a txt file whose content is exactly "12\n20\n".

## Required Evidence
- [ ] Output of python3 -m unittest tests/test_set_transform.py showing 6 tests passed, one per approved example.
- [ ] Content of the txt file produced by transform({1, 5, 12, 20}, {5, 12, 20, 30}, path), showing the lines 12 and 20.
- [ ] Board R16 intake showing the status "approved by you" for the six examples (hash 18e096).

## Decision Rules Compliance
- [ ] If an approved example and the code disagree, the example wins; fix the code.
- [ ] If an example itself looks wrong, stop and ask the user to approve a corrected example before changing code.
- [ ] If the inputs hold non-integer values, stop and ask the user how to compare them with 10.
