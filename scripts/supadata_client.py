"""Minimal Supadata API client (stdlib only, plus optional `keyring`).

Not run directly: imported by fetch_transcript.py and setup_key.py, whose inline
`# /// script` headers make `uv run` provide `keyring`.

Key lookup order:
  1. Windows Credential Manager via `keyring` (service "supadata", user "api_key")
  2. Environment variable SUPADATA_API_KEY

The key is never printed, logged, or written to disk by this module.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://api.supadata.ai/v1"
KEYRING_SERVICE = "supadata"
KEYRING_USER = "api_key"
ENV_VAR = "SUPADATA_API_KEY"
USER_AGENT = "video-digest-skill/1.0"


class KeyMissingError(Exception):
    pass


class SupadataError(Exception):
    """Non-success response from Supadata. `code` is Supadata's error enum when available."""

    def __init__(self, status: int, code: str, message: str, details: str = ""):
        super().__init__(f"HTTP {status} {code}: {message}")
        self.status = status
        self.code = code
        self.message = message
        self.details = details


def get_api_key() -> str:
    try:
        import keyring  # type: ignore

        key = keyring.get_password(KEYRING_SERVICE, KEYRING_USER)
        if key:
            return key.strip()
    except Exception:
        # keyring not installed or no usable backend: fall through to env var
        pass
    key = os.environ.get(ENV_VAR, "").strip()
    if key:
        return key
    raise KeyMissingError(
        "No Supadata API key found in Windows Credential Manager or SUPADATA_API_KEY."
    )


def _log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


class SupadataClient:
    def __init__(self, api_key: str, timeout: int = 180):
        self._key = api_key
        self.timeout = timeout
        self.credits_used = 0  # sum of x-billable-requests headers seen this session

    def _request(self, path: str, params: dict | None = None) -> tuple[int, dict]:
        url = f"{BASE_URL}{path}"
        if params:
            url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        req = urllib.request.Request(
            url,
            headers={"x-api-key": self._key, "User-Agent": USER_AGENT, "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                status = resp.status
                billed = resp.headers.get("x-billable-requests")
                body = resp.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            status = e.code
            billed = e.headers.get("x-billable-requests") if e.headers else None
            body = e.read().decode("utf-8", errors="replace")
        except urllib.error.URLError as e:
            raise SupadataError(0, "network-error", str(e.reason)) from None

        try:
            if billed:
                self.credits_used += int(float(billed))
        except ValueError:
            pass

        try:
            data = json.loads(body) if body else {}
        except json.JSONDecodeError:
            data = {"error": "invalid-json", "message": body[:300]}

        # 206 (transcript-unavailable) carries an error body; treat it as an error too.
        if status >= 400 or status == 206:
            raise SupadataError(
                status,
                str(data.get("error", "unknown")),
                str(data.get("message", "")),
                str(data.get("details", "")),
            )
        return status, data

    def transcript(self, url: str, mode: str, lang: str | None = None) -> dict:
        """Return a transcript dict with `content` as a list of segments.

        Handles the async 202 -> jobId flow transparently.
        """
        status, data = self._request(
            "/transcript", {"url": url, "mode": mode, "lang": lang, "text": "false"}
        )
        if status == 202 or ("jobId" in data and "content" not in data):
            return self.wait_for_job(data["jobId"])
        return data

    def wait_for_job(self, job_id: str, max_wait_s: int = 3600) -> dict:
        # Free plan allows 1 request/second; poll a bit slower than that.
        start = time.time()
        delay = 1.5
        last_status = None
        while time.time() - start < max_wait_s:
            time.sleep(delay)
            _, data = self._request(f"/transcript/{urllib.parse.quote(job_id)}")
            status = data.get("status")
            if status != last_status:
                _log(f"[supadata] job {job_id[:8]}... status: {status}")
                last_status = status
            if status == "completed":
                return data
            if status == "failed":
                err = data.get("error") or {}
                raise SupadataError(
                    500,
                    str(err.get("error", "job-failed")),
                    str(err.get("message", "Transcript job failed")),
                    str(err.get("details", "")),
                )
            delay = min(delay * 1.3, 5.0)
        raise SupadataError(0, "timeout", f"Job {job_id} did not finish within {max_wait_s}s")

    def metadata(self, url: str) -> dict:
        _, data = self._request("/metadata", {"url": url})
        return data

    def me(self) -> dict:
        _, data = self._request("/me")
        return data
