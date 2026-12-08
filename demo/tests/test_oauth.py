import base64
import hashlib
import json
from io import BytesIO
from threading import Event
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

import pizza_workshop as lab
from demo.backend.api import app
from demo.backend.oauth import PREFIX, SESSION_COOKIE, STATE_COOKIE, OAuthConfig
from demo.backend.schemas import ActionResult
from pizza_workshop.cluster import oc_command

ORIGIN = "https://pizza.example.invalid"
ISSUER = "https://oauth.example.invalid"
API = "https://api.example.invalid:6443"


@pytest.fixture
def hosted(monkeypatch, tmp_path):
    monkeypatch.setattr(lab, "ROOT", tmp_path)
    monkeypatch.setenv("WORKSHOP_PUBLIC_ORIGIN", ORIGIN)
    monkeypatch.setenv("WORKSHOP_OAUTH_ISSUER", ISSUER)
    monkeypatch.setenv("WORKSHOP_CLUSTER_API", API)
    monkeypatch.setenv("WORKSHOP_OAUTH_CLIENT_ID", "ai-safety")
    monkeypatch.setenv("WORKSHOP_OAUTH_CLIENT_SECRET", "demo-secret")
    monkeypatch.setenv("WORKSHOP_OAUTH_PARTICIPANTS", json.dumps({
        "user1": ["user1", "pizza-shell-user1"],
        "user2": ["user2", "pizza-shell-user2"],
    }))
    monkeypatch.setenv("PIZZA_MODEL_URL", "https://model.example.invalid/v1/chat/completions")
    monkeypatch.setenv("OPEN_SHELL_CLI", "/bin/sh")
    with TestClient(app, base_url=ORIGIN, headers={"Host": "backend"}) as browser:
        other = TestClient(app, base_url=ORIGIN, headers={"Host": "backend"})
        try:
            yield browser, other
        finally:
            other.close()


def _login(browser, code):
    start = browser.get(f"{PREFIX}/auth/login", follow_redirects=False)
    assert start.status_code == 303
    assert start.headers["location"].startswith(f"{ISSUER}/oauth/authorize?")
    assert "Secure" in start.headers["set-cookie"]
    assert "HttpOnly" in start.headers["set-cookie"]
    query = parse_qs(urlsplit(start.headers["location"]).query)
    assert query["response_type"] == ["code"]
    assert query["redirect_uri"] == [f"{ORIGIN}{PREFIX}/auth/callback"]
    assert query["code_challenge_method"] == ["S256"]
    assert query["state"] == [browser.cookies[STATE_COOKIE]]
    response = browser.get(
        f"{PREFIX}/auth/callback", params={"state": query["state"][0], "code": code},
        follow_redirects=False,
    )
    return response, query["code_challenge"][0]


def test_signed_in_users_get_separate_runners_and_cluster_credentials(hosted, monkeypatch):
    hosted, other = hosted
    sessions = app.state.oauth
    checked_verifiers = {}
    revoked = set()
    observed = {}
    done = Event()

    def oauth_http(request, timeout):
        assert timeout == 10
        if request.full_url == f"{ISSUER}/oauth/token":
            expected = b"ai-safety:demo-secret"
            assert request.headers["Authorization"] == f"Basic {base64.b64encode(expected).decode()}"
            fields = parse_qs(request.data.decode())
            assert fields["redirect_uri"] == [f"{ORIGIN}{PREFIX}/auth/callback"]
            username = fields["code"][0]
            checked_verifiers[username] = fields["code_verifier"][0]
            payload = {"access_token": f"token-{username}", "token_type": "Bearer", "expires_in": 3600}
        else:
            assert request.full_url == f"{API}/apis/user.openshift.io/v1/users/~"
            username = request.headers["Authorization"].removeprefix("Bearer token-")
            if username in revoked:
                raise HTTPError(request.full_url, 401, "Expired", {}, None)
            payload = {"metadata": {"name": username}}
        return BytesIO(json.dumps(payload).encode())

    def fake_action(run, request):
        access = lab.current_access()
        observed[request.prompt] = (access, oc_command("oc", "get", "pods"))
        if len(observed) == 2:
            done.set()
        return ActionResult(action=request.action, prompt=request.prompt)

    monkeypatch.setattr(sessions._http, "open", oauth_http)
    monkeypatch.setattr("demo.backend.runner._run_action", fake_action)

    assert hosted.get(f"{PREFIX}/run").status_code == 401
    assert hosted.get(f"{PREFIX}/identity").status_code == 401
    assert hosted.delete(f"{PREFIX}/run", headers={"Origin": ORIGIN}).status_code == 401
    assert hosted.post(
        f"{PREFIX}/actions", json={"action": "draft", "prompt": "cart"}, headers={"Origin": ORIGIN},
    ).status_code == 401
    assert hosted.get(f"{PREFIX}/auth/callback", params={"state": "unknown", "code": "user1"}).status_code == 400

    for username in ("user1", "user2"):
        browser = hosted if username == "user1" else other
        response, challenge = _login(browser, username)
        assert response.status_code == 303
        assert response.headers["location"] == "/"
        assert f"token-{username}" not in response.headers["set-cookie"]
        proof = hashlib.sha256(checked_verifiers[username].encode()).digest()
        assert base64.urlsafe_b64encode(proof).decode().rstrip("=") == challenge
        assert browser.get(f"{PREFIX}/identity").json() == {"username": username}
        assert SESSION_COOKIE in browser.cookies
        assert browser.delete(f"{PREFIX}/run").status_code == 403
        response = browser.post(
            f"{PREFIX}/actions", json={"action": "draft", "prompt": username}, headers={"Origin": ORIGIN},
        )
        assert response.status_code == 202

    assert done.wait(timeout=2)
    for username, (access, command) in observed.items():
        assert access.workshop_namespace == username
        assert access.openshell_namespace == f"pizza-shell-{username}"
        assert command == (
            "oc", "--kubeconfig", "/dev/null", "--server", API, "--token", f"token-{username}", "get", "pods",
        )
    assert hosted.get(f"{PREFIX}/run").json()["id"] != other.get(f"{PREFIX}/run").json()["id"]
    revoked.add("user1")
    assert hosted.get(f"{PREFIX}/run").status_code == 401
    assert other.get(f"{PREFIX}/run").status_code == 200


def test_rejects_shared_namespaces(monkeypatch):
    monkeypatch.setenv("WORKSHOP_OAUTH_PARTICIPANTS", json.dumps({
        "user1": ["user1", "shared-shell"],
        "user2": ["user2", "shared-shell"],
    }))
    with pytest.raises(ValueError, match="cannot be shared"):
        OAuthConfig.from_environment()


@pytest.mark.parametrize("expired", [False, True], ids=["backend-restarted", "state-expired"])
def test_stale_callback_returns_to_workshop_and_accepts_a_fresh_login(hosted, monkeypatch, expired):
    browser, _ = hosted
    sessions = app.state.oauth
    exchanged_codes = []

    def exchange(code, verifier):
        exchanged_codes.append(code)
        return "token-user2", 3600

    monkeypatch.setattr(sessions, "_exchange", exchange)
    monkeypatch.setattr(sessions, "_username", lambda token: "user2")

    browser.get(f"{PREFIX}/auth/login", follow_redirects=False)
    state = browser.cookies[STATE_COOKIE]
    if expired:
        verifier, _ = sessions._pending[state]
        sessions._pending[state] = verifier, 0
    else:
        sessions._pending.clear()

    response = browser.get(
        f"{PREFIX}/auth/callback", params={"state": state, "code": "stale"}, follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/"
    assert response.headers["cache-control"] == "no-store"
    assert STATE_COOKIE not in browser.cookies
    assert exchanged_codes == []
    assert browser.get(f"{PREFIX}/identity").status_code == 401

    response, _ = _login(browser, "fresh")
    assert response.status_code == 303
    assert exchanged_codes == ["fresh"]
    assert browser.get(f"{PREFIX}/identity").json() == {"username": "user2"}
