"""Serve the workshop API in local and authenticated hosted environments."""

from contextlib import asynccontextmanager, contextmanager
from subprocess import TimeoutExpired

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, Response
from starlette.middleware.trustedhost import TrustedHostMiddleware

import pizza_workshop as lab
from pizza_workshop.cluster import cluster_access

from .oauth import PREFIX, SESSION_COOKIE, STATE_COOKIE, OAuthConfig, OAuthSessions
from .runner import RunConflict, WorkshopRunner
from .schemas import ActionRequest, OpenShiftIdentity, RunView


@asynccontextmanager
async def lifespan(app: FastAPI):
    load_dotenv(lab.ROOT / ".env", interpolate=False)
    config = OAuthConfig.from_environment()
    app.state.oauth = OAuthSessions(config) if config else None
    app.state.runner = None if config else WorkshopRunner()
    try:
        yield
    finally:
        if app.state.oauth:
            app.state.oauth.close()
        else:
            app.state.runner.close()


app = FastAPI(title="Pizza Workshop", lifespan=lifespan)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "backend"]
)


def _oauth(request: Request) -> OAuthSessions:
    sessions = request.app.state.oauth
    if sessions is None:
        raise HTTPException(404)
    return sessions


@contextmanager
def _runner(request: Request, *, mutation=False):
    if request.app.state.oauth is None:
        yield request.app.state.runner
        return
    sessions = _oauth(request)
    if mutation and request.headers.get("origin") != sessions.config.origin:
        raise HTTPException(403, "Use the workshop's public URL.")
    participant = sessions.authenticate(request.cookies.get(SESSION_COOKIE, ""))
    with cluster_access(participant.access):
        yield participant.runner


@app.get("/healthz", include_in_schema=False)
def health():
    return {"status": "ready"}


@app.get(f"{PREFIX}/auth/login", include_in_schema=False)
def login(request: Request):
    return _oauth(request).begin()


@app.get(f"{PREFIX}/auth/callback", include_in_schema=False)
def callback(request: Request, code: str = "", state: str = ""):
    return _oauth(request).complete(state, request.cookies.get(STATE_COOKIE, ""), code)


@app.get(f"{PREFIX}/identity", response_model=OpenShiftIdentity)
def get_identity(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    if request.app.state.oauth:
        participant = _oauth(request).authenticate(request.cookies.get(SESSION_COOKIE, ""))
        return OpenShiftIdentity(username=participant.username)
    try:
        username = lab.run("oc", "whoami", "--request-timeout=5s", timeout=7).strip()
    except (OSError, RuntimeError, TimeoutExpired):
        username = ""
    return OpenShiftIdentity(username=username or None)


@app.get(f"{PREFIX}/run", response_model=RunView)
def get_run(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    with _runner(request) as runner:
        return runner.view()


@app.post(f"{PREFIX}/actions", response_model=RunView, status_code=202)
def run_action(action: ActionRequest, request: Request):
    try:
        with _runner(request, mutation=True) as runner:
            return runner.submit(action)
    except RunConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@app.delete(f"{PREFIX}/run", response_model=RunView, status_code=202)
def reset_run(request: Request):
    try:
        with _runner(request, mutation=True) as runner:
            return runner.reset()
    except RunConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
