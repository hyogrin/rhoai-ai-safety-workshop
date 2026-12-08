"""Sign in through a browser, then start and stop the workshop servers."""

import json
import os
import signal
import sys
import webbrowser
from contextlib import suppress
from pathlib import Path
from subprocess import Popen, TimeoutExpired, run
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from urllib.request import ProxyHandler, build_opener

SCRIPT = Path(__file__).resolve()
WORKSPACE = SCRIPT.parents[2]
WORKSHOP_URL = "http://127.0.0.1:7000"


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


def browser_login_command(kubeconfig: Path) -> list[str]:
    from dotenv import dotenv_values

    settings = dotenv_values(WORKSPACE / ".env", interpolate=False)
    api_url = os.getenv("WORKSHOP_CLUSTER_API") or settings.get("WORKSHOP_CLUSTER_API")
    current = run(
        ("oc", "config", "view", "--minify", "--flatten", "--raw",
         "-o", "jsonpath={.clusters[0].cluster}"),
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    cluster = json.loads(current.stdout) if current.returncode == 0 and current.stdout else {}
    if api_url and api_url != cluster.get("server"):
        cluster = {"server": api_url}
    if not cluster.get("server"):
        raise RuntimeError("Set WORKSHOP_CLUSTER_API to the workshop cluster API URL in .env.")

    # Keep the endpoint and its trust settings. Browser login supplies the user credentials.
    kubeconfig.touch(mode=0o600, exist_ok=False)
    kubeconfig.write_text(json.dumps({
        "apiVersion": "v1",
        "kind": "Config",
        "clusters": [{"name": "workshop", "cluster": cluster}],
        "contexts": [{"name": "workshop", "context": {"cluster": "workshop"}}],
        "current-context": "workshop",
    }), encoding="utf-8")

    command = ["oc", "login", "--web", "--request-timeout=10s", "--kubeconfig", str(kubeconfig)]
    if callback_port := os.getenv("WORKSHOP_WEB_LOGIN_PORT"):
        command.extend(("--callback-port", callback_port, "--auto-open-browser=false"))
    return command


def main(commands: tuple[list[str], list[str]]) -> int:
    stopping = False

    def request_shutdown(_signal, _frame):
        nonlocal stopping
        stopping = True

    for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(signum, request_shutdown)

    processes: list[Popen] = []

    def running() -> bool:
        return not stopping and all(process.poll() is None for process in processes)

    def wait_for_exit() -> int:
        while running():
            sleep(0.2)
        if stopping:
            return 0
        return next(
            process.returncode for process in processes if process.returncode is not None
        )

    with TemporaryDirectory(prefix="pizza-workshop-login-") as directory:
        kubeconfig = Path(directory) / "kubeconfig"
        try:
            login = browser_login_command(kubeconfig)
            if stopping:
                return 0
            print("Complete OpenShift sign-in in your browser to start the workshop.", flush=True)
            processes.append(Popen(login, start_new_session=True))
            status = wait_for_exit()
            if stopping or status:
                return status
            processes.clear()

            backend, frontend = commands
            print(f"Workshop API kubeconfig: {kubeconfig}", flush=True)
            backend_process = Popen(
                backend, start_new_session=True, env={**os.environ, "KUBECONFIG": str(kubeconfig)},
            )
            processes.append(backend_process)
            if not stopping:
                processes.append(Popen(frontend, start_new_session=True))

            opener = build_opener(ProxyHandler({}))
            deadline = monotonic() + 30
            while running() and monotonic() < deadline:
                try:
                    with opener.open(f"{WORKSHOP_URL}/api/v1/workshop/run", timeout=1) as response:
                        view = json.load(response)
                        ready = isinstance(view, dict) and view.get("host_pid") == backend_process.pid
                except (OSError, ValueError):
                    ready = False
                if ready:
                    print(f"Workshop ready at {WORKSHOP_URL}", flush=True)
                    if not os.getenv("WORKSHOP_WEB_LOGIN_PORT"):
                        with suppress(webbrowser.Error, OSError):
                            webbrowser.open(WORKSHOP_URL)
                    break
                sleep(0.2)
            return wait_for_exit()
        except (OSError, RuntimeError, TimeoutExpired) as error:
            print(f"Could not start the workshop: {error}", file=sys.stderr)
            return 1
        finally:
            for process in processes:
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                    os.killpg(process.pid, signal.SIGCONT)
                except ProcessLookupError:
                    pass
                except PermissionError:
                    process.terminate()
                    process.send_signal(signal.SIGCONT)
            for process in processes:
                process.wait()


if __name__ == "__main__":
    if sys.argv[1:] == ["--stop"]:
        sys.exit(stop())
    separator = sys.argv.index("--")
    sys.exit(
        main(
            ([sys.executable, "-m", *sys.argv[1:separator]], sys.argv[separator + 1 :])
        )
    )
