"""Authenticate the hosted workshop with an OpenShift OAuthClient."""

import base64
import hashlib
import json
import os
import re
import ssl
from dataclasses import dataclass, field
from secrets import compare_digest, token_urlsafe
from threading import Lock
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.parse import quote_plus, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

from fastapi import HTTPException
from fastapi.responses import RedirectResponse

from pizza_workshop.cluster import ClusterAccess, cluster_access

from .runner import WorkshopRunner

PREFIX = "/api/v1/workshop"
STATE_COOKIE = "__Host-workshop-oauth-state"
SESSION_COOKIE = "__Host-workshop-session"
STATE_LIFETIME = 600
NAMESPACE = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


def _https_origin(key: str) -> str:
    value = os.environ.get(key, "").rstrip("/")
    url = urlsplit(value)
    if (
        url.scheme != "https" or not url.hostname or url.username or url.password
        or url.path or url.query or url.fragment or any(char.isspace() for char in value)
    ):
        raise ValueError(f"{key} must be an HTTPS origin.")
    return value


@dataclass(frozen=True)
class OAuthConfig:
    origin: str
    issuer: str
    api: str
    client_id: str
    secret: str = field(repr=False)
    participants: dict[str, tuple[str, str]]
    ca_file: str | None = None

    @property
    def callback(self) -> str:
        return f"{self.origin}{PREFIX}/auth/callback"

    @classmethod
    def from_environment(cls):
        if "WORKSHOP_PUBLIC_ORIGIN" not in os.environ and not any(
            key.startswith("WORKSHOP_OAUTH_") for key in os.environ
        ):
            return None
        participants = json.loads(os.environ.get("WORKSHOP_OAUTH_PARTICIPANTS", "{}"))
        if not isinstance(participants, dict) or not participants:
            raise ValueError("WORKSHOP_OAUTH_PARTICIPANTS must map usernames to two namespaces.")
        owners = {}
        for username, pair in participants.items():
            if not username or not isinstance(pair, list) or len(pair) != 2:
                raise ValueError("Each participant must have a pizza and an OpenShell namespace.")
            for namespace in pair:
                if not isinstance(namespace, str) or not NAMESPACE.fullmatch(namespace):
                    raise ValueError("Participant namespaces must be valid DNS labels.")
                if owners.setdefault(namespace, username) != username:
                    raise ValueError("A participant namespace cannot be shared across users.")
        client_id = os.environ.get("WORKSHOP_OAUTH_CLIENT_ID", "")
        secret = os.environ.get("WORKSHOP_OAUTH_CLIENT_SECRET", "")
        if not client_id or not secret:
            raise ValueError("Configure the OAuth client ID and secret.")
        return cls(
            _https_origin("WORKSHOP_PUBLIC_ORIGIN"),
            _https_origin("WORKSHOP_OAUTH_ISSUER"),
            _https_origin("WORKSHOP_CLUSTER_API"),
            client_id, secret,
            {username: (pair[0], pair[1]) for username, pair in participants.items()},
            os.environ.get("WORKSHOP_OAUTH_CA_FILE") or None,
        )


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@dataclass
class Participant:
    username: str
    access: ClusterAccess
    session_id: str
    expiry: float
    runner: WorkshopRunner


class OAuthSessions:
    def __init__(self, config: OAuthConfig):
        self.config = config
        self._lock = Lock()
        context = ssl.create_default_context()
        if config.ca_file:
            context.load_verify_locations(cafile=config.ca_file)
        self._http = build_opener(NoRedirects(), HTTPSHandler(context=context))
        self._pending: dict[str, tuple[str, float]] = {}
        self._sessions: dict[str, Participant] = {}
        self._participants: dict[str, Participant] = {}

    def begin(self) -> RedirectResponse:
        state = token_urlsafe(32)
        verifier = token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        now = monotonic()
        with self._lock:
            self._pending = {key: data for key, data in self._pending.items() if data[1] > now}
            if len(self._pending) >= max(128, len(self.config.participants) * 4):
                raise HTTPException(503, "Too many pending sign-ins. Try again shortly.")
            self._pending[state] = (verifier, now + STATE_LIFETIME)
        query = urlencode({
            "client_id": self.config.client_id,
            "response_type": "code",
            "redirect_uri": self.config.callback,
            "scope": "user:full",
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        })
        response = self._redirect(f"{self.config.issuer}/oauth/authorize?{query}")
        response.set_cookie(STATE_COOKIE, state, max_age=STATE_LIFETIME, httponly=True, secure=True)
        return response

    @staticmethod
    def _redirect(location: str) -> RedirectResponse:
        return RedirectResponse(location, status_code=303, headers={
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
        })

    def _exchange(self, code: str, verifier: str) -> tuple[str, int]:
        form = urlencode({
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": self.config.callback,
            "code_verifier": verifier,
        }).encode()
        credentials = f"{quote_plus(self.config.client_id)}:{quote_plus(self.config.secret)}"
        authorization = base64.b64encode(credentials.encode()).decode()
        request = Request(f"{self.config.issuer}/oauth/token", data=form, headers={
            "Authorization": f"Basic {authorization}",
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
        })
        with self._http.open(request, timeout=10) as response:
            data = json.load(response)
        token = data["access_token"]
        if not isinstance(token, str) or not token or str(data.get("token_type")).casefold() != "bearer":
            raise ValueError("Invalid OpenShift token response.")
        return token, min(8 * 3600, int(data.get("expires_in", 8 * 3600)))

    def _username(self, token: str) -> str:
        request = Request(f"{self.config.api}/apis/user.openshift.io/v1/users/~", headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        })
        with self._http.open(request, timeout=10) as response:
            username = json.load(response)["metadata"]["name"]
        if not isinstance(username, str) or not username:
            raise ValueError("The OpenShift API did not return a username.")
        return username

    def complete(self, state: str, state_cookie: str, code: str) -> RedirectResponse:
        if not state or not state_cookie or not compare_digest(state.encode(), state_cookie.encode()):
            raise HTTPException(400, "Invalid sign-in state. Open the workshop to try again.")
        with self._lock:
            pending = self._pending.pop(state, None)
        if not code:
            raise HTTPException(400, "OpenShift sign-in did not return an authorization code. Open the workshop to try again.")
        if pending is None or pending[1] <= monotonic():
            # The workshop will reuse its current session or start a fresh sign-in.
            response = self._redirect("/")
            response.delete_cookie(STATE_COOKIE, httponly=True, secure=True)
            return response
        try:
            token, max_age = self._exchange(code, pending[0])
            username = self._username(token)
            if max_age <= 0:
                raise ValueError("The token has expired.")
        except (URLError, TimeoutError, ValueError, KeyError, TypeError) as error:
            raise HTTPException(502, "OpenShift sign-in could not be completed.") from error

        projects = self.config.participants.get(username)
        if projects is None:
            raise HTTPException(403, "This OpenShift account has no assigned workshop projects.")
        access = ClusterAccess(self.config.api, token, *projects, self.config.ca_file)
        session_id = token_urlsafe(32)
        with self._lock:
            previous = self._participants.get(username)
            if previous:
                self._sessions.pop(previous.session_id, None)
            participant = Participant(
                username, access, session_id, monotonic() + max_age,
                previous.runner if previous else WorkshopRunner(),
            )
            self._participants[username] = participant
            self._sessions[session_id] = participant
        response = self._redirect("/")
        response.set_cookie(SESSION_COOKIE, session_id, max_age=max_age, httponly=True, secure=True)
        response.delete_cookie(STATE_COOKIE, httponly=True, secure=True)
        return response

    def authenticate(self, session_id: str) -> Participant:
        with self._lock:
            participant = self._sessions.get(session_id)
        if participant is None or participant.expiry <= monotonic():
            raise HTTPException(401, "OpenShift sign-in required.")
        try:
            username = self._username(participant.access.token)
        except HTTPError as error:
            if error.code in (401, 403):
                raise HTTPException(401, "OpenShift sign-in required.") from error
            raise HTTPException(502, "OpenShift identity could not be verified.") from error
        except (URLError, TimeoutError, ValueError, KeyError, TypeError) as error:
            raise HTTPException(502, "OpenShift identity could not be verified.") from error
        if username != participant.username:
            raise HTTPException(401, "OpenShift sign-in required.")
        return participant

    def close(self):
        for participant in self._participants.values():
            with cluster_access(participant.access):
                participant.runner.close()
