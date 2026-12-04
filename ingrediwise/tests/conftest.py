import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))       # repo root, so `import ingrediwise` works
os.environ["IW_DATA_DIR"] = tempfile.mkdtemp(prefix="iw-test-")     # never touch the real cache/profiles

import pytest  # noqa: E402

from ingrediwise import config  # noqa: E402


@pytest.fixture
def trusted(monkeypatch):
    """Let unverified KB entries drive rules (the dev switch), for tests of rule behaviour."""
    monkeypatch.setattr(config, "TRUST_UNVERIFIED", True)
