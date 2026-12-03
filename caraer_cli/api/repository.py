"""GitHub App device authorization and the optional Caraer repository contract."""
from __future__ import annotations

import os
import sys
import time
from urllib.parse import urlparse

import httpx
import keyring

from caraer_cli.api.client import CaraerApiClient

_SERVICE = "caraer-cli-github-app"
_tokens: dict[str, tuple[str, float]] = {}


def user_token(client: CaraerApiClient, app_uuid: str) -> str:
    location = urlparse(client.context.base_url)
    if (location.scheme != "https" or not client.context.verify_ssl) and location.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("A verified HTTPS Caraer endpoint is required for GitHub authorization.")
    supplied = os.environ.get("CARAER_GITHUB_USER_TOKEN")
    if supplied:
        return supplied
    auth = client.request("GET", f"/api/v2/apps/{app_uuid}/repository/auth")["data"]
    client_id = auth["clientId"]
    account = f"{client.context.base_url}:{client.context.profile_name}:{client_id}"
    cached = _tokens.get(account)
    if cached and cached[1] > time.time() + 30:
        return cached[0]
    try:
        stored = keyring.get_password(_SERVICE, account)
        if stored:
            expires, token = stored.split(" ", 1)
            if float(expires) > time.time() + 30:
                return token
    except (keyring.errors.KeyringError, ValueError):
        pass
    if not sys.stdin.isatty():
        raise ValueError("Authorize GitHub interactively first, or set CARAER_GITHUB_USER_TOKEN to a GitHub App user token.")
    with httpx.Client(base_url="https://github.com", headers={"Accept": "application/json"}, timeout=20) as github:
        response = github.post("/login/device/code", data={"client_id": client_id})
        response.raise_for_status()
        flow = response.json()
        print(f"Open https://github.com/login/device and enter {flow['user_code']}", file=sys.stderr)
        interval = int(flow.get("interval", 5))
        deadline = time.monotonic() + int(flow["expires_in"])
        while time.monotonic() < deadline:
            time.sleep(interval)
            response = github.post("/login/oauth/access_token", data={
                "client_id": client_id, "device_code": flow["device_code"],
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            })
            response.raise_for_status()
            grant = response.json()
            if token := grant.get("access_token"):
                expires = time.time() + int(grant.get("expires_in", 3600))
                _tokens[account] = (token, expires)
                try:
                    keyring.set_password(_SERVICE, account, f"{expires} {token}")
                except keyring.errors.KeyringError:
                    pass
                return token
            if grant.get("error") == "slow_down":
                interval += 5
            elif grant.get("error") != "authorization_pending":
                raise ValueError("GitHub device authorization was declined or expired.")
    raise ValueError("GitHub device authorization expired.")


def request(client, app_uuid, method="GET", action="", payload=None):
    path = f"/api/v2/apps/{app_uuid}/repository{action}"
    return client.request(method, path, json_body=payload, github_user_token=user_token(client, app_uuid),
                          timeout_seconds=600)["data"]
