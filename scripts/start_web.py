"""Start and stop the workshop development servers."""

import os
import signal
import sys
from contextlib import suppress
from pathlib import Path
from subprocess import Popen, run
from time import monotonic, sleep

SCRIPT = Path(__file__).resolve()
WORKSPACE = SCRIPT.parent.parent


def process_start(pid: int) -> str | None:
    result = run(
        ("ps", "-p", str(pid), "-o", "uid=", "-o", "stat=", "-o", "lstart="),
        capture_output=True,
        text=True,
        check=False,
    )
    fields = result.stdout.split(maxsplit=2)
    if len(fields) != 3 or fields[0] != str(os.getuid()) or fields[1].startswith("Z"):
        return None
    return fields[2].strip()


def process_directory(pid: int) -> Path | None:
    if sys.platform.startswith("linux"):
        with suppress(OSError):
            return Path(f"/proc/{pid}/cwd").resolve(strict=True)
        return None
    result = run(
        ("lsof", "-a", "-p", str(pid), "-d", "cwd", "-Fn"),
        capture_output=True,
        text=True,
        check=False,
    )
    return next(
        (
            Path(line[1:]).resolve()
            for line in result.stdout.splitlines()
            if line.startswith("n")
        ),
        None,
    )


def workshop_launchers() -> dict[int, str]:
    result = run(
        ("ps", "-ww", "-ax", "-o", "pid=", "-o", "command="),
        capture_output=True,
        text=True,
        check=True,
    )
    launchers = {}
    script_paths = {SCRIPT, SCRIPT.relative_to(WORKSPACE)}
    for line in result.stdout.splitlines():
        parts = line.split()
        if len(parts) < 4:
            continue
        pid_text, executable, script, *args = parts
        if Path(script) not in script_paths or "--" not in args:
            continue
        if not Path(executable).name.lower().startswith("python"):
            continue
        pid = int(pid_text)
        started = process_start(pid)
        if started is not None and process_directory(pid) == WORKSPACE:
            launchers[pid] = started
    return launchers


def stop() -> int:
    launchers = workshop_launchers()
    if not launchers:
        print("No workshop servers started by make start are running.")
        return 0

    for pid, started in launchers.items():
        with suppress(ProcessLookupError):
            if process_start(pid) == started:
                os.kill(pid, signal.SIGTERM)
            if process_start(pid) == started:
                # A launcher suspended by job control still needs to handle SIGTERM.
                os.kill(pid, signal.SIGCONT)

    deadline = monotonic() + 30
    while any(process_start(pid) == started for pid, started in launchers.items()):
        if monotonic() >= deadline:
            print("Workshop shutdown is still in progress.", file=sys.stderr)
            return 1
        sleep(0.2)
    print("Workshop servers stopped.")
    return 0


def main(commands: tuple[list[str], list[str]]) -> int:
    stopping = False

    def request_shutdown(_signal, _frame):
        nonlocal stopping
        stopping = True

    for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(signum, request_shutdown)
    servers: list[Popen] = []
    try:
        for command in commands:
            if stopping:
                break
            servers.append(Popen(command, start_new_session=True))
        while not stopping and all(server.poll() is None for server in servers):
            sleep(0.2)
        if stopping:
            return 0
        return next(
            server.returncode for server in servers if server.returncode is not None
        )
    finally:
        for server in servers:
            with suppress(ProcessLookupError):
                os.killpg(server.pid, signal.SIGTERM)
                os.killpg(server.pid, signal.SIGCONT)
        for server in servers:
            server.wait()


if __name__ == "__main__":
    if sys.argv[1:] == ["--stop"]:
        sys.exit(stop())
    separator = sys.argv.index("--")
    sys.exit(
        main(
            ([sys.executable, "-m", *sys.argv[1:separator]], sys.argv[separator + 1 :])
        )
    )
