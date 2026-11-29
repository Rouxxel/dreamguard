"""The backend must keep working when camera rendering is unavailable (e.g. no OpenGL,
as on the Windows CI runner): the camera service reports the failure instead of crashing,
and the camera stream answers 503 rather than hanging."""

import time

import pytest

from src.resources.camera_service import CameraService


def _broken_render(*args, **kwargs):
    raise RuntimeError("gladLoadGL error")


def test_camera_service_reports_failure_instead_of_crashing(monkeypatch):
    pytest.importorskip("mujoco")
    from dreamguard.sim import SimRobot

    monkeypatch.setattr(SimRobot, "render", _broken_render)
    robot = SimRobot()
    service = CameraService(robot, fps=30, jpeg_quality=85)
    service.start(wait_seconds=5)
    try:
        deadline = time.monotonic() + 5
        while service.error is None and time.monotonic() < deadline:
            time.sleep(0.05)
        assert service.error is not None
        assert "gladLoadGL" in service.error
        assert not service.available
        assert service.latest("overhead") is None
    finally:
        service.stop()
        robot.close()


def test_camera_stream_returns_503_when_rendering_is_unavailable(client, monkeypatch):
    from src.resources.run_service import get_manager

    monkeypatch.setattr(CameraService, "available", property(lambda self: False))
    monkeypatch.setattr(get_manager().camera, "error", "gladLoadGL error", raising=False)
    response = client.get("/api/stream/camera/overhead", params={"max_frames": 1})
    assert response.status_code == 503
    assert "unavailable" in response.json()["detail"].lower()


def test_scripted_run_completes_when_rendering_is_unavailable(client, monkeypatch):
    """Offline sources never render; a broken camera must not affect them."""
    from conftest import wait_for

    monkeypatch.setattr(CameraService, "available", property(lambda self: False))
    response = client.post("/api/runs", json={"source": "fake", "max_chunks": 2})
    assert response.status_code == 201

    status = wait_for(
        lambda: client.get("/api/runs/current").json()["state"] in ("completed", "stopped", "error")
        and client.get("/api/runs/current").json()
    )
    assert status["state"] == "completed"
    assert status["chunks"] == 2
