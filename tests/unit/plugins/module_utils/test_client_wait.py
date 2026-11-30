# Copyright: (c) 2026, VAST Data
# Apache License 2.0 (see LICENSE or https://www.apache.org/licenses/LICENSE-2.0)
# SPDX-License-Identifier: Apache-2.0
"""Tests for resilient asynchronous task polling."""

from unittest.mock import MagicMock, patch

import pytest
from ansible_collections.vastdata.vms.plugins.module_utils.vast.client import VastClient
from ansible_collections.vastdata.vms.plugins.module_utils.vast.errors import (
    VastAPIError,
    VastTaskNotFoundError,
    VastTaskRetryableError,
    VastTransportError,
)
from ansible_collections.vastdata.vms.plugins.module_utils.vast.timeouts import (
    DEFAULT_TASK_TIMEOUT,
    TASK_DISCOVERY_TIMEOUT,
    TASK_TIMEOUT_GRACE,
)


def test_wait_for_task_tolerates_transport_errors_longer_than_six_polls():
    """A VMS restart / HA failover (transport errors) is waited out until timeout."""
    client = VastClient.__new__(VastClient)
    client._get_task = MagicMock(side_effect=[VastTransportError("connection refused")] * 20 + [{"id": 15, "state": "COMPLETED"}])

    with patch("ansible_collections.vastdata.vms.plugins.module_utils.vast.client.time.sleep"):
        result = client.wait_for_task(15, timeout=3000, poll_interval=5)

    assert result["state"] == "COMPLETED"
    assert client._get_task.call_count == 21


def test_wait_for_task_fails_fast_on_api_errors():
    """API-level polling errors (e.g. task not found, 401) fail after six polls."""
    client = VastClient.__new__(VastClient)
    client._get_task = MagicMock(side_effect=VastAPIError("Task 15 not found"))

    with patch("ansible_collections.vastdata.vms.plugins.module_utils.vast.client.time.sleep"):
        with pytest.raises(VastAPIError, match="not found"):
            client.wait_for_task(15, timeout=3000, poll_interval=5)

    assert client._get_task.call_count == 6


class _FakeClock:
    """Deterministic clock: each ``sleep`` advances ``time``."""

    def __init__(self):
        self.now = 0.0

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def _wait_with_clock(get_task, **kwargs):
    client = VastClient.__new__(VastClient)
    client._get_task = get_task
    clock = _FakeClock()
    with patch("ansible_collections.vastdata.vms.plugins.module_utils.vast.client.time", clock):
        return client.wait_for_task(15, poll_interval=5, **kwargs), clock


def test_wait_for_task_without_timeout_uses_task_timeout_in_seconds():
    """No explicit timeout: wait as long as VMS allows the task to run."""
    running = {"id": 15, "state": "RUNNING", "timeout_in_seconds": 4200}
    get_task = MagicMock(side_effect=[running] * 200 + [{"id": 15, "state": "COMPLETED"}])

    result, clock = _wait_with_clock(get_task)

    assert result["state"] == "COMPLETED"
    assert clock.now == 1000


@pytest.mark.parametrize(
    "timeout, task_timeout, expected",
    [
        pytest.param(None, 600, 600 + TASK_TIMEOUT_GRACE, id="task-timeout"),
        pytest.param(None, 4 * 3600, 4 * 3600 + TASK_TIMEOUT_GRACE, id="long-task-timeout-not-capped"),
        pytest.param(None, None, DEFAULT_TASK_TIMEOUT + TASK_TIMEOUT_GRACE, id="no-task-timeout-fallback"),
        pytest.param(120, 4200, 120, id="explicit-below-task-timeout"),
        pytest.param(9000, 30 * 24 * 3600, 9000, id="explicit-not-capped"),
    ],
)
def test_wait_for_task_max_wait(timeout, task_timeout, expected):
    running = {"id": 15, "state": "RUNNING"}
    if task_timeout is not None:
        running["timeout_in_seconds"] = task_timeout

    with pytest.raises(VastAPIError, match=f"timed out after {expected}s"):
        _wait_with_clock(MagicMock(return_value=running), timeout=timeout)


@pytest.mark.parametrize("state", ["FAILED", "TIMEOUT", "PARTIALLY_COMPLETED", "UNKNOWN"])
def test_wait_for_task_non_running_state_fails_immediately(state):
    """Anything VMS reports other than RUNNING / success is final."""
    task = {"id": 15, "state": state, "messages": ["first", "vms reason"]}
    get_task = MagicMock(return_value=task)

    with pytest.raises(VastAPIError, match=rf"failed \({state}\): vms reason"):
        _wait_with_clock(get_task)

    assert get_task.call_count == 1


def test_wait_for_task_clock_starts_when_task_is_found():
    """Without wait_timeout, time spent finding the task does not eat the task budget."""
    unreachable = [VastTransportError("connection refused")] * 50  # 250s
    running = [{"id": 15, "state": "RUNNING", "timeout_in_seconds": 100}] * 25  # 125s after discovery
    get_task = MagicMock(side_effect=unreachable + running + [{"id": 15, "state": "COMPLETED"}])

    result, clock = _wait_with_clock(get_task)

    assert result["state"] == "COMPLETED"
    assert clock.now == 375


def test_wait_for_task_discovery_timeout_without_wait_timeout():
    get_task = MagicMock(side_effect=VastTransportError("connection refused"))

    with pytest.raises(VastAPIError, match=f"timed out after {TASK_DISCOVERY_TIMEOUT}s.*connection refused"):
        _wait_with_clock(get_task)


def test_wait_for_task_wait_timeout_is_hard_cap_across_phases():
    """Discovery time counts against an explicit wait_timeout."""
    unreachable = [VastTransportError("connection refused")] * 20  # 100s
    running = {"id": 15, "state": "RUNNING", "timeout_in_seconds": 4200}
    clock = _FakeClock()
    client = VastClient.__new__(VastClient)
    client._get_task = MagicMock(side_effect=unreachable + [running] * 100)

    with patch("ansible_collections.vastdata.vms.plugins.module_utils.vast.client.time", clock):
        with pytest.raises(VastAPIError, match="timed out after 120s"):
            client.wait_for_task(15, timeout=120, poll_interval=5)

    assert clock.now == 120


def test_wait_for_task_wait_timeout_extends_discovery():
    """An explicit wait_timeout lets discovery outlast TASK_DISCOVERY_TIMEOUT."""
    unreachable = [VastTransportError("connection refused")] * 80  # 400s
    get_task = MagicMock(side_effect=unreachable + [{"id": 15, "state": "COMPLETED"}])

    result, clock = _wait_with_clock(get_task, timeout=9000)

    assert result["state"] == "COMPLETED"
    assert clock.now == 400


def test_wait_for_task_discovery_tolerates_task_not_yet_visible():
    """Task missing from vtasks right after submit / failover is retried, not failed after 6 polls."""
    missing = [VastTaskNotFoundError("Task 15 not found")] * 20  # 100s, well past _MAX_POLL_RETRIES
    get_task = MagicMock(side_effect=missing + [{"id": 15, "state": "COMPLETED"}])

    result, clock = _wait_with_clock(get_task)

    assert result["state"] == "COMPLETED"
    assert clock.now == 100


def test_wait_for_task_discovery_gives_up_on_missing_task_at_deadline():
    get_task = MagicMock(side_effect=VastTaskNotFoundError("Task 15 not found"))

    with pytest.raises(VastAPIError, match=f"timed out after {TASK_DISCOVERY_TIMEOUT}s.*not found"):
        _wait_with_clock(get_task)


def test_wait_for_task_task_vanishing_after_discovery_fails_fast():
    """Once found, a task disappearing is a real answer: fail after _MAX_POLL_RETRIES."""
    running = {"id": 15, "state": "RUNNING", "timeout_in_seconds": 4200}
    get_task = MagicMock(side_effect=[running] + [VastTaskNotFoundError("Task 15 not found")] * 20)

    with pytest.raises(VastTaskNotFoundError):
        _wait_with_clock(get_task)

    assert get_task.call_count == 1 + VastClient._MAX_POLL_RETRIES


def test_wait_for_task_retryable_failure():
    task = {"id": 15, "state": "FAILED", "info": {"error_code": "retry"}, "messages": ["busy, retry later"]}

    with pytest.raises(VastTaskRetryableError, match=r"retryable \(error_code=retry\): busy, retry later"):
        _wait_with_clock(MagicMock(return_value=task))


def test_wait_for_task_zero_task_timeout_is_honoured():
    """timeout_in_seconds=0 is a reported value, not "missing": budget is just the grace."""
    running = {"id": 15, "state": "RUNNING", "timeout_in_seconds": 0}

    with pytest.raises(VastAPIError, match=f"timed out after {TASK_TIMEOUT_GRACE}s"):
        _wait_with_clock(MagicMock(return_value=running))
