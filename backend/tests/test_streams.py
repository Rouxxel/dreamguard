import pytest
from starlette.websockets import WebSocketDisconnect


def test_events_socket_sends_status_then_events(client):
    with client.websocket_connect("/ws/events") as socket:
        first = socket.receive_json()
        assert first["type"] == "run"
        assert first["run"]["state"] == "idle"

        client.post("/api/runs", json={"source": "fake", "max_chunks": 2})
        messages = []
        while sum(m["type"] == "event" for m in messages) < 2:
            messages.append(socket.receive_json())
        events = [m["event"] for m in messages if m["type"] == "event"]
        assert [e["sequence"] for e in events] == [1, 2]
        assert events[0]["report"]["decision"] == "APPROVE"
        assert any(m["type"] == "run" and m["run"]["state"] == "running" for m in messages)


def test_events_socket_rejects_foreign_origins(client):
    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect(
            "/ws/events", headers={"origin": "http://untrusted.invalid"}
        ) as socket:
            socket.receive_json()
    assert exc.value.code == 1008


def test_events_socket_accepts_dashboard_origin(client):
    with client.websocket_connect(
        "/ws/events", headers={"origin": "http://localhost:5173"}
    ) as socket:
        assert socket.receive_json()["type"] == "run"


def test_camera_stream_returns_mjpeg_frames(client):
    health = client.get("/").json()
    if health["camera"] != "available":
        pytest.skip("No OpenGL rendering backend available")
    response = client.get("/api/stream/camera/overhead", params={"max_frames": 2})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("multipart/x-mixed-replace")
    assert response.content.count(b"Content-Type: image/jpeg") == 2
    assert b"\xff\xd8" in response.content  # JPEG start-of-image marker


def test_unknown_camera_is_404(client):
    assert client.get("/api/stream/camera/basement").status_code == 404
def test_events_socket_pushes_run_progress_after_each_decision(client):
    with client.websocket_connect("/ws/events") as socket:
        socket.receive_json()
        client.post("/api/runs", json={"source": "fake", "max_chunks": 2})
        messages = []
        while sum(m["type"] == "event" for m in messages) < 2:
            messages.append(socket.receive_json())
        messages.append(socket.receive_json())
        after_events = [
            m["run"]["chunks"] for i, m in enumerate(messages)
            if m["type"] == "run" and i > 0 and messages[i - 1]["type"] == "event"
        ]
        assert after_events[:2] == [1, 2]




def test_broadcaster_notifies_slow_clients_of_dropped_messages():
    import asyncio

    from src.resources.event_broadcaster import _put_dropping_oldest

    queue: asyncio.Queue = asyncio.Queue(maxsize=4)
    for index in range(4):
        _put_dropping_oldest(queue, {"type": "event", "n": index})
    assert queue.full()

    # Queue is full: the oldest messages make room for a notice plus the new message.
    _put_dropping_oldest(queue, {"type": "event", "n": 4})
    messages = [queue.get_nowait() for _ in range(queue.qsize())]
    types = [m["type"] for m in messages]
    assert types[0] == "event"
    assert {"type": "notice", "dropped_total": 2} in messages
    assert messages[-1] == {"type": "event", "n": 4}

    # The total is cumulative: refill to full, overflow again, and the count keeps growing.
    while not queue.full():
        _put_dropping_oldest(queue, {"type": "event", "n": 99})
    _put_dropping_oldest(queue, {"type": "event", "n": 100})
    notices = [
        m for m in (queue.get_nowait() for _ in range(queue.qsize())) if m["type"] == "notice"
    ]
    assert notices
    assert max(n["dropped_total"] for n in notices) > 2


def test_broadcaster_does_not_notify_when_nothing_was_dropped():
    import asyncio

    from src.resources.event_broadcaster import _put_dropping_oldest

    queue: asyncio.Queue = asyncio.Queue(maxsize=4)
    _put_dropping_oldest(queue, {"type": "event", "n": 0})
    assert queue.get_nowait() == {"type": "event", "n": 0}
    assert queue.empty()
