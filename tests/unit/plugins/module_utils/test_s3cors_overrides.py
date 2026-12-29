#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, VAST Data
# Apache License 2.0 (see LICENSE or https://www.apache.org/licenses/LICENSE-2.0)
# SPDX-License-Identifier: Apache-2.0
"""Unit tests for view S3 CORS compare canonicalization and cluster-flag hook."""

import sys
from pathlib import Path
from unittest.mock import MagicMock, PropertyMock

import pytest

collection_root = Path(__file__).parent.parent.parent.parent.parent
sys.path.insert(0, str(collection_root))

from plugins.module_utils.vast.client import RESTFailure  # noqa: E402
from plugins.module_utils.vast.errors import VastAPIError  # noqa: E402
from plugins.module_utils.vast.s3cors import (  # noqa: E402
    s3cors_compare_normalizer,
    s3cors_current_unreliable,
)
from plugins.module_utils.vast.schema_overrides import get_overrides  # noqa: E402

LIVE_RULE = {
    "allowed_origins": ["https://a.example.com"],
    "allowed_methods": ["GET", "PUT"],
    "allowed_headers": [],
    "expose_headers": [],
    "max_age_seconds": None,
    "s3_id": "",
}
CANONICAL_RULE = {"allowed_origins": ["https://a.example.com"], "allowed_methods": ["GET", "PUT"]}


def test_live_read_strips_server_defaults_and_s3_id():
    assert s3cors_compare_normalizer({"cors_rules": [LIVE_RULE]}) == {"cors_rules": [CANONICAL_RULE]}


def test_live_read_keeps_set_optional_fields():
    rule = dict(LIVE_RULE, allowed_headers=["*"], expose_headers=["ETag"], max_age_seconds=300)
    assert s3cors_compare_normalizer({"cors_rules": [rule]}) == {
        "cors_rules": [dict(CANONICAL_RULE, allowed_headers=["*"], expose_headers=["ETag"], max_age_seconds=300)]
    }


def test_no_rules_means_unconfigured():
    assert s3cors_compare_normalizer({"cors_rules": []}) == {}
    assert s3cors_compare_normalizer({}) == {}


def test_aws_camel_case_converts_to_snake_case():
    desired = {
        "aws_cors_rules": [
            {
                "AllowedOrigins": ["https://a.example.com"],
                "AllowedMethods": ["GET", "PUT"],
                "AllowedHeaders": ["*"],
                "ExposeHeaders": ["ETag"],
                "MaxAgeSeconds": 60,
            }
        ]
    }
    assert s3cors_compare_normalizer(desired) == {
        "cors_rules": [dict(CANONICAL_RULE, allowed_headers=["*"], expose_headers=["ETag"], max_age_seconds=60)]
    }


def test_desired_empty_optional_fields_are_dropped():
    desired = {"cors_rules": [dict(CANONICAL_RULE, allowed_headers=[], max_age_seconds=None)]}
    assert s3cors_compare_normalizer(desired) == {"cors_rules": [CANONICAL_RULE]}


def test_string_list_order_does_not_look_like_drift():
    reordered = {
        "cors_rules": [
            {
                "allowed_origins": ["https://b.example.com", "https://a.example.com"],
                "allowed_methods": ["PUT", "GET"],
                "allowed_headers": ["X-B", "X-A"],
                "expose_headers": ["ETag", "Content-Type"],
            }
        ]
    }
    desired = {
        "cors_rules": [
            {
                "allowed_origins": ["https://a.example.com", "https://b.example.com"],
                "allowed_methods": ["GET", "PUT"],
                "allowed_headers": ["X-A", "X-B"],
                "expose_headers": ["Content-Type", "ETag"],
            }
        ]
    }
    assert s3cors_compare_normalizer(reordered) == s3cors_compare_normalizer(desired)


def test_override_wires_create_replaces_and_keeps_info_reads_raw():
    overrides = get_overrides("view_s3cors_configuration", (5, 5))
    assert overrides["create_replaces"] is True
    assert overrides["compare_normalizer"] is s3cors_compare_normalizer
    assert overrides["current_unreliable"] is s3cors_current_unreliable
    # Shared with view_s3cors_configuration_info: a read normalizer would reshape
    # its output and drop aws_format=true responses.
    assert "response_normalizer" not in overrides


def test_current_unreliable_reflects_cluster_flag():
    client = MagicMock()
    type(client).cluster = PropertyMock(return_value={"s3_allow_cors": True})
    assert s3cors_current_unreliable(client) is True

    type(client).cluster = PropertyMock(return_value={"s3_allow_cors": False})
    assert s3cors_current_unreliable(client) is False

    type(client).cluster = PropertyMock(return_value={})
    assert s3cors_current_unreliable(client) is False


def test_current_unreliable_wraps_cluster_read_errors():
    client = MagicMock()
    type(client).cluster = PropertyMock(side_effect=VastAPIError("GET /clusters/ -> 403"))
    with pytest.raises(VastAPIError, match="s3_allow_cors"):
        s3cors_current_unreliable(client)

    type(client).cluster = PropertyMock(side_effect=IndexError("list index out of range"))
    with pytest.raises(VastAPIError, match="s3_allow_cors"):
        s3cors_current_unreliable(client)

    type(client).cluster = PropertyMock(side_effect=RESTFailure("GET", "/clusters/", 500, "boom"))
    with pytest.raises(VastAPIError, match="s3_allow_cors"):
        s3cors_current_unreliable(client)


def test_current_unreliable_true_when_tenant_admin_cannot_read_cluster():
    client = MagicMock()
    type(client).cluster = PropertyMock(side_effect=RESTFailure("GET", "/clusters/", 403, "permission_denied"))
    assert s3cors_current_unreliable(client) is True
