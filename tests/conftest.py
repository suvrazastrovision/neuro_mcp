import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402


@pytest.fixture(autouse=True)
def _no_cache_fast_retries(monkeypatch, request):
    """Unit tests: no disk cache, instant retries. Live tests keep real settings."""
    if request.node.get_closest_marker("live"):
        return
    monkeypatch.setattr(config, "CACHE_ENABLED", False)
    monkeypatch.setattr(config, "HTTP_BACKOFF_SECONDS", 0.0)
