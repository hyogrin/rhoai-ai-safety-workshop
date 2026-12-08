import os
import sys
from io import BytesIO
from pathlib import Path
from stat import S_IMODE
from subprocess import PIPE, Popen
from time import monotonic, sleep
from types import SimpleNamespace

import pytest

from demo.scripts import start_web

START_WEB = Path(__file__).resolve().parents[1] / "scripts" / "start_web.py"


@pytest.mark.parametrize("login_status", [0, 1, None])
def test_workshop_starts_only_after_browser_login(tmp_path, login_status):
    original = tmp_path / "original-kubeconfig"
    original.write_text("existing user credentials", encoding="utf-8")

    oc = tmp_path / "oc"
    oc.write_text(
        f"#!{sys.executable}\n"
        """import json
import os
import sys
import time
from pathlib import Path

args = sys.argv[1:]
if args[:2] == ['config', 'view']:
    assert args[-1] == 'jsonpath={.clusters[0].cluster}'
    print(json.dumps({'server': 'https://workshop.example.invalid', 'certificate-authority-data': 'dGVzdA=='}))
    sys.exit(0)

assert args[0] == 'login' and '--web' in args
kubeconfig = Path(args[args.index('--kubeconfig') + 1])
assert str(kubeconfig) != os.environ['KUBECONFIG']
config = json.loads(kubeconfig.read_text())
assert 'users' not in config
assert config['clusters'][0]['cluster']['certificate-authority-data'] == 'dGVzdA=='
marker = Path('login-started.tmp')
marker.write_text(str(kubeconfig))
marker.rename('login-started')
while not Path('finish-login').exists():
    time.sleep(0.02)
if int(os.environ['LOGIN_STATUS']):
    sys.exit(1)
config['users'] = [{'name': 'browser-user', 'user': {'token': 'browser-token'}}]
kubeconfig.write_text(json.dumps(config))
""",
        encoding="utf-8",
    )
    oc.chmod(0o700)

    (tmp_path / "probe_server.py").write_text(
        """import json
import os
import sys
import time
from pathlib import Path

role = sys.argv[1]
if role == 'backend':
    config = json.loads(Path(os.environ['KUBECONFIG']).read_text())
    assert config['users'][0]['name'] == 'browser-user'
    Path('backend').touch()
    while not Path('frontend').exists():
        time.sleep(0.02)
else:
    while not Path('backend').exists():
        time.sleep(0.02)
    Path('frontend').touch()
""",
        encoding="utf-8",
    )
    environment = {
        **os.environ,
        "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
        "KUBECONFIG": str(original),
        "WORKSHOP_CLUSTER_API": "https://workshop.example.invalid",
        "LOGIN_STATUS": str(login_status),
    }
    with Popen(
        (sys.executable, str(START_WEB), "probe_server", "backend", "--",
         sys.executable, "-m", "probe_server", "frontend"),
        cwd=tmp_path,
        env=environment,
        stdout=PIPE,
        stderr=PIPE,
        text=True,
    ) as launcher:
        started = tmp_path / "login-started"
        deadline = monotonic() + 5
        try:
            while not started.exists() and launcher.poll() is None and monotonic() < deadline:
                sleep(0.02)
            assert started.exists()
            kubeconfig = Path(started.read_text())
            assert S_IMODE(kubeconfig.stat().st_mode) == 0o600
            assert not (tmp_path / "backend").exists()
            assert not (tmp_path / "frontend").exists()
            if login_status is None:
                launcher.terminate()
            else:
                (tmp_path / "finish-login").touch()
            stdout, stderr = launcher.communicate(timeout=5)
        finally:
            if launcher.poll() is None:
                launcher.terminate()
                launcher.communicate(timeout=5)

    assert launcher.returncode == (login_status or 0), (stdout, stderr)
    assert (tmp_path / "backend").exists() == (login_status == 0)
    assert (tmp_path / "frontend").exists() == (login_status == 0)
    assert original.read_text() == "existing user credentials"
    assert not kubeconfig.exists()


def test_opens_workshop_after_the_new_backend_is_ready(monkeypatch):
    login = SimpleNamespace(pid=100, returncode=0)
    backend = SimpleNamespace(pid=101, returncode=None)
    frontend = SimpleNamespace(pid=102, returncode=None)
    processes = {"oc": login, "backend": backend, "frontend": frontend}
    for process in processes.values():
        process.wait = process.poll = lambda process=process: process.returncode

    started = []
    opened = []
    responses = iter([b'{"host_pid": 99}', b'{"host_pid": 101}'])

    def launch(command, **options):
        started.append(command[0])
        return processes[command[0]]

    def probe(url, *, timeout):
        assert url == f"{start_web.WORKSHOP_URL}/api/v1/workshop/run"
        assert started == ["oc", "backend", "frontend"]
        assert not opened
        return BytesIO(next(responses))

    def open_browser(url):
        opened.append(url)
        frontend.returncode = 0

    monkeypatch.delenv("WORKSHOP_WEB_LOGIN_PORT", raising=False)
    monkeypatch.setattr(start_web, "browser_login_command", lambda _: ["oc"])
    monkeypatch.setattr(start_web, "Popen", launch)
    monkeypatch.setattr(start_web, "build_opener", lambda _: SimpleNamespace(open=probe))
    monkeypatch.setattr(start_web.webbrowser, "open", open_browser)
    monkeypatch.setattr(start_web.signal, "signal", lambda *_: None)
    monkeypatch.setattr(start_web.os, "killpg", lambda *_: None)
    monkeypatch.setattr(start_web, "sleep", lambda _: None)

    assert start_web.main((["backend"], ["frontend"])) == 0
    assert opened == [start_web.WORKSHOP_URL]
    assert next(responses, None) is None
