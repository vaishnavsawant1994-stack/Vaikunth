"""Exercise durable local chat request recovery across an API process crash.

Run with the repository virtual environment:
    .venv\\Scripts\\python.exe scripts\\qa_chat_request_recovery.py

The script uses a temporary SQLite profile and a delayed loopback-only synthetic
Ollama endpoint. It never contacts a real model provider or writes to user data.
"""

from __future__ import annotations

import json
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx


ROOT = Path(__file__).resolve().parents[1]
MODEL = "vaikunth-recovery-qa:latest"
PROMPT = "Synthetic process-restart recovery prompt."
REPLY = "Synthetic delayed recovery reply."
DELAY_SECONDS = 1.5


def available_loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


class SyntheticOllamaHandler(BaseHTTPRequestHandler):
    def log_message(self, _format: str, *_args: object) -> None:
        return

    def _json(self, status: int, body: object) -> None:
        raw = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        if self.path != "/api/tags":
            self._json(404, {"error": "not found"})
            return
        self._json(200, {"models": [{"name": MODEL}]})

    def do_POST(self) -> None:
        if self.path != "/api/chat":
            self._json(404, {"error": "not found"})
            return
        self.rfile.read(int(self.headers.get("Content-Length", "0")))
        server = self.server
        with server.counter_lock:  # type: ignore[attr-defined]
            server.chat_calls += 1  # type: ignore[attr-defined]
        server.request_started.set()  # type: ignore[attr-defined]
        time.sleep(DELAY_SECONDS)
        try:
            self._json(200, {"message": {"content": REPLY}})
        except OSError:
            # The first attempt is intentionally severed by the process crash.
            pass


class SyntheticOllamaServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port: int) -> None:
        super().__init__(("127.0.0.1", port), SyntheticOllamaHandler)
        self.request_started = threading.Event()
        self.counter_lock = threading.Lock()
        self.chat_calls = 0


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def api_call(base_url: str, method: str, path: str, **kwargs: object) -> httpx.Response:
    with httpx.Client(timeout=15, trust_env=False) as client:
        return client.request(method, base_url + path, **kwargs)


def wait_for_api(process: subprocess.Popen[bytes], base_url: str, log_path: Path) -> None:
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"Isolated API exited unexpectedly; see {log_path}.")
        try:
            if api_call(base_url, "GET", "/api/health").status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.1)
    raise RuntimeError(f"Isolated API did not become ready; see {log_path}.")


def read_request(db_path: Path, request_id: str) -> tuple[str, str]:
    uri = db_path.resolve().as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True, timeout=3)
    try:
        row = connection.execute(
            "SELECT status, runtime_id FROM chat_inference_requests WHERE request_id=?",
            (request_id,),
        ).fetchone()
    finally:
        connection.close()
    if row is None:
        return "", ""
    return str(row[0]), str(row[1])


def main() -> None:
    local_root = ROOT / ".local"
    local_root.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="qa-chat-request-recovery-", dir=local_root) as temp:
        profile = Path(temp)
        data_dir = profile / "setup"
        data_dir.mkdir()
        model_server = SyntheticOllamaServer(available_loopback_port())
        threading.Thread(target=model_server.serve_forever, daemon=True).start()
        api_port = available_loopback_port()
        base_url = f"http://127.0.0.1:{api_port}"
        env = os.environ.copy()
        for credential_name in (
            "OPENAI_API_KEY",
            "OPENROUTER_API_KEY",
            "DEEPSEEK_API_KEY",
            "GROQ_API_KEY",
            "XAI_API_KEY",
            "ANTHROPIC_API_KEY",
            "GEMINI_API_KEY",
        ):
            env.pop(credential_name, None)
        env.update(
            {
                "VAIKUNTH_SETUP_DIR": str(data_dir),
                "VAIKUNTH_AI_DIR": str(profile / "ai"),
                "VAIKUNTH_VOICE_DIR": str(profile / "voice"),
                "VAIKUNTH_VISION_DIR": str(profile / "vision"),
                "VAIKUNTH_MODEL": MODEL,
                "VAIKUNTH_OLLAMA_URL": f"http://127.0.0.1:{model_server.server_port}",
                "VAIKUNTH_ALLOWED_ORIGIN": "http://127.0.0.1:5173",
            }
        )
        log_path = profile / "api.log"
        log_handle = log_path.open("ab", buffering=0)
        process: subprocess.Popen[bytes] | None = None

        def launch() -> subprocess.Popen[bytes]:
            return subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", str(api_port)],
                cwd=ROOT,
                env=env,
                stdout=log_handle,
                stderr=subprocess.STDOUT,
            )

        request_id = str(uuid.uuid4())
        try:
            process = launch()
            wait_for_api(process, base_url, log_path)
            created = api_call(
                base_url,
                "POST",
                "/api/chat-workspace/chats",
                json={
                    "title": "Synthetic request recovery acceptance",
                    "messages": [
                        {"role": "user", "content": "A synthetic restart drill is starting."},
                        {"role": "assistant", "content": "This QA conversation is disposable."},
                    ],
                    "meta": {"local_only": True, "auto_save": "always"},
                },
            )
            require(created.status_code == 201, f"Could not create the synthetic conversation: {created.text}")
            chat = created.json()
            user_message_id = str(uuid.uuid4())
            payload = {
                "workspace_chat_id": chat["id"],
                "request_id": request_id,
                "user_message_id": user_message_id,
                "local_only": True,
                "local_model": MODEL,
                "messages": [{"role": "user", "content": PROMPT}],
            }
            request_errors: list[str] = []

            def send_original_request() -> None:
                try:
                    api_call(base_url, "POST", "/api/chat", json=payload, timeout=20)
                except httpx.HTTPError as error:
                    # Expected: force-stopping Uvicorn closes the in-flight client socket.
                    request_errors.append(type(error).__name__)

            request_thread = threading.Thread(target=send_original_request, daemon=True)
            request_thread.start()
            require(model_server.request_started.wait(15), "The model endpoint did not receive inference.")
            db_path = data_dir / "platform.sqlite3"
            deadline = time.monotonic() + 10
            old_runtime = ""
            while time.monotonic() < deadline:
                status, old_runtime = read_request(db_path, request_id)
                if status == "running":
                    break
                time.sleep(0.05)
            require(status == "running", "No durable running request was observed before termination.")

            # Popen.kill() terminates only the Uvicorn process started above.
            process.kill()
            process.wait(timeout=10)
            request_thread.join(timeout=5)
            require(not request_thread.is_alive(), "The original request client did not observe process termination.")
            process = launch()
            wait_for_api(process, base_url, log_path)
            interrupted = api_call(base_url, "GET", f"/api/chat/requests/{request_id}").json()
            require(interrupted.get("status") == "interrupted", "Restart did not mark the running request interrupted.")
            require(model_server.chat_calls == 1, "The interrupted inference was automatically replayed after restart.")

            retried = api_call(base_url, "POST", f"/api/chat/requests/{request_id}/retry")
            require(retried.status_code == 200, f"Explicit retry failed: {retried.status_code} {retried.text}")
            require(retried.json().get("request_id") == request_id, "Retry did not reuse the original request ID.")
            completed = api_call(base_url, "GET", f"/api/chat/requests/{request_id}").json()
            require(completed.get("status") == "completed", "Explicit retry did not reach completed state.")
            require(model_server.chat_calls == 2, "Retry did not make exactly one additional model request.")

            recover_path = f"/api/chat-workspace/chats/{chat['id']}/requests/{request_id}/recover"
            recovered = api_call(base_url, "POST", recover_path)
            require(recovered.status_code == 200, f"Response recovery failed: {recovered.status_code} {recovered.text}")
            duplicate = api_call(base_url, "POST", recover_path)
            require(duplicate.status_code == 200 and duplicate.json().get("already_saved") is True, "Repeated recovery was not idempotent.")
            page = api_call(
                base_url,
                "GET",
                f"/api/chat-workspace/chats/{chat['id']}/messages",
                params={"offset": 0, "limit": 50},
            ).json()
            messages = page["messages"]
            require(
                [message["content"] for message in messages[-2:]] == [PROMPT, REPLY],
                "Canonical history does not contain exactly the prompt and recovered reply at the tail.",
            )
            require(sum(message["content"] == PROMPT for message in messages) == 1, "The user prompt was duplicated.")
            require(sum(message["content"] == REPLY for message in messages) == 1, "The assistant reply was duplicated.")
            connection = sqlite3.connect(db_path)
            try:
                integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
                stored_count = connection.execute(
                    "SELECT count(*) FROM chat_messages WHERE chat_id=?", (chat["id"],)
                ).fetchone()[0]
            finally:
                connection.close()
            require(integrity == "ok" and stored_count == 4, "SQLite integrity or final message count check failed.")
            print(
                json.dumps(
                    {
                        "result": "passed",
                        "request_id_reused": True,
                        "interrupted_status_after_restart": interrupted["status"],
                        "final_request_status": completed["status"],
                        "model_calls": model_server.chat_calls,
                        "messages_in_synthetic_conversation": stored_count,
                        "duplicate_recovery_idempotent": True,
                        "sqlite_integrity": integrity,
                        "original_request_socket_errors": request_errors,
                        "profile": "temporary disposable SQLite directory",
                    },
                    ensure_ascii=False,
                )
            )
        finally:
            if process is not None and process.poll() is None:
                process.kill()
                process.wait(timeout=10)
            model_server.shutdown()
            model_server.server_close()
            log_handle.close()


if __name__ == "__main__":
    main()
