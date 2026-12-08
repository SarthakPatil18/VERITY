"""TestClient must use httpx2. The application client stays on httpx."""

from __future__ import annotations

import subprocess
import sys


def test_testclient_imports_httpx2_without_the_httpx_deprecation() -> None:
    script = """
import warnings
with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    import httpx
    from fastapi.testclient import TestClient
    import starlette.testclient as starlette_testclient
messages = [str(item.message) for item in caught]
assert not any("install `httpx2`" in message for message in messages), messages
assert httpx.__name__ == "httpx"
assert "httpx2" not in (httpx.__file__ or "")
assert starlette_testclient.httpx.__name__ == "httpx2"
assert TestClient.__module__ == "starlette.testclient"
"""
    completed = subprocess.run(
        [sys.executable, "-c", script],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
