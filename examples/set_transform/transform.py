"""R16 "Sets para txt": union of two sets, intersection with a third, values greater than 10, written to a txt.

The behaviour is the flow and the examples the user approved on the board (forgemyspec-board.yaml, R16)."""

from pathlib import Path
from typing import Iterable, Set, Tuple, Union

THRESHOLD = 10


def transform(a: Iterable[int], b: Iterable[int], c: Iterable[int],
              path: Union[str, Path]) -> Tuple[Set[int], Set[int], Set[int]]:
    """Returns (union, third, fourth).

    1. union: every value of a and of b.
    2. third: the values of the union that are also in c (the join).
    3. fourth: the values of the third set greater than 10.
    4. the fourth set is written to `path`, one value per line, ascending; an empty file when it is empty."""
    union = set(a) | set(b)
    third = union & set(c)
    fourth = {value for value in third if value > THRESHOLD}
    Path(path).write_text("".join(f"{value}\n" for value in sorted(fourth)), encoding="utf-8")
    return union, third, fourth
