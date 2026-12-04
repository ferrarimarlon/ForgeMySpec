"""R16: intersection of two sets, values greater than 10, written to a txt file.

The behaviour is the six examples the user approved on the board (forgemyspec-board.yaml, R16)."""

from pathlib import Path
from typing import Iterable, Set, Tuple, Union

THRESHOLD = 10


def transform(a: Iterable[int], b: Iterable[int], path: Union[str, Path]) -> Tuple[Set[int], Set[int]]:
    """Returns (third, fourth): third holds the values present in both sets, fourth the ones above 10.

    The fourth set is written to `path`, one value per line, in ascending order; the file is created empty when
    nothing is above 10."""
    third = set(a) & set(b)
    fourth = {value for value in third if value > THRESHOLD}
    Path(path).write_text("".join(f"{value}\n" for value in sorted(fourth)), encoding="utf-8")
    return third, fourth
