#!/usr/bin/env python
# -*- coding: utf-8 -*-
# Copyright: (c) 2026, VAST Data
# Apache License 2.0 (see LICENSE or https://www.apache.org/licenses/LICENSE-2.0)
# SPDX-License-Identifier: Apache-2.0
"""Runtime tests for generated view_s3cors_configuration module."""

from unittest.mock import MagicMock, PropertyMock

from ansible_collections.vastdata.vms.plugins.module_utils.vast.client import RESTFailure
from ansible_collections.vastdata.vms.plugins.module_utils.vast.errors import VastAPIError, VastNotFoundError
from ansible_collections.vastdata.vms.plugins.module_utils.vast.schema_overrides import get_overrides
from ansible_collections.vastdata.vms.plugins.modules.view_s3cors_configuration import ViewS3corsConfiguration

RULES = [{"allowed_origins": ["https://a.example.com"], "allowed_methods": ["GET", "PUT"]}]
OTHER_RULES = [{"allowed_origins": ["https://b.example.com"], "allowed_methods": ["HEAD"]}]
LIVE_RULE = dict(RULES[0], allowed_headers=[], expose_headers=[], max_age_seconds=None, s3_id="")


def _resource(current, params, s3_allow_cors, check_mode=False):
    resource = ViewS3corsConfiguration.__new__(ViewS3corsConfiguration)
    resource.module = MagicMock()
    resource.module.exit_json.side_effect = SystemExit
    resource.module.fail_json.side_effect = SystemExit
    resource.params = {"vms": {}, "view_id": 7, "cors_rules": None, "aws_cors_rules": None, **params}
    resource.check_mode = check_mode
    resource._exclude = set(resource._EXCLUDE_KEYS) | {"view_id"}
    resource.overrides = get_overrides("view_s3cors_configuration", (5, 5))
    resource.client = MagicMock()
    resource.cluster_read = PropertyMock(return_value={"s3_allow_cors": s3_allow_cors})
    type(resource.client).cluster = resource.cluster_read
    endpoint = resource.client.api.__getitem__.return_value.__getitem__.return_value.__getitem__.return_value
    endpoint.first.return_value = current
    endpoint.post.side_effect = lambda **body: body
    endpoint.delete.return_value = {}
    resource.endpoint = endpoint
    return resource


def _run(resource):
    try:
        resource.run()
    except SystemExit:
        pass
    call = resource.module.exit_json.call_args
    return call.kwargs if call else {}


class TestFlagOff:
    """GET is accurate: compare and skip writes that are not needed."""

    def test_identical_rules_are_a_noop(self):
        resource = _resource({"cors_rules": [LIVE_RULE]}, {"state": "present", "cors_rules": RULES}, False)
        result = _run(resource)
        assert result["changed"] is False
        resource.endpoint.post.assert_not_called()
        resource.cluster_read.assert_called_once()

    def test_different_rules_post_without_cluster_read(self):
        resource = _resource({"cors_rules": [LIVE_RULE]}, {"state": "present", "cors_rules": OTHER_RULES}, False)
        result = _run(resource)
        assert result["changed"] is True
        assert result["diff"] == {"before": {"cors_rules": RULES}, "after": {"cors_rules": OTHER_RULES}}
        resource.endpoint.post.assert_called_once_with(cors_rules=OTHER_RULES)
        resource.cluster_read.assert_not_called()

    def test_absent_with_nothing_configured_is_a_noop(self):
        resource = _resource({}, {"state": "absent"}, False)
        result = _run(resource)
        assert result["changed"] is False
        resource.endpoint.delete.assert_not_called()
        resource.cluster_read.assert_not_called()

    def test_absent_with_rules_deletes_without_cluster_read(self):
        resource = _resource({"cors_rules": [LIVE_RULE]}, {"state": "absent"}, False)
        result = _run(resource)
        assert result["changed"] is True
        assert result["diff"] == {"before": {"cors_rules": RULES}, "after": {}}
        resource.endpoint.delete.assert_called_once_with()
        resource.cluster_read.assert_not_called()

    def test_empty_rule_list_deletes(self):
        resource = _resource({"cors_rules": [LIVE_RULE]}, {"state": "present", "cors_rules": []}, False)
        result = _run(resource)
        assert result["changed"] is True
        resource.endpoint.delete.assert_called_once_with()
        resource.endpoint.post.assert_not_called()


class TestFlagOn:
    """GET may report the inherited cluster default: write even when it looks in sync."""

    def test_identical_rules_still_post_with_empty_diff_before(self):
        resource = _resource({"cors_rules": [LIVE_RULE]}, {"state": "present", "cors_rules": RULES}, True)
        result = _run(resource)
        assert result["changed"] is True
        assert result["diff"] == {"before": {}, "after": {"cors_rules": RULES}}
        assert result["view_s3cors_configuration"] == {"cors_rules": RULES}
        resource.endpoint.post.assert_called_once_with(cors_rules=RULES)

    def test_different_rules_post_without_cluster_read(self):
        resource = _resource({"cors_rules": [LIVE_RULE]}, {"state": "present", "cors_rules": OTHER_RULES}, True)
        result = _run(resource)
        assert result["changed"] is True
        resource.endpoint.post.assert_called_once_with(cors_rules=OTHER_RULES)
        resource.cluster_read.assert_not_called()

    def test_absent_empty_read_exits_unchanged_without_delete(self):
        """Non-S3 views return no rules even with s3_allow_cors on; do not send DELETE (400)."""
        resource = _resource({"cors_rules": []}, {"state": "absent"}, True)
        result = _run(resource)
        assert result["changed"] is False
        resource.endpoint.delete.assert_not_called()
        resource.cluster_read.assert_not_called()

    def test_absent_with_inherited_rule_deletes_without_cluster_read(self):
        resource = _resource({"cors_rules": [LIVE_RULE]}, {"state": "absent"}, True)
        result = _run(resource)
        assert result["changed"] is True
        assert result["diff"] == {"before": {"cors_rules": RULES}, "after": {}}
        resource.endpoint.delete.assert_called_once_with()
        resource.cluster_read.assert_not_called()

    def test_absent_not_found_fails_module_when_flag_on(self):
        resource = _resource({"cors_rules": [LIVE_RULE]}, {"state": "absent"}, True)
        resource.endpoint.delete.side_effect = VastNotFoundError("DELETE -> 404")
        _run(resource)
        resource.module.fail_json.assert_called_once()
        msg = resource.module.fail_json.call_args.kwargs["msg"]
        assert "Failed to delete s3cors_configuration" in msg
        assert "DELETE -> 404" in msg

    def test_absent_api_error_fails_when_flag_on(self):
        resource = _resource({"cors_rules": [LIVE_RULE]}, {"state": "absent"}, True)
        resource.endpoint.delete.side_effect = VastAPIError("DELETE -> 503")
        _run(resource)
        resource.module.fail_json.assert_called_once()
        msg = resource.module.fail_json.call_args.kwargs["msg"]
        assert "Failed to delete s3cors_configuration" in msg
        assert "DELETE -> 503" in msg

    def test_check_mode_reports_change_with_empty_diff_before_without_posting(self):
        resource = _resource({"cors_rules": [LIVE_RULE]}, {"state": "present", "cors_rules": RULES}, True, check_mode=True)
        result = _run(resource)
        assert result["changed"] is True
        assert result["diff"] == {"before": {}, "after": {"cors_rules": RULES}}
        resource.endpoint.post.assert_not_called()

    def test_check_mode_absent_reports_change_without_deleting(self):
        resource = _resource({"cors_rules": [LIVE_RULE]}, {"state": "absent"}, True, check_mode=True)
        result = _run(resource)
        assert result["changed"] is True
        assert result["diff"] == {"before": {"cors_rules": RULES}, "after": {}}
        resource.endpoint.delete.assert_not_called()


def test_present_without_rules_is_a_read():
    resource = _resource({"cors_rules": [LIVE_RULE]}, {"state": "present"}, True)
    result = _run(resource)
    assert result["changed"] is False
    resource.endpoint.post.assert_not_called()
    resource.endpoint.delete.assert_not_called()
    resource.cluster_read.assert_not_called()


def test_aws_rules_compare_against_snake_case_read():
    aws = [{"AllowedOrigins": ["https://a.example.com"], "AllowedMethods": ["PUT", "GET"]}]
    resource = _resource({"cors_rules": [LIVE_RULE]}, {"state": "present", "aws_cors_rules": aws}, False)
    result = _run(resource)
    assert result["changed"] is False
    resource.endpoint.post.assert_not_called()


def test_post_response_drives_diff_after():
    echoed = dict(OTHER_RULES[0], allowed_headers=["*"], s3_id="server-id")
    resource = _resource({"cors_rules": [LIVE_RULE]}, {"state": "present", "cors_rules": OTHER_RULES}, False)
    resource.endpoint.post.side_effect = None
    resource.endpoint.post.return_value = {"cors_rules": [echoed]}
    result = _run(resource)
    assert result["changed"] is True
    assert result["diff"]["after"] == {"cors_rules": [dict(OTHER_RULES[0], allowed_headers=["*"])]}


def test_post_failure_fails_module():
    resource = _resource({}, {"state": "present", "cors_rules": RULES}, False)
    resource.endpoint.post.side_effect = VastAPIError("POST -> 400")
    _run(resource)
    resource.module.fail_json.assert_called_once()


def test_delete_failure_fails_module():
    resource = _resource({"cors_rules": [LIVE_RULE]}, {"state": "absent"}, False)
    resource.endpoint.delete.side_effect = VastAPIError("DELETE -> 500")
    _run(resource)
    resource.module.fail_json.assert_called_once()
    msg = resource.module.fail_json.call_args.kwargs["msg"]
    assert "Failed to delete s3cors_configuration" in msg
    assert "DELETE -> 500" in msg


def test_delete_not_found_fails_module_when_flag_off():
    resource = _resource({"cors_rules": [LIVE_RULE]}, {"state": "absent"}, False)
    resource.endpoint.delete.side_effect = VastNotFoundError("DELETE -> 404")
    _run(resource)
    resource.module.fail_json.assert_called_once()
    msg = resource.module.fail_json.call_args.kwargs["msg"]
    assert "Failed to delete s3cors_configuration" in msg
    assert "DELETE -> 404" in msg


def test_cluster_read_api_error_fails_module():
    resource = _resource({"cors_rules": [LIVE_RULE]}, {"state": "present", "cors_rules": RULES}, False)
    resource.cluster_read.side_effect = VastAPIError("GET /clusters/ -> 403")
    _run(resource)
    resource.module.fail_json.assert_called_once()
    msg = resource.module.fail_json.call_args.kwargs["msg"]
    assert "s3_allow_cors" in msg
    assert "views/7/s3cors_configuration" in msg
    assert "GET /clusters/ -> 403" in msg


def test_tenant_admin_cluster_403_rewrites_matching_rules():
    resource = _resource({"cors_rules": [LIVE_RULE]}, {"state": "present", "cors_rules": RULES}, False)
    resource.cluster_read.side_effect = RESTFailure("GET", "/clusters/", 403, "permission_denied")
    result = _run(resource)
    resource.module.fail_json.assert_not_called()
    assert result["changed"] is True
    assert result["diff"] == {"before": {}, "after": {"cors_rules": RULES}}
    resource.endpoint.post.assert_called_once_with(cors_rules=RULES)


def test_cluster_read_empty_list_fails_module():
    resource = _resource({"cors_rules": [LIVE_RULE]}, {"state": "present", "cors_rules": RULES}, False)
    resource.cluster_read.side_effect = IndexError("list index out of range")
    _run(resource)
    resource.module.fail_json.assert_called_once()
    msg = resource.module.fail_json.call_args.kwargs["msg"]
    assert "s3_allow_cors" in msg
    assert "views/7/s3cors_configuration" in msg
