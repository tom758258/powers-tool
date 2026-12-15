"""Shared pytest configuration for WebUI tests."""

from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient


pytest.register_assert_rewrite(
    "_webui_shared",
    "_webui_api_helpers",
)

@pytest.fixture
def client():
    from powers_tool_core.testing.simulator import SimulatedResourceManager
    from powers_tool_webui.app import app
    from powers_tool_webui.jobs import job_manager

    def reset_job_manager() -> None:
        job_manager.jobs.clear()
        job_manager._simulator = SimulatedResourceManager()
        job_manager._simulation_io_lock = asyncio.Lock()
        job_manager.active_job_id = None
        job_manager._shutdown_started = False
        job_manager._shutdown_job_ids.clear()

    reset_job_manager()
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        reset_job_manager()
