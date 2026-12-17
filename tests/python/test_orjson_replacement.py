from __future__ import annotations

from importlib.metadata import PackageNotFoundError, distribution

import meteorjson
import orjson
import pytest


def test_import_orjson_resolves_to_the_patched_fork() -> None:
    """orjson 3.13.0 has unpatched memory-safety bugs (#1004), so it must not come back through a dependency."""

    assert orjson is meteorjson
    with pytest.raises(PackageNotFoundError):
        distribution("orjson")
