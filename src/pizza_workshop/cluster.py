"""Scope the workshop's OpenShift commands to the current account."""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field


@dataclass(frozen=True)
class ClusterAccess:
    api: str
    token: str = field(repr=False)
    workshop_namespace: str
    openshell_namespace: str
    certificate_authority: str | None = None


_current_access: ContextVar[ClusterAccess | None] = ContextVar("cluster_access", default=None)


@contextmanager
def cluster_access(access: ClusterAccess | None):
    previous = _current_access.set(access)
    try:
        yield
    finally:
        _current_access.reset(previous)


def oc_command(*command):
    access = _current_access.get()
    if access is None or command[0] != "oc":
        return command
    ca = ("--certificate-authority", access.certificate_authority) if access.certificate_authority else ()
    return ("oc", "--kubeconfig", "/dev/null", "--server", access.api, "--token", access.token, *ca, *command[1:])


def current_access():
    return _current_access.get()
