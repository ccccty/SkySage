"""本机 8700 爬虫服务管理测试：全部用替身，不真的拉起进程、不联网。"""
import subprocess

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend import crawler_service, intel_hub


class FakeProc:
    def __init__(self, pid=4242, returncode=None):
        self.pid = pid
        self.returncode = returncode

    def poll(self):
        return self.returncode


@pytest.fixture()
def sandbox(monkeypatch, tmp_path):
    """把日志/PID 落到临时目录，轮询间隔归零。"""
    runtime = tmp_path / 'runtime'
    runtime.mkdir()
    monkeypatch.setattr(crawler_service, 'RUNTIME', runtime)
    monkeypatch.setattr(crawler_service, 'OUT_LOG', runtime / 'crawler.out.log')
    monkeypatch.setattr(crawler_service, 'ERR_LOG', runtime / 'crawler.err.log')
    monkeypatch.setattr(crawler_service, 'PID_FILE', runtime / 'crawler.pid')
    monkeypatch.setattr(crawler_service, 'POLL_INTERVAL', 0)
    monkeypatch.setattr(crawler_service, 'START_TIMEOUT', 3)
    monkeypatch.setattr(crawler_service, 'STOP_TIMEOUT', 1)
    monkeypatch.setattr(crawler_service, '_STATE', {**crawler_service._STATE, 'starting': False, 'error': ''})
    monkeypatch.setenv('TQ_INTEL_HUB', 'http://127.0.0.1:8700')
    return runtime


def test_status_reports_stopped_when_probe_fails(sandbox, monkeypatch):
    monkeypatch.setattr(crawler_service, 'probe', lambda timeout=crawler_service.PROBE_TIMEOUT: (False, 'connect refused'))
    body = crawler_service.status()
    assert body['reachable'] is False
    assert body['state'] == 'stopped'
    assert body['pid'] is None
    assert 'connect refused' in body['error']
    assert body['base'] == 'http://127.0.0.1:8700'


def test_start_returns_early_when_already_running(sandbox, monkeypatch):
    monkeypatch.setattr(crawler_service, 'probe', lambda timeout=crawler_service.PROBE_TIMEOUT: (True, ''))
    called = []
    monkeypatch.setattr(crawler_service.subprocess, 'Popen', lambda *a, **k: called.append(a) or FakeProc())
    body = crawler_service.start()
    assert body['started'] is True
    assert body['message'] == '爬虫服务已在运行'
    assert called == []


def test_start_without_usable_python_reports_hint(sandbox, monkeypatch):
    monkeypatch.setattr(crawler_service, 'probe', lambda timeout=crawler_service.PROBE_TIMEOUT: (False, 'refused'))
    monkeypatch.setattr(crawler_service, '_pick_python', lambda: None)
    body = crawler_service.start()
    assert body['started'] is False
    assert 'TQ_CRAWLER_PYTHON' in body['message']
    assert 'TQ_CRAWLER_PYTHON' in body['last_error']
    assert body['error'] == 'refused'  # error 只表示探测失败原因


def test_start_spawns_and_waits_until_probe_succeeds(sandbox, monkeypatch):
    states = [(False, 'refused'), (False, 'refused'), (True, '')]
    monkeypatch.setattr(crawler_service, 'probe', lambda timeout=crawler_service.PROBE_TIMEOUT: states.pop(0) if states else (True, ''))
    monkeypatch.setattr(crawler_service, '_pick_python', lambda: __import__('pathlib').Path('python.exe'))
    monkeypatch.setattr(crawler_service, '_ca_bundle', lambda python: None)
    spawned = {}

    def fake_popen(args, **kwargs):
        spawned['args'] = args
        spawned['kwargs'] = kwargs
        return FakeProc(pid=4321)

    monkeypatch.setattr(crawler_service.subprocess, 'Popen', fake_popen)
    body = crawler_service.start()
    assert body['started'] is True
    assert 'PID 4321' in body['message']
    assert spawned['args'][-4:] == ['serve', '--port', '8700'] or spawned['args'][-2:] == ['--port', '8700']
    assert spawned['kwargs']['cwd'].endswith('sourcing')
    assert (sandbox / 'crawler.pid').read_text(encoding='ascii') == '4321'


def test_start_reports_exit_code_and_log_tail(sandbox, monkeypatch):
    monkeypatch.setattr(crawler_service, 'probe', lambda timeout=crawler_service.PROBE_TIMEOUT: (False, 'refused'))
    monkeypatch.setattr(crawler_service, '_pick_python', lambda: __import__('pathlib').Path('python.exe'))
    monkeypatch.setattr(crawler_service, '_ca_bundle', lambda python: None)
    monkeypatch.setattr(crawler_service.subprocess, 'Popen', lambda *a, **k: FakeProc(pid=7, returncode=3))
    (sandbox / 'crawler.err.log').write_text('Traceback: ModuleNotFoundError', encoding='utf-8')
    body = crawler_service.start()
    assert body['started'] is False
    assert 'code 3' in body['message']
    assert 'ModuleNotFoundError' in body['message']


def test_start_passes_an_ascii_ca_bundle_to_the_child(sandbox, monkeypatch):
    from pathlib import Path

    monkeypatch.setattr(crawler_service, 'probe', lambda timeout=crawler_service.PROBE_TIMEOUT: (False, 'refused'))
    monkeypatch.setattr(crawler_service, '_pick_python', lambda: Path('python.exe'))
    monkeypatch.setattr(crawler_service, '_ca_bundle', lambda python: Path(r'C:\Temp\tq-ca-bundle.pem'))
    captured = {}

    def fake_popen(args, **kwargs):
        captured.update(kwargs)
        return FakeProc(pid=11)

    monkeypatch.setattr(crawler_service.subprocess, 'Popen', fake_popen)
    crawler_service.start()
    assert captured['env']['CURL_CA_BUNDLE'].endswith('tq-ca-bundle.pem')
    assert captured['env']['SSL_CERT_FILE'].endswith('tq-ca-bundle.pem')


def test_ca_bundle_copies_certifi_into_an_ascii_directory(sandbox, monkeypatch, tmp_path):
    from pathlib import Path

    source = tmp_path / 'cacert.pem'
    source.write_text('x' * 12_000, encoding='utf-8')
    monkeypatch.setattr(crawler_service, '_ascii_dir', lambda: tmp_path)
    monkeypatch.setattr(crawler_service, '_certifi_candidates', lambda python: [source])
    target = crawler_service._ca_bundle(Path('python.exe'))
    assert target == tmp_path / 'tq-ca-bundle.pem'
    assert target.stat().st_size == 12_000


def test_ca_bundle_returns_none_without_a_usable_source(sandbox, monkeypatch, tmp_path):
    from pathlib import Path

    monkeypatch.setattr(crawler_service, '_ascii_dir', lambda: tmp_path)
    monkeypatch.setattr(crawler_service, '_certifi_candidates', lambda python: [tmp_path / 'missing.pem'])
    assert crawler_service._ca_bundle(Path('python.exe')) is None


def test_ascii_dir_skips_non_ascii_temp(monkeypatch, tmp_path):
    monkeypatch.setattr(crawler_service.tempfile, 'gettempdir', lambda: r'D:\work\中文目录')
    monkeypatch.setenv('PUBLIC', str(tmp_path))
    assert crawler_service._ascii_dir() == tmp_path


def test_stop_without_pid_is_a_noop(sandbox, monkeypatch):
    monkeypatch.setattr(crawler_service, 'probe', lambda timeout=crawler_service.PROBE_TIMEOUT: (False, 'refused'))
    body = crawler_service.stop()
    assert body['stopped'] is False
    assert '没有记录' in body['message']


def test_service_endpoints_are_wired(sandbox, monkeypatch):
    monkeypatch.setattr(intel_hub.crawler_service, 'status', lambda: {'reachable': False, 'state': 'stopped'})
    monkeypatch.setattr(intel_hub.crawler_service, 'start', lambda: {'started': True, 'message': 'ok'})
    monkeypatch.setattr(intel_hub.crawler_service, 'stop', lambda: {'stopped': True, 'message': 'ok'})
    app = FastAPI()
    app.include_router(intel_hub.router)
    client = TestClient(app)
    assert client.get('/api/v1/intel-hub/service').json()['state'] == 'stopped'
    assert client.post('/api/v1/intel-hub/service/start').json()['started'] is True
    assert client.post('/api/v1/intel-hub/service/stop').json()['stopped'] is True
