import os
import socket
import subprocess
import sys
import time
from pathlib import Path
import httpx
from fastapi.testclient import TestClient
from backend.main import app


def test_desktop_api_requires_runtime_token(monkeypatch):
    monkeypatch.setenv('VAIKUNTH_RUNTIME_MODE', 'desktop')
    monkeypatch.setenv('VAIKUNTH_RUNTIME_TOKEN', 'a-test-only-runtime-secret')
    monkeypatch.setenv('VAIKUNTH_ALLOWED_ORIGIN', 'http://tauri.localhost')
    with TestClient(app) as client:
        assert client.get('/api/health').status_code == 403
        assert client.get('/api/health', headers={'X-Vaikunth-Token': 'wrong'}).status_code == 403
        response = client.get('/api/desktop/ready', headers={
            'X-Vaikunth-Token': 'a-test-only-runtime-secret',
            'Origin': 'http://tauri.localhost',
        })
        assert response.status_code == 200 and response.json() == {'ready': True}
        assert response.headers['access-control-allow-origin'] == 'http://tauri.localhost'


def test_desktop_preflight_rejects_untrusted_origin(monkeypatch):
    monkeypatch.setenv('VAIKUNTH_RUNTIME_MODE', 'desktop')
    monkeypatch.setenv('VAIKUNTH_RUNTIME_TOKEN', 'a-test-only-runtime-secret')
    monkeypatch.setenv('VAIKUNTH_ALLOWED_ORIGIN', 'http://tauri.localhost')
    with TestClient(app) as client:
        response = client.options('/api/chat', headers={
            'Origin': 'https://untrusted.example',
            'Access-Control-Request-Method': 'POST',
            'Access-Control-Request-Headers': 'content-type,x-vaikunth-token',
        })
        assert response.status_code == 400
        assert 'access-control-allow-origin' not in response.headers


def test_desktop_backend_starts_and_shuts_down_cleanly(tmp_path):
    root = Path(__file__).resolve().parents[2]
    for cycle in range(5):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        token = f'lifecycle-test-token-{cycle}'
        data = tmp_path / str(cycle)
        env = os.environ.copy()
        env.update({
            'VAIKUNTH_RUNTIME_MODE': 'desktop',
            'VAIKUNTH_RUNTIME_TOKEN': token,
            'VAIKUNTH_ALLOWED_ORIGIN': 'http://tauri.localhost',
            'VAIKUNTH_SETUP_DIR': str(data / 'setup'),
            'VAIKUNTH_AI_DIR': str(data / 'ai'),
            'VAIKUNTH_VOICE_DIR': str(data / 'voice'),
            'VAIKUNTH_VISION_DIR': str(data / 'vision'),
        })
        log_path = tmp_path / f'desktop-runtime-{cycle}.log'
        log_file = log_path.open('w+b')
        process = subprocess.Popen([sys.executable, '-m', 'backend.desktop_runtime', '--port', str(port)], cwd=root, env=env, stdout=log_file, stderr=subprocess.STDOUT)
        base = f'http://127.0.0.1:{port}'
        try:
            deadline = time.monotonic() + 60
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    log_file.flush()
                    raise AssertionError(f'desktop backend exited during startup in cycle {cycle + 1}: {log_path.read_text(errors="replace")}')
                try:
                    response = httpx.get(base + '/api/desktop/ready', headers={'X-Vaikunth-Token': token, 'Origin': 'http://tauri.localhost'}, timeout=1, trust_env=False)
                    if response.status_code == 200:
                        break
                except httpx.HTTPError:
                    time.sleep(.1)
            else:
                log_file.flush()
                raise AssertionError(f'desktop backend did not become ready in cycle {cycle + 1}: {log_path.read_text(errors="replace")}')
            assert httpx.get(base + '/api/desktop/ready', timeout=2, trust_env=False).status_code == 403
            stopped = httpx.post(base + '/api/desktop/shutdown', headers={'X-Vaikunth-Token': token, 'Origin': 'http://tauri.localhost'}, timeout=2, trust_env=False)
            assert stopped.status_code == 200 and stopped.json()['stopping']
            assert process.wait(timeout=8) == 0
            with socket.socket() as check:
                check.bind(('127.0.0.1', port))
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)
            log_file.close()
