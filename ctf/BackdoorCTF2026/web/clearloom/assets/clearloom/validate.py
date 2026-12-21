"""Registry ingest helpers for the operator attestation-import feature.

The import feature mirrors the production clean-room pattern of ingesting attestation
batches from advertiser-owned registry buckets: the operator supplies a registry URL
and a reconcile payload, the service validates the registry is an approved host, then
fetches it server-side and relays the registry's response.
"""
from __future__ import annotations

from urllib.parse import urlparse

import requests

# Approved public attestation-registry hosts. Only these may be contacted.
REGISTRY_ALLOWLIST = frozenset({
    "registry.clearloom-attest.example",
    "attest-registry.clearloom.example",
    "registry.privacy-sandbox-attest.example",
})

FETCH_TIMEOUT = 8


def validate_registry_url(url: str) -> tuple[bool, str]:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return False, "unsupported_scheme"
    host = parsed.hostname
    if not host:
        return False, "no_host"
    if host not in REGISTRY_ALLOWLIST:
        return False, "target_not_allowed"
    return True, host


def fetch_registry(url: str, payload) -> dict:
    resp = requests.post(
        url,
        json=payload,
        timeout=FETCH_TIMEOUT,
        allow_redirects=False,
        headers={"Accept": "application/json"},
    )
    try:
        body = resp.json()
    except ValueError:
        body = {"raw": resp.text[:8192]}
    return {"status_code": resp.status_code, "registry_response": body}
