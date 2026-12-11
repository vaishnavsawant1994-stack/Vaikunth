"""Measure paginated Chat API behavior on disposable synthetic SQLite data.

Run with: .venv\\Scripts\\python.exe scripts\\benchmark-chat-history.py
The benchmark uses a temporary directory and never opens the owner's database.
"""
from __future__ import annotations

import json
import tempfile
import time
import tracemalloc
import uuid
import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend import main, setup_platform as sp
from backend import chat_workspace


def timed(client: TestClient, method: str, path: str, **kwargs):
    statements: list[str] = []
    previous = sp.sqlite3.connect

    def connect(*args, **options):
        connection = previous(*args, **options)
        connection.set_trace_callback(statements.append)
        return connection

    sp.sqlite3.connect = connect
    tracemalloc.start()
    start = time.perf_counter()
    try:
        response = client.request(method, path, **kwargs)
        elapsed_ms = (time.perf_counter() - start) * 1000
        _, peak_bytes = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
        sp.sqlite3.connect = previous
    response.raise_for_status()
    return response, {
        "latency_ms": round(elapsed_ms, 2),
        "sqlite_statements": len(statements),
        "python_peak_bytes": peak_bytes,
        "response_bytes": len(response.content),
    }


def timed_create(count: int, messages: list[dict]):
    statements: list[str] = []
    previous = sp.sqlite3.connect

    def connect(*args, **options):
        connection = previous(*args, **options)
        connection.set_trace_callback(statements.append)
        return connection

    sp.sqlite3.connect = connect
    tracemalloc.start()
    start = time.perf_counter()
    try:
        with chat_workspace.store(True) as connection:
            created = chat_workspace.save(connection, chat_workspace.Save(title=f"Performance {count}", messages=messages))
        elapsed_ms = (time.perf_counter() - start) * 1000
        _, peak_bytes = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
        sp.sqlite3.connect = previous
    return created, {
        "latency_ms": round(elapsed_ms, 2),
        "sqlite_statements": len(statements),
        "python_peak_bytes": peak_bytes,
        "response_bytes": 0,
    }


def main_benchmark():
    original_root = sp.ROOT
    base = "/api/chat-workspace"
    results = []
    try:
        with tempfile.TemporaryDirectory(prefix="vaikunth-chat-perf-") as temporary:
            sp.ROOT = Path(temporary) / "setup"
            with TestClient(main.app) as client:
                for count in (100, 1_000, 5_000, 10_000):
                    search_term = {100: "probealpha", 1_000: "probebeta", 5_000: "probeingamma", 10_000: "probedelta"}[count]
                    messages = [
                        {"id": str(uuid.uuid4()), "role": "user" if i % 2 == 0 else "assistant",
                         "content": f"Synthetic {search_term} history message {i}: " + ("x" * 80)}
                        for i in range(count)
                    ]
                    # The app's normal JSON request cap is 350 KB. Larger histories
                    # are seeded through the same validated storage function so the
                    # read-path measurements can still exercise 5k and 10k histories.
                    if count <= 1_000:
                        created, create_metrics = timed(
                            client, "POST", base + "/chats",
                            json={"title": f"Performance {count}", "messages": messages},
                        )
                        ident = created.json()["id"]
                    else:
                        created, create_metrics = timed_create(count, messages)
                        ident = created["id"]
                    opened, open_metrics = timed(client, "GET", f"{base}/chats/{ident}?include_messages=false")
                    latest, latest_metrics = timed(client, "GET", f"{base}/chats/{ident}/messages?offset={max(0, count-50)}&limit=50")
                    older, older_metrics = timed(client, "GET", f"{base}/chats/{ident}/messages?offset={max(0, count-100)}&limit=50")
                    search, search_metrics = timed(
                        client, "GET", base + "/search",
                        params={"query": search_term, "limit": 30},
                    )
                    _, append_metrics = timed(
                        client, "POST", f"{base}/chats/{ident}/messages/append",
                        json={"revision": opened.json()["revision"], "expected_count": count,
                              "idempotency_key": str(uuid.uuid4()),
                              "messages": [{"id": str(uuid.uuid4()), "role": "assistant", "content": "Synthetic append"}],
                              "meta": opened.json()["meta"]},
                    )
                    assert opened.json()["message_count"] == count
                    assert len(latest.json()["messages"]) == min(50, count)
                    assert len(older.json()["messages"]) == min(50, count)
                    assert search.json()["total"] == count
                    assert len(search.json()["results"]) == min(30, count)
                    db_size = (Path(temporary) / "setup" / "platform.sqlite3").stat().st_size
                    results.append({
                        "messages": count,
                        "create": create_metrics,
                        "open_metadata": open_metrics,
                        "latest_page": latest_metrics,
                        "older_page": older_metrics,
                        "indexed_search": search_metrics,
                        "search_total": search.json()["total"],
                        "search_returned": len(search.json()["results"]),
                        "incremental_append": append_metrics,
                        "loaded_message_count": len(latest.json()["messages"]),
                        "database_bytes": db_size,
                    })
                    print(json.dumps(results[-1], sort_keys=True))
    finally:
        sp.ROOT = original_root
    return results


if __name__ == "__main__":
    main_benchmark()
