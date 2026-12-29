#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, VAST Data
# Apache License 2.0 (see LICENSE or https://www.apache.org/licenses/LICENSE-2.0)
# SPDX-License-Identifier: Apache-2.0
"""Tests for VMS product version detection (``get_product_version``)."""

import sys
from pathlib import Path

import pytest

requests_mock = pytest.importorskip("requests_mock")

collection_root = Path(__file__).parent.parent.parent.parent.parent
sys.path.insert(0, str(collection_root))

from plugins.module_utils.vast.auth import build_connection
from plugins.module_utils.vast.client import VastClient
from plugins.module_utils.vast.errors import VastAPIError
from plugins.module_utils.vast.version import ensure_supported_version, get_product_version

BASE = "https://vms.test/api/latest"
JSON_CT = {"Content-Type": "application/json"}


class _Fail(Exception):
    def __init__(self, kwargs):
        self.kwargs = kwargs


class FakeModule:
    def fail_json(self, **kwargs):
        raise _Fail(kwargs)


def _client():
    return VastClient(build_connection({"vms": {"host": "vms.test", "token": "secret"}}))


def _mock(m, rows):
    m.get(f"{BASE}/versions/", json=rows, headers=JSON_CT)
    # Tenant admins get 403 on /clusters/; detection must never touch it.
    return m.get(f"{BASE}/clusters/", status_code=403, json={"code": "permission_denied"}, headers=JSON_CT)


def test_skips_running_and_failed_upgrades():
    with requests_mock.Mocker() as m:
        clusters = _mock(
            m,
            [
                {"id": 3, "status": "running", "sys_version": "5.6.0.1"},
                {"id": 2, "status": "fail", "sys_version": "5.5.1.1"},
                {"id": 1, "status": "success", "sys_version": "5.5.0.7"},
                {"id": 0, "status": "success", "sys_version": "5.4.0.3"},
            ],
        )
        assert get_product_version(_client()) == "5.5.0.7"
        assert clusters.call_count == 0


@pytest.mark.parametrize(
    "rows",
    [
        [],
        [{"id": 1, "status": "success", "sys_version": ""}],
        [{"id": 1, "status": "success"}],
    ],
)
def test_missing_version_raises(rows):
    with requests_mock.Mocker() as m:
        _mock(m, rows)
        with pytest.raises(VastAPIError, match=rf"{len(rows)} rows"):
            get_product_version(_client())


def test_no_success_entry_raises_and_fails_module():
    with requests_mock.Mocker() as m:
        _mock(m, [{"id": 1, "status": "fail", "sys_version": "5.5.0.7"}])
        with pytest.raises(VastAPIError, match="no successful entry"):
            get_product_version(_client())
        with pytest.raises(_Fail) as exc:
            ensure_supported_version(FakeModule(), _client())
    assert exc.value.kwargs["msg"] == "Failed to validate product version compatibility"
