#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, VAST Data
# Apache License 2.0 (see LICENSE or https://www.apache.org/licenses/LICENSE-2.0)
# SPDX-License-Identifier: Apache-2.0
"""Unit tests for eventdefinitions compare overrides (set-like lists, flattened metadata)."""

import sys
from pathlib import Path

collection_root = Path(__file__).parent.parent.parent.parent.parent
sys.path.insert(0, str(collection_root))

from plugins.module_utils.vast.diff import compute_patch, normalize_resource  # noqa: E402
from plugins.module_utils.vast.schema_overrides import get_overrides  # noqa: E402

OVERRIDES = get_overrides("eventdefinitions")


def _patch(current, desired):
    """Mirror BaseResource's update compare path."""
    current_normalized = normalize_resource(current, OVERRIDES, exclude_immutable=True, user_resource=desired)
    desired_normalized = normalize_resource(desired, OVERRIDES, exclude_immutable=True)
    return compute_patch(current_normalized, desired_normalized, OVERRIDES)


def _read(**fields):
    base = {
        "id": 7,
        "name": "LDAP_DEGRADED",
        "severity": "MINOR",
        "webhooks": [1, 3],
        "email_recipients": ["a@example.com", "b@example.com"],
        "metadata": {"enabled": True, "time_frame": "5m"},
    }
    base.update(fields)
    return base


def test_webhooks_order_insensitive():
    assert _patch(_read(webhooks=[3, 1]), {"webhooks": [1, 3]}) == {}


def test_webhooks_membership_change_still_patches():
    assert _patch(_read(), {"webhooks": [1, 4]}) == {"webhooks": [1, 4]}


def test_email_recipients_order_change_patches():
    desired = {"email_recipients": ["b@example.com", "a@example.com"]}
    assert _patch(_read(), desired) == desired


def test_email_recipients_same_order_idempotent():
    assert _patch(_read(), {"email_recipients": ["a@example.com", "b@example.com"]}) == {}


def test_time_frame_from_metadata_idempotent():
    assert _patch(_read(), {"time_frame": "5m"}) == {}


def test_severity_none_matches_cleared_null():
    assert _patch(_read(severity=None), {"severity": "NONE"}) == {}


def test_severity_none_clears_existing():
    assert _patch(_read(severity="MINOR"), {"severity": "NONE"}) == {"severity": "NONE"}
