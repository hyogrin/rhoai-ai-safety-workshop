"""Serve the workshop runner over a small, local REST API."""

from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, Response
from starlette.middleware.trustedhost import TrustedHostMiddleware

import pizza_workshop as lab

from .runner import RunConflict, WorkshopRunner
from .schemas import ActionRequest, RunView

PREFIX = "/api/v1/workshop"


@asynccontextmanager
async def lifespan(app: FastAPI):
    load_dotenv(lab.ROOT / ".env", interpolate=False)
    app.state.runner = WorkshopRunner()
    try:
        yield
    finally:
        app.state.runner.close()


app = FastAPI(title="Pizza Workshop", lifespan=lifespan)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "backend"]
)


@app.get(f"{PREFIX}/run", response_model=RunView)
def get_run(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return request.app.state.runner.view()


@app.post(f"{PREFIX}/actions", response_model=RunView, status_code=202)
def run_action(action: ActionRequest, request: Request):
    try:
        return request.app.state.runner.submit(action)
    except RunConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@app.delete(f"{PREFIX}/run", response_model=RunView, status_code=202)
def reset_run(request: Request):
    try:
        return request.app.state.runner.reset()
    except RunConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
