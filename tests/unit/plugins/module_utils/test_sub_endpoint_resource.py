#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Unit tests for SubEndpointResource read behavior (array vs single object)."""

import sys
from pathlib import Path
from unittest.mock import MagicMock

# Add collection root to path for importing module_utils
collection_root = Path(__file__).parent.parent.parent.parent.parent
sys.path.insert(0, str(collection_root))

from plugins.module_utils.vast import sub_endpoint_resource as sub_endpoint_module  # noqa: E402
from plugins.module_utils.vast.errors import VastAPIError  # noqa: E402
from plugins.module_utils.vast.sub_endpoint_resource import (  # noqa: E402
    CrudCapability,
    SubEndpointResource,
)


class _FakeApiBase:
    """Stand-in for the client API segment, mirroring get()/first() semantics."""

    def __init__(self, results):
        self._results = list(results)
        self.get_calls = []
        self.first_calls = []

    def get(self, **params):
        self.get_calls.append(params)
        return list(self._results)

    def first(self, **params):
        self.first_calls.append(params)
        return self._results[0] if self._results else None


def _make_sub(
    returns_list,
    results,
    path_has_id=True,
    supported=frozenset({CrudCapability.READ}),
    parent_resource="vms",
    overrides=None,
):
    """Build a SubEndpointResource instance bypassing __init__ (no live VMS)."""
    fake = _FakeApiBase(results)

    class _S(SubEndpointResource):
        pass

    _S.parent_resource = parent_resource
    _S.sub_path = "configured_idps"
    _S.path_has_id = path_has_id
    _S.returns_list = returns_list
    _S.supported_operations = supported
    _S._api_base = property(lambda self: fake)  # type: ignore[assignment]

    sub = _S.__new__(_S)
    sub.module = MagicMock()
    sub.params = {}
    sub.check_mode = False
    sub._exclude = set(SubEndpointResource._EXCLUDE_KEYS)
    sub.overrides = overrides or {}
    sub._fake = fake
    return sub


def test_init_prefers_endpoint_override_and_falls_back_to_parent(monkeypatch):
    """Only explicitly configured endpoint keys replace historical parent overrides."""

    class VmsNetworkSettings(SubEndpointResource):
        parent_resource = "vms"
        sub_path = "network_settings"

    def fake_connection_init(self, module):
        self.module = module
        self.params = {}
        self.cluster_mm = (5, 5)

    monkeypatch.setattr(VmsNetworkSettings, "_init_vast_connection", fake_connection_init)
    monkeypatch.setattr(
        sub_endpoint_module,
        "get_overrides",
        lambda key, cluster_mm: {"selected": key},
    )

    monkeypatch.setattr(sub_endpoint_module, "has_overrides", lambda key: key == "vms_network_settings")
    endpoint = VmsNetworkSettings(MagicMock())
    assert endpoint.overrides == {"selected": "vms_network_settings"}

    monkeypatch.setattr(sub_endpoint_module, "has_overrides", lambda key: False)
    fallback = VmsNetworkSettings(MagicMock())
    assert fallback.overrides == {"selected": "vms"}


class TestGetReturnsList:
    """returns_list=True surfaces the whole array response."""

    def test_multiple_items_survive(self):
        """All elements survive instead of collapsing to the first."""
        sub = _make_sub(returns_list=True, results=["okta", "azure", "ping"])
        assert sub.get() == ["okta", "azure", "ping"]

    def test_empty_stays_empty_list(self):
        """An empty collection reads back as []."""
        sub = _make_sub(returns_list=True, results=[])
        assert sub.get() == []

    def test_routes_through_get_not_first(self):
        """The array path uses get(), never first()."""
        sub = _make_sub(returns_list=True, results=["okta"])
        sub.get()
        assert sub._fake.get_calls == [{}]
        assert sub._fake.first_calls == []

    def test_parent_scoped_forwards_query_params(self):
        """path_has_id embeds parent id; required query identity still goes on GET."""
        sub = _make_sub(returns_list=True, results=[{"name": "rs-1"}])
        sub.parent_id_param = "computecluster_id"
        sub._exclude = set(SubEndpointResource._EXCLUDE_KEYS) | {"computecluster_id"}
        sub.params = {
            "vms": {},
            "computecluster_id": 3,
            "resource_name": "istiod",
            "resource_namespace": "istio-system",
        }
        assert sub.get() == [{"name": "rs-1"}]
        assert sub._fake.get_calls == [{"resource_name": "istiod", "resource_namespace": "istio-system"}]


class TestGetSingleObject:
    """returns_list=False keeps the legacy single-object behavior."""

    def test_collapses_to_first(self):
        """Non-list endpoints still return only the first element."""
        sub = _make_sub(returns_list=False, results=["okta", "azure"])
        assert sub.get() == "okta"

    def test_empty_returns_empty_dict(self):
        """An empty result is normalized to ``{}`` inside ``get()`` itself."""
        sub = _make_sub(returns_list=False, results=[])
        assert sub.get() == {}

    def test_collection_level_passes_search_params(self):
        """Without a parent id, search params are forwarded to the API call."""
        sub = _make_sub(returns_list=False, results=[{"a": 1}], path_has_id=False)
        sub.params = {"name": "foo", "vms": {}, "state": "present"}
        sub.get()
        assert sub._fake.first_calls == [{"name": "foo"}]

    def test_parent_scoped_read_update_omits_write_body_from_get(self):
        """READ+UPDATE compare-read must not send patch fields as query filters."""
        sub = _make_sub(
            returns_list=False,
            results=[{"eth_mtu": 9000}],
            path_has_id=True,
            supported=frozenset({CrudCapability.READ, CrudCapability.UPDATE}),
        )
        sub.params = {"eth_mtu": 9216, "vms": {}, "state": "present"}
        sub.get()
        assert sub._fake.first_calls == [{}]

    def test_applies_configured_response_normalizer(self):
        """Sub-endpoint manage reads honor the same normalizer as info reads."""
        sub = _make_sub(
            returns_list=False,
            results=[{"data": {"eth_mtu": 9000}}],
            overrides={"response_normalizer": lambda rows: [row["data"] for row in rows]},
        )
        assert sub.get() == {"eth_mtu": 9000}


class TestRunReadOnly:
    """_run_read_only emits a shape-correct result for both flavors."""

    def test_list_result_emitted_intact(self):
        sub = _make_sub(returns_list=True, results=["okta", "azure", "ping"])
        sub._run_read_only()
        kwargs = sub.module.exit_json.call_args.kwargs
        assert kwargs["changed"] is False
        assert kwargs[sub.module_result_key] == ["okta", "azure", "ping"]

    def test_empty_list_emitted_as_list(self):
        sub = _make_sub(returns_list=True, results=[])
        sub._run_read_only()
        kwargs = sub.module.exit_json.call_args.kwargs
        assert kwargs[sub.module_result_key] == []

    def test_empty_single_emitted_as_dict(self):
        sub = _make_sub(returns_list=False, results=[])
        sub._run_read_only()
        kwargs = sub.module.exit_json.call_args.kwargs
        assert kwargs[sub.module_result_key] == {}


class _FakeDeleteApi:
    """Stand-in API segment that records delete() calls (body + query)."""

    def __init__(self):
        self.delete_calls = []

    def delete(self, *, _query_params=None, **params):
        self.delete_calls.append({"body": params, "query": _query_params})
        return {}


def _make_delete_sub(
    delete_body_fields,
    params,
    path_has_id=False,
    parent_id_param="",
    check_mode=False,
):
    """Build a DELETE-capable SubEndpointResource with a fake delete api base."""
    fake = _FakeDeleteApi()

    class _S(SubEndpointResource):
        pass

    _S.parent_resource = "blobexpansions"
    _S.sub_path = "delete"
    _S.path_has_id = path_has_id
    _S.parent_id_param = parent_id_param
    _S.supported_operations = frozenset({CrudCapability.DELETE})
    _S.delete_body_fields = set(delete_body_fields)
    _S._api_base = property(lambda self: fake)  # type: ignore[assignment]

    sub = _S.__new__(_S)
    sub.module = MagicMock()
    sub.module.exit_json.side_effect = SystemExit
    sub.module.fail_json.side_effect = SystemExit
    sub.params = params
    sub.check_mode = check_mode
    exclude = set(SubEndpointResource._EXCLUDE_KEYS)
    if path_has_id and parent_id_param:
        exclude.add(parent_id_param)
    sub._exclude = exclude
    sub.overrides = {}
    sub.is_async = False
    sub._fake = fake
    return sub


class TestDeleteSendsBody:
    """DELETE sub-endpoints must send their declared body params (issue: blobexpansions)."""

    def test_body_params_are_sent(self):
        sub = _make_delete_sub(
            delete_body_fields={"database_name", "table_name", "source_column_name", "tenant_id"},
            params={
                "vms": {},
                "state": "absent",
                "database_name": "bucket1",
                "table_name": "topic1",
                "source_column_name": None,
                "tenant_id": None,
            },
        )
        try:
            sub._perform_delete()
        except SystemExit:
            pass
        assert len(sub._fake.delete_calls) == 1
        # Only non-None declared body params are sent; None values are dropped.
        assert sub._fake.delete_calls[0]["body"] == {"database_name": "bucket1", "table_name": "topic1"}

    def test_path_has_id_delete_sends_no_body(self):
        """A path-id delete with no body fields (e.g. tlscertificate_crl) sends an empty body."""
        sub = _make_delete_sub(
            delete_body_fields=set(),
            params={"vms": {}, "state": "absent", "tlscertificate_id": 7},
            path_has_id=True,
            parent_id_param="tlscertificate_id",
        )
        try:
            sub._perform_delete()
        except SystemExit:
            pass
        assert sub._fake.delete_calls == [{"body": {}, "query": None}]

    def test_check_mode_does_not_delete(self):
        sub = _make_delete_sub(
            delete_body_fields={"database_name", "table_name"},
            params={"vms": {}, "state": "absent", "database_name": "b", "table_name": "t"},
            check_mode=True,
        )
        try:
            sub._perform_delete()
        except SystemExit:
            pass
        assert sub._fake.delete_calls == []


class _FakeMultipartApi:
    """Stand-in API segment that records post_file() calls."""

    def __init__(self):
        self.post_file_calls = []

    def post_file(self, files, **fields):
        self.post_file_calls.append({"files": files, "fields": fields})
        return {"warnings": []}


def _make_action_sub(file_params, params, supported=frozenset({CrudCapability.CREATE}), check_mode=False):
    """Build a CREATE-action SubEndpointResource with a fake multipart api base."""
    fake = _FakeMultipartApi()

    class _S(SubEndpointResource):
        pass

    _S.parent_resource = "tlscertificates"
    _S.sub_path = "is_operation_healthy"
    _S.path_has_id = False
    _S.supported_operations = supported
    _S.file_params = set(file_params)
    _S._api_base = property(lambda self: fake)  # type: ignore[assignment]

    sub = _S.__new__(_S)
    sub.module = MagicMock()
    sub.module.exit_json.side_effect = SystemExit
    sub.module.fail_json.side_effect = SystemExit
    sub.params = params
    sub.check_mode = check_mode
    sub._exclude = set(SubEndpointResource._EXCLUDE_KEYS) | set(file_params)
    sub.overrides = {}
    sub._fake = fake
    return sub


class TestActionMultipartUpload:
    """POST multipart file-upload action sub-endpoints (e.g. is_operation_healthy)."""

    def test_posts_files_and_excludes_them_from_fields(self, tmp_path):
        ca = tmp_path / "ca.pem"
        ca.write_text("---CERT---")
        sub = _make_action_sub(
            file_params={"ca_certificate_file", "revocation_file"},
            params={
                "vms": {},
                "state": "present",
                "ca_certificate_file": str(ca),
                "revocation_file": None,
            },
        )
        try:
            sub._run_action()
        except SystemExit:
            pass
        assert len(sub._fake.post_file_calls) == 1
        call = sub._fake.post_file_calls[0]
        assert call["files"] == {"ca_certificate_file": str(ca)}
        # File params never leak into the form fields.
        assert "ca_certificate_file" not in call["fields"]
        assert "revocation_file" not in call["fields"]
        kwargs = sub.module.exit_json.call_args.kwargs
        assert kwargs["changed"] is True

    def test_check_mode_does_not_post(self, tmp_path):
        ca = tmp_path / "ca.pem"
        ca.write_text("---CERT---")
        sub = _make_action_sub(
            file_params={"ca_certificate_file", "revocation_file"},
            params={"vms": {}, "state": "present", "ca_certificate_file": str(ca), "revocation_file": None},
            check_mode=True,
        )
        try:
            sub._run_action()
        except SystemExit:
            pass
        assert sub._fake.post_file_calls == []
        kwargs = sub.module.exit_json.call_args.kwargs
        assert kwargs["changed"] is True


class _FakePostApi:
    """Stand-in API segment that records post() calls and returns a fixed body."""

    def __init__(self, response):
        self._response = response
        self.post_calls = []

    def post(self, **fields):
        self.post_calls.append(fields)
        return self._response


class TestActionResultBypassesResponseNormalizer:
    """Action POST responses are not GET list envelopes, so the response_normalizer
    (e.g. unwrap_list_envelope) must NOT touch them."""

    def _make_post_action_sub(self, response, overrides):
        fake = _FakePostApi(response)

        class _S(SubEndpointResource):
            pass

        _S.parent_resource = "quotagroups"
        _S.sub_path = "assign_quotas"
        _S.path_has_id = False
        _S.supported_operations = frozenset({CrudCapability.CREATE})
        _S.file_params = set()
        _S.is_async = False
        _S._api_base = property(lambda self: fake)  # type: ignore[assignment]

        sub = _S.__new__(_S)
        sub.module = MagicMock()
        sub.module.exit_json.side_effect = SystemExit
        sub.module.fail_json.side_effect = SystemExit
        sub.params = {"vms": {}, "state": "present", "quota_ids": [6]}
        sub.check_mode = False
        sub._exclude = set(SubEndpointResource._EXCLUDE_KEYS)
        sub.overrides = overrides
        sub._fake = fake
        return sub

    def test_async_task_envelope_returned_raw(self):
        """An ``{'async_task': {...}}`` 200 body survives even with a normalizer set."""
        from plugins.module_utils.vast.client import unwrap_list_envelope

        body = {"async_task": {"id": 19, "state": "RUNNING"}}
        sub = self._make_post_action_sub(
            response=body,
            overrides={"response_normalizer": unwrap_list_envelope},
        )
        try:
            sub._run_action()
        except SystemExit:
            pass
        kwargs = sub.module.exit_json.call_args.kwargs
        assert kwargs["result"] == body
        sub.module.fail_json.assert_not_called()

    def test_warnings_envelope_returned_raw(self):
        """A ``{'warnings': [...]}`` body (e.g. cert expiring) is not unwrapped."""
        from plugins.module_utils.vast.client import unwrap_list_envelope

        body = {"warnings": ["The certificate file will expire soon."]}
        sub = self._make_post_action_sub(
            response=body,
            overrides={"response_normalizer": unwrap_list_envelope},
        )
        try:
            sub._run_action()
        except SystemExit:
            pass
        kwargs = sub.module.exit_json.call_args.kwargs
        assert kwargs["result"] == body
        sub.module.fail_json.assert_not_called()

    def test_action_response_normalizer_unwraps_data_envelope(self):
        """A dedicated ``action_response_normalizer`` (e.g. network_settings) unwraps
        the ``{data: {...}}`` action body so ``result`` exposes top-level keys."""
        from plugins.module_utils.vast.network_settings import (
            network_settings_response_normalizer,
        )

        body = {"data": {"hosts": [{"id": 1}], "ntp": ["10.0.0.1"]}}
        sub = self._make_post_action_sub(
            response=body,
            overrides={
                "action_response_normalizer": network_settings_response_normalizer,
            },
        )
        try:
            sub._run_action()
        except SystemExit:
            pass
        kwargs = sub.module.exit_json.call_args.kwargs
        assert kwargs["result"]["hosts"] == [{"id": 1}]
        assert kwargs["result"]["ntp"] == ["10.0.0.1"]
        assert "data" not in kwargs["result"]
        sub.module.fail_json.assert_not_called()

    def test_list_envelope_normalizer_ignored_for_action_when_action_key_absent(self):
        """With only the read ``response_normalizer`` set, a ``{data: {...}}`` action
        body is returned raw — the read normalizer must not touch action results."""
        from plugins.module_utils.vast.network_settings import (
            network_settings_response_normalizer,
        )

        body = {"data": {"hosts": [{"id": 1}]}}
        sub = self._make_post_action_sub(
            response=body,
            overrides={"response_normalizer": network_settings_response_normalizer},
        )
        try:
            sub._run_action()
        except SystemExit:
            pass
        kwargs = sub.module.exit_json.call_args.kwargs
        assert kwargs["result"] == body
        sub.module.fail_json.assert_not_called()


class TestRunReadUpdateSetLikeIdempotency:
    """Order-insensitive list fields."""

    def _sub_with_current(self, current, supported_ops, set_like_lists):
        sub = _make_sub(
            returns_list=False,
            results=[current],
            path_has_id=False,
            supported=supported_ops,
            parent_resource="groups",
            overrides={"set_like_lists": set_like_lists},
        )
        # Real Ansible's exit_json raises SystemExit; mimic that so control
        # flow stops on the first exit_json call, matching production.
        sub.module.exit_json.side_effect = SystemExit
        return sub

    def test_s3_policies_ids_order_difference_is_not_a_change(self):
        """API returns [14, 15]; user sends [15, 14] — must be idempotent."""
        sub = self._sub_with_current(
            current={"gid": 1, "tenant_id": 53, "s3_policies_ids": [14, 15]},
            supported_ops=frozenset({CrudCapability.READ, CrudCapability.UPDATE}),
            set_like_lists={"s3_policies_ids"},
        )
        sub.params = {
            "gid": 1,
            "tenant_id": 53,
            "s3_policies_ids": [15, 14],
            "state": "present",
        }
        try:
            sub._run_read_update("present")
        except SystemExit:
            pass
        kwargs = sub.module.exit_json.call_args.kwargs
        assert kwargs["changed"] is False, "Set-like list reorder must be idempotent"

    def test_order_difference_is_a_change_when_not_set_like(self):
        """Sanity check: without set_like_lists, order still matters."""
        sub = self._sub_with_current(
            current={"gid": 1, "tenant_id": 53, "s3_policies_ids": [14, 15]},
            supported_ops=frozenset({CrudCapability.READ, CrudCapability.UPDATE}),
            set_like_lists=set(),
        )
        sub.params = {
            "gid": 1,
            "tenant_id": 53,
            "s3_policies_ids": [15, 14],
            "state": "present",
        }
        sub.check_mode = True
        try:
            sub._run_read_update("present")
        except SystemExit:
            pass
        kwargs = sub.module.exit_json.call_args.kwargs
        assert kwargs["changed"] is True

    def test_real_change_still_detected_with_set_like(self):
        """Adding a new id must still register as a change."""
        sub = self._sub_with_current(
            current={"gid": 1, "tenant_id": 53, "s3_policies_ids": [14, 15]},
            supported_ops=frozenset({CrudCapability.READ, CrudCapability.UPDATE}),
            set_like_lists={"s3_policies_ids"},
        )
        sub.params = {
            "gid": 1,
            "tenant_id": 53,
            "s3_policies_ids": [14, 15, 16],
            "state": "present",
        }
        sub.check_mode = True  # avoid needing update() plumbing
        try:
            sub._run_read_update("present")
        except SystemExit:
            pass
        kwargs = sub.module.exit_json.call_args.kwargs
        assert kwargs["changed"] is True

    def test_write_body_builder_receives_existing_state_without_second_get(self):
        """Partial writes are shaped from the state already read for comparison."""
        builder = MagicMock(return_value={"required": "echoed", "eth_mtu": 9216})
        sub = _make_sub(
            returns_list=False,
            results=[{"eth_mtu": 9000}],
            supported=frozenset({CrudCapability.READ, CrudCapability.UPDATE}),
            overrides={"write_body_builder": builder},
        )
        sub.params = {"eth_mtu": 9216, "state": "present"}
        sub.module.exit_json.side_effect = SystemExit
        sub.update = MagicMock(return_value={"eth_mtu": 9216})

        try:
            sub._run_read_update("present")
        except SystemExit:
            pass

        builder.assert_called_once_with({"eth_mtu": 9000}, {"eth_mtu": 9216})
        sub.update.assert_called_once_with({"required": "echoed", "eth_mtu": 9216})
        assert sub._fake.first_calls == [{}]


class TestActionWriteShaping:
    """Action endpoints may preview a write body built from a sibling resource."""

    def test_check_mode_preview_is_non_mutating_and_reports_unchanged(self):
        builder = MagicMock(return_value={"required": "echoed", "ntp": ["2.2.2.2"]})
        sub = _make_action_sub(file_params=set(), params={"ntp": ["2.2.2.2"]}, check_mode=True)
        sub.overrides = {
            "write_body_builder": builder,
            "write_source_sub_path": "network_settings",
            "action_reports_changed": False,
        }
        sub._read_write_source = MagicMock(return_value={"ntp": ["1.1.1.1"]})

        try:
            sub._run_action()
        except SystemExit:
            pass

        builder.assert_called_once_with({"ntp": ["1.1.1.1"]}, {"ntp": ["2.2.2.2"]})
        kwargs = sub.module.exit_json.call_args.kwargs
        assert kwargs == {
            "changed": False,
            "result": {"required": "echoed", "ntp": ["2.2.2.2"]},
        }

    def test_write_source_read_failure_reports_via_fail_json(self):
        """A failing sibling GET surfaces as fail_json, not a traceback."""
        sub = _make_action_sub(file_params=set(), params={"ntp": ["2.2.2.2"]})
        sub.overrides = {
            "write_body_builder": MagicMock(),
            "write_source_sub_path": "network_settings",
        }
        sub._read_write_source = MagicMock(side_effect=VastAPIError("Failed to read network_settings: boom"))

        try:
            sub._run_action()
        except SystemExit:
            pass

        sub.module.fail_json.assert_called_once_with(msg="Failed to read network_settings: boom")
        sub.module.exit_json.assert_not_called()


class TestBuildPayloadNullableBodyFields:
    """nullable_body_fields keep None in write payloads; search still drops None."""

    def _payload_sub(self, nullable=None):
        class _S(SubEndpointResource):
            parent_resource = "vms"
            sub_path = "set_ssl_ciphers"
            path_has_id = True
            supported_operations = frozenset({CrudCapability.UPDATE})
            parent_id_param = "vms_id"
            nullable_body_fields = set(nullable or ())

        sub = _S.__new__(_S)
        sub.module = MagicMock()
        sub.params = {
            "vms": {"host": "h"},
            "vms_id": 1,
            "ssl_ciphers": None,
            "other": None,
        }
        sub._exclude = set(SubEndpointResource._EXCLUDE_KEYS) | {"vms_id"}
        sub.overrides = {}
        return sub

    def test_nullable_none_kept_in_payload(self):
        sub = self._payload_sub(nullable={"ssl_ciphers"})
        assert sub._build_payload() == {"ssl_ciphers": None}

    def test_non_nullable_none_still_omitted(self):
        sub = self._payload_sub(nullable=set())
        assert sub._build_payload() == {}

    def test_search_params_drop_nullable_none(self):
        sub = self._payload_sub(nullable={"ssl_ciphers"})
        assert sub._build_search_params() == {}

    def test_non_null_value_still_included(self):
        sub = self._payload_sub(nullable={"ssl_ciphers"})
        sub.params["ssl_ciphers"] = "AES256+EECDH"
        assert sub._build_payload() == {"ssl_ciphers": "AES256+EECDH"}


_CREATE_READ_DELETE = frozenset({CrudCapability.CREATE, CrudCapability.READ, CrudCapability.DELETE})
_RULES_A = [{"allowed_origins": ["https://a"], "allowed_methods": ["GET"]}]
_RULES_B = [{"allowed_origins": ["https://b"], "allowed_methods": ["HEAD"]}]


class TestCreateReplacesReadCompare:
    """``create_replaces``: POST replaces the whole sub-resource, so read-compare first (view_s3cors_configuration)."""

    def _sub(self, current, params, overrides=None, check_mode=False):
        sub = _make_sub(
            returns_list=False,
            results=[current] if current else [],
            supported=_CREATE_READ_DELETE,
            parent_resource="views",
            overrides={"create_replaces": True, **(overrides or {})},
        )
        sub.parent_id_param = "view_id"
        sub._exclude.add("view_id")
        sub.params = {"vms": {}, "view_id": 7, **params}
        sub.check_mode = check_mode
        sub.client = MagicMock()
        sub.module.exit_json.side_effect = SystemExit
        sub.module.fail_json.side_effect = SystemExit
        sub.create = MagicMock(return_value={"cors_rules": params.get("cors_rules")})
        sub.delete = MagicMock(return_value={})
        return sub

    @staticmethod
    def _run(sub):
        try:
            sub.run()
        except SystemExit:
            pass
        return sub.module.exit_json.call_args.kwargs

    def test_present_matching_current_does_not_post(self):
        sub = self._sub({"cors_rules": _RULES_A}, {"state": "present", "cors_rules": _RULES_A})
        result = self._run(sub)
        assert result["changed"] is False
        sub.create.assert_not_called()

    def test_present_different_rules_posts_full_payload(self):
        sub = self._sub({"cors_rules": _RULES_A}, {"state": "present", "cors_rules": _RULES_B})
        result = self._run(sub)
        assert result["changed"] is True
        sub.create.assert_called_once_with({"cors_rules": _RULES_B})
        assert result["diff"]["before"] == {"cors_rules": _RULES_A}

    def test_present_without_current_posts(self):
        sub = self._sub({}, {"state": "present", "cors_rules": _RULES_A})
        result = self._run(sub)
        assert result["changed"] is True
        sub.create.assert_called_once_with({"cors_rules": _RULES_A})

    def test_check_mode_reports_change_without_posting(self):
        sub = self._sub({"cors_rules": _RULES_A}, {"state": "present", "cors_rules": _RULES_B}, check_mode=True)
        result = self._run(sub)
        assert result["changed"] is True
        sub.create.assert_not_called()

    def test_absent_with_nothing_configured_is_noop(self):
        sub = self._sub({}, {"state": "absent"})
        result = self._run(sub)
        assert result["changed"] is False
        sub.delete.assert_not_called()

    def test_absent_with_rules_deletes(self):
        sub = self._sub({"cors_rules": _RULES_A}, {"state": "absent"})
        result = self._run(sub)
        assert result["changed"] is True
        sub.delete.assert_called_once_with()

    @staticmethod
    def _drop_noise(state):
        """Toy compare_normalizer: strip a server-only key; no rules means unconfigured."""
        rules = [{k: v for k, v in rule.items() if k != "s3_id"} for rule in state.get("cors_rules") or []]
        return {"cors_rules": rules} if rules else {}

    def test_compare_normalizer_applied_to_current_and_desired(self):
        sub = self._sub(
            {"cors_rules": [dict(_RULES_A[0], s3_id="")]},
            {"state": "present", "cors_rules": _RULES_A},
            overrides={"compare_normalizer": self._drop_noise},
        )
        result = self._run(sub)
        assert result["changed"] is False
        sub.create.assert_not_called()

    def test_compare_normalizer_empty_current_makes_absent_a_noop(self):
        sub = self._sub({"cors_rules": []}, {"state": "absent"}, overrides={"compare_normalizer": self._drop_noise})
        result = self._run(sub)
        assert result["changed"] is False
        sub.delete.assert_not_called()

    def test_compare_normalizer_does_not_rewrite_sent_payload(self):
        aws = [{"AllowedOrigins": ["https://b"], "AllowedMethods": ["HEAD"]}]
        sub = self._sub(
            {"cors_rules": _RULES_A},
            {"state": "present", "aws_cors_rules": aws},
            overrides={"compare_normalizer": lambda state: {"cors_rules": state.get("cors_rules") or _RULES_B}},
        )
        result = self._run(sub)
        assert result["changed"] is True
        sub.create.assert_called_once_with({"aws_cors_rules": aws})

    def test_compare_normalizer_applied_to_diff_after_write(self):
        sub = self._sub(
            {"cors_rules": [dict(_RULES_A[0], s3_id="")]},
            {"state": "present", "cors_rules": _RULES_B},
            overrides={"compare_normalizer": self._drop_noise},
        )
        sub.create.return_value = {"cors_rules": [dict(_RULES_B[0], s3_id="")]}
        result = self._run(sub)
        assert result["diff"] == {"before": {"cors_rules": _RULES_A}, "after": {"cors_rules": _RULES_B}}

    def test_compare_normalizer_check_mode_diff_after_is_desired(self):
        aws = [{"AllowedOrigins": ["https://b"], "AllowedMethods": ["HEAD"]}]
        sub = self._sub(
            {"cors_rules": _RULES_A},
            {"state": "present", "aws_cors_rules": aws},
            check_mode=True,
            overrides={"compare_normalizer": lambda state: {"cors_rules": state.get("cors_rules") or _RULES_B}},
        )
        result = self._run(sub)
        assert result["diff"] == {"before": {"cors_rules": _RULES_A}, "after": {"cors_rules": _RULES_B}}

    def test_no_change_returns_raw_read_not_normalized(self):
        raw = {"cors_rules": [dict(_RULES_A[0], s3_id="")]}
        sub = self._sub(raw, {"state": "present", "cors_rules": _RULES_A}, overrides={"compare_normalizer": self._drop_noise})
        result = self._run(sub)
        assert result["changed"] is False
        assert result[sub.module_result_key] == raw

    def test_empty_rules_with_configured_rules_deletes(self):
        sub = self._sub(
            {"cors_rules": _RULES_A},
            {"state": "present", "cors_rules": []},
            overrides={"compare_normalizer": self._drop_noise},
        )
        result = self._run(sub)
        assert result["changed"] is True
        sub.delete.assert_called_once_with()
        sub.create.assert_not_called()

    def test_empty_rules_with_nothing_configured_is_noop(self):
        sub = self._sub(
            {"cors_rules": []},
            {"state": "present", "cors_rules": []},
            overrides={"compare_normalizer": self._drop_noise},
        )
        result = self._run(sub)
        assert result["changed"] is False
        sub.create.assert_not_called()
        sub.delete.assert_not_called()

    def test_absent_diff_reports_cleared_rules(self):
        sub = self._sub({"cors_rules": _RULES_A}, {"state": "absent"})
        result = self._run(sub)
        assert result["diff"] == {"before": {"cors_rules": _RULES_A}, "after": {}}

    def test_absent_delete_api_error_fails_module(self):
        sub = self._sub({"cors_rules": _RULES_A}, {"state": "absent"})
        sub.delete.side_effect = VastAPIError("Failed to delete configured_idps: 500")
        self._run_expecting_fail(sub)
        sub.module.fail_json.assert_called_once_with(msg="Failed to delete configured_idps: 500")

    def test_drift_does_not_consult_current_unreliable_hook(self):
        hook = MagicMock(return_value=False)
        sub = self._sub(
            {"cors_rules": _RULES_A},
            {"state": "present", "cors_rules": _RULES_B},
            overrides={"current_unreliable": hook},
        )
        self._run(sub)
        hook.assert_not_called()

    def test_current_unreliable_false_exits_unchanged(self):
        hook = MagicMock(return_value=False)
        sub = self._sub(
            {"cors_rules": _RULES_A},
            {"state": "present", "cors_rules": _RULES_A},
            overrides={"current_unreliable": hook},
        )
        result = self._run(sub)
        assert result["changed"] is False
        sub.create.assert_not_called()
        hook.assert_called_once_with(sub.client)

    def test_current_unreliable_in_sync_read_posts_with_empty_diff_before(self):
        hook = MagicMock(return_value=True)
        sub = self._sub(
            {"cors_rules": _RULES_A},
            {"state": "present", "cors_rules": _RULES_A},
            overrides={"current_unreliable": hook},
        )
        result = self._run(sub)
        assert result["changed"] is True
        assert result["diff"] == {"before": {}, "after": {"cors_rules": _RULES_A}}
        sub.create.assert_called_once_with({"cors_rules": _RULES_A})
        hook.assert_called_once_with(sub.client)

    def test_current_unreliable_check_mode_reports_empty_diff_before(self):
        hook = MagicMock(return_value=True)
        sub = self._sub(
            {"cors_rules": _RULES_A},
            {"state": "present", "cors_rules": _RULES_A},
            overrides={"current_unreliable": hook},
            check_mode=True,
        )
        result = self._run(sub)
        assert result["changed"] is True
        assert result["diff"] == {"before": {}, "after": {"cors_rules": _RULES_A}}
        sub.create.assert_not_called()

    def test_current_unreliable_empty_read_absent_exits_unchanged(self):
        hook = MagicMock(return_value=True)
        sub = self._sub({}, {"state": "absent"}, overrides={"current_unreliable": hook})
        result = self._run(sub)
        assert result["changed"] is False
        sub.delete.assert_not_called()
        hook.assert_not_called()

    def test_current_unreliable_hook_error_fails_module(self):
        hook = MagicMock(side_effect=VastAPIError("cluster read failed"))
        sub = self._sub(
            {"cors_rules": _RULES_A},
            {"state": "present", "cors_rules": _RULES_A},
            overrides={"current_unreliable": hook},
        )
        self._run_expecting_fail(sub)
        sub.module.fail_json.assert_called_once()
        msg = sub.module.fail_json.call_args.kwargs["msg"]
        assert "views/7/configured_idps" in msg
        assert "cluster read failed" in msg

    @staticmethod
    def _run_expecting_fail(sub):
        try:
            sub.run()
        except SystemExit:
            pass
        sub.module.exit_json.assert_not_called()

    def test_without_flag_create_stays_blind_action(self):
        """Opt-in only: other CREATE+READ+DELETE sub-endpoints keep action semantics."""
        sub = self._sub({"cors_rules": _RULES_A}, {"state": "present", "cors_rules": _RULES_A})
        sub.overrides = {}
        result = self._run(sub)
        assert result["changed"] is True
        sub.create.assert_called_once_with({"cors_rules": _RULES_A})


class TestAsyncWaitReportsChangedOnTimeout:
    """Wait timeout after accepted mutation must report changed=true."""

    def test_wait_timeout_fail_json_changed_true(self, monkeypatch):
        sub = _make_sub(False, [], supported=frozenset({CrudCapability.CREATE}))
        sub.is_async = True
        sub.params = {"wait": True, "wait_timeout": 1}
        sub.client = MagicMock()
        sub.client.wait_for_task.side_effect = VastAPIError("Task 57 timed out after 1s. Last state: RUNNING")
        monkeypatch.setattr(
            "plugins.module_utils.vast.sub_endpoint_resource.VastClient.extract_task_id",
            staticmethod(lambda response: 57),
        )
        sub.module.fail_json.side_effect = SystemExit

        try:
            sub._wait_for_task({"id": 57, "type": "async_task"})
        except SystemExit:
            pass

        sub.module.fail_json.assert_called_once()
        kwargs = sub.module.fail_json.call_args.kwargs
        assert kwargs.get("changed") is True
        assert "57" in kwargs.get("msg", "")


class TestOmitFalseQueryParams:
    """Boolean query params in omit_false_query_params are dropped when False, kept when True."""

    def test_sub_endpoint_drops_false_keeps_true(self):
        sub = _make_sub(
            False,
            [{"data": []}],
            path_has_id=False,
            parent_resource="monitors",
            overrides={"omit_false_query_params": {"format_data"}},
        )
        sub.params = {"object_type": "cluster", "format_data": False}
        assert sub._build_search_params() == {"object_type": "cluster"}

        sub.params = {"object_type": "cluster", "format_data": True}
        assert sub._build_search_params() == {"object_type": "cluster", "format_data": True}

    def test_info_resource_drops_false_keeps_true(self):
        from plugins.module_utils.vast.info_resource import SubEndpointInfoResource

        class _Info(SubEndpointInfoResource):
            parent_resource = "monitors"
            sub_path = "ad_hoc_query"
            path_has_id = False
            return_key = "monitor_ad_hoc_query"
            filter_fields = {"object_type", "format_data"}

        info = _Info.__new__(_Info)
        info.overrides = {"omit_false_query_params": {"format_data"}}
        info.params = {"object_type": "cluster", "format_data": False}
        assert info._collect_filters() == {"object_type": "cluster"}

        info.params = {"object_type": "cluster", "format_data": True}
        assert info._collect_filters() == {"object_type": "cluster", "format_data": True}

    def test_monitor_query_modules_wire_format_data(self):
        """Writable and ``_info`` modules both resolve these keys (module name / ``return_key``)."""
        from plugins.module_utils.vast.schema_overrides import OVERRIDES

        for key in ("monitor_query", "monitor_ad_hoc_query"):
            assert "format_data" in OVERRIDES[key]["omit_false_query_params"]


class TestMonitorReportsCompareNormalizer:
    """monitor_reports compares exported list and PATCH payload by Orion's GUID key."""

    def test_idempotent_when_reports_already_present(self):
        from plugins.module_utils.vast.schema_overrides import monitor_reports_compare_normalizer

        report = {"name": "r1", "object_type": "cluster", "prop_list": ["b", "a"], "monitor_type": None}
        current = monitor_reports_compare_normalizer([report])
        desired = monitor_reports_compare_normalizer(
            {"reports": [{"name": "r1", "object_type": "cluster", "prop_list": ["a", "b"]}]}
        )
        assert current == desired

    def test_names_filter_scopes_desired(self):
        from plugins.module_utils.vast.schema_overrides import monitor_reports_compare_normalizer

        r1 = {"name": "keep", "object_type": "cluster", "prop_list": ["m1"]}
        r2 = {"name": "skip", "object_type": "cnode", "prop_list": ["m2"]}
        desired = monitor_reports_compare_normalizer({"reports": [r1, r2], "names_filter": ["keep"]})
        assert len(desired) == 1

    def test_collection_read_update_omits_write_body_from_get(self):
        sub = _make_sub(
            True,
            [],
            path_has_id=False,
            supported=frozenset({CrudCapability.READ, CrudCapability.UPDATE}),
            parent_resource="monitors",
        )
        sub.params = {"reports": [{"name": "r1"}], "names_filter": ["r1"]}
        assert sub._get_search_params() == {}

    @staticmethod
    def _reports_sub(current, check_mode=False):
        from plugins.module_utils.vast.schema_overrides import monitor_reports_compare_normalizer

        sub = _make_sub(
            True,
            current,
            path_has_id=False,
            supported=frozenset({CrudCapability.READ, CrudCapability.UPDATE}),
            parent_resource="monitors",
            overrides={"compare_normalizer": monitor_reports_compare_normalizer, "write_merges": True},
        )
        sub.check_mode = check_mode
        sub.update = MagicMock(return_value={})
        return sub

    _R1 = {"name": "first", "object_type": "cluster", "prop_list": ["m1"]}
    _R2 = {"name": "second", "object_type": "cnode", "prop_list": ["m2"]}
    _K1 = "cluster|['m1']|None"
    _K2 = "cnode|['m2']|None"

    def test_read_update_skips_patch_when_second_report_matches(self):
        """returns_list lets compare_normalizer inspect all exported reports, not only [0]."""
        sub = self._reports_sub([self._R1, self._R2])
        sub.params = {"reports": [self._R2], "state": "present"}
        sub.run()
        sub.update.assert_not_called()
        kwargs = sub.module.exit_json.call_args.kwargs
        assert kwargs["changed"] is False
        assert kwargs[sub.module_result_key] == [self._R1, self._R2]

    def test_check_mode_diff_after_merges_into_before(self):
        sub = self._reports_sub([self._R1], check_mode=True)
        sub.params = {"reports": [self._R2], "state": "present"}
        sub.run()
        sub.update.assert_not_called()
        kwargs = sub.module.exit_json.call_args.kwargs
        assert kwargs["diff"] == {"before": {self._K1: True}, "after": {self._K1: True, self._K2: True}}
        assert kwargs[sub.module_result_key] == [self._R1]

    def test_unmatched_names_filter_on_empty_current_is_unchanged(self):
        """Empty desired after compare_normalizer must not PATCH when current is empty."""
        sub = self._reports_sub([])
        sub.params = {"reports": [self._R1], "names_filter": ["no-match"], "state": "present"}
        sub.run()
        sub.update.assert_not_called()
        kwargs = sub.module.exit_json.call_args.kwargs
        assert kwargs["changed"] is False
        assert kwargs[sub.module_result_key] == []

    def test_empty_patch_body_rereads_for_diff_and_result(self):
        """PATCH /monitors/reports/ returns no body; after/result come from a re-read."""
        sub = self._reports_sub([self._R1])
        sub.params = {"reports": [self._R2], "state": "present"}
        sub._fake._results = [self._R1]
        sub.update.side_effect = lambda payload: sub._fake._results.append(self._R2) or {}
        sub.run()
        sub.update.assert_called_once()
        kwargs = sub.module.exit_json.call_args.kwargs
        assert kwargs["changed"] is True
        assert kwargs["diff"]["after"] == {self._K1: True, self._K2: True}
        assert kwargs[sub.module_result_key] == [self._R1, self._R2]

    def test_write_body_normalizing_to_empty_is_not_reread(self):
        """Only a missing write body triggers the re-read; an empty normalized state is a real answer."""
        sub = self._reports_sub([self._R1])
        sub.params = {"reports": [self._R2], "state": "present"}
        sub.update.return_value = {"reports": []}
        sub.run()
        assert len(sub._fake.get_calls) == 1
        kwargs = sub.module.exit_json.call_args.kwargs
        assert kwargs["diff"]["after"] == {}

    def test_post_write_reread_failure_fails_with_changed_true(self):
        """If re-read fails after PATCH succeeded, fail_json must still report changed=True."""
        sub = self._reports_sub([self._R1])
        sub.params = {"reports": [self._R2], "state": "present"}
        calls = {"n": 0}

        def _get_then_fail(**params):
            calls["n"] += 1
            if calls["n"] == 1:
                return [self._R1]
            raise VastAPIError("GET failed after write")

        sub._fake.get = _get_then_fail
        sub.module.fail_json.side_effect = SystemExit
        try:
            sub.run()
        except SystemExit:
            pass
        sub.module.fail_json.assert_called_once()
        kwargs = sub.module.fail_json.call_args.kwargs
        assert kwargs["changed"] is True
        assert "re-read failed" in kwargs["msg"]


class TestCollectionReadUpdateIdentityParams:
    """nonlocal_group/user GETs forward whichever identity param the user set."""

    def test_gid_only_lookup_forwards_gid(self):
        sub = _make_sub(
            False,
            [{"gid": 1234}],
            path_has_id=False,
            supported=frozenset({CrudCapability.READ, CrudCapability.UPDATE}),
            parent_resource="groups",
        )
        sub.identity_params = ["tenant_id", "groupname", "gid", "sid", "vaid"]
        sub.params = {"vms": {}, "state": "present", "gid": 1234, "tenant_id": 1, "s3_policies_ids": [3]}
        sub.get()
        assert sub._fake.first_calls == [{"gid": 1234, "tenant_id": 1}]
