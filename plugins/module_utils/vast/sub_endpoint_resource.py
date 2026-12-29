"""Base class for sub-endpoint Ansible modules.

Provides common runtime logic for all sub-endpoint modules, eliminating
per-module boilerplate. Sub-endpoint modules become thin class declarations:

    class ManagerPassword(SubEndpointResource):
        parent_resource = "managers"
        sub_path = "password"
        path_has_id = False
        supported_operations = frozenset({CrudCapability.UPDATE})
"""

import re
from enum import Enum
from typing import Any, Dict, FrozenSet, List, Optional, Set

from ansible.module_utils.basic import AnsibleModule

from .client import VastClient, select_file_params
from .diff import has_changes
from .errors import VastAPIError, VastError
from .schema_overrides import get_overrides, has_overrides, is_omitted_query_value, normalize_list_response
from .version import VersionAwareMixin


class CrudCapability(str, Enum):
    """Supported CRUD operations for a resource or sub-endpoint."""

    CREATE = "create"  # POST
    READ = "read"  # GET
    UPDATE = "update"  # PATCH / PUT
    DELETE = "delete"  # DELETE


class SubEndpointResource(VersionAwareMixin):
    """Base class for sub-endpoint Ansible modules.

    Subclasses must define:
    - parent_resource: str       # e.g. "managers"
    - sub_path: str              # e.g. "password"
    - path_has_id: bool          # True if /parent/{id}/sub_path
    - supported_operations: FrozenSet[CrudCapability]

    Subclasses may override:
    - parent_id_param: str       # default: singular(parent_resource) + "_id"
    - is_async: bool             # default: False
    - related_sub_paths: list    # for action dispatch (e.g. encryption_group_control)
    - get(), create(), update(), delete() for custom behavior
    """

    parent_resource: str = NotImplemented
    sub_path: str = NotImplemented
    path_has_id: bool = True
    supported_operations: FrozenSet[CrudCapability] = frozenset()

    parent_id_param: str = ""
    is_async: bool = False
    related_sub_paths: List[str] = []
    identity_params: List[str] = []
    # Non-empty for keyed-collection sub-endpoints (see keyed_collection.py).
    collection_identity: List[str] = []
    returns_list: bool = False
    # Params sent in the JSON body on DELETE (Swagger DELETE request body). Empty
    # for path-id deletes whose identity is in the URL. Populated by the generator
    # from the DELETE operation's body schema.
    delete_body_fields: Set[str] = set()
    upload_param: str = ""
    # Multipart file-upload params (Swagger ``in: formData`` ``type: file``) for
    # POST actions with one or more files plus form fields (e.g.
    # tlscertificates/is_operation_healthy). Distinct from the single-field PUT
    # ``upload_param``. Values are local file paths, excluded from the JSON body.
    file_params: Set[str] = set()
    # Body fields emitted as JSON null when value is None (not omitted).
    # Distinct from BaseResource.nullable_fields / clear_fields.
    nullable_body_fields: Set[str] = set()

    # Framework params excluded from payloads
    _EXCLUDE_KEYS: Set[str] = {"vms", "state", "wait", "wait_timeout"}

    def __init__(self, module: AnsibleModule):
        self._init_vast_connection(module)

        # Prefer endpoint-specific overrides while preserving the historical
        # parent-resource fallback for all existing sub-endpoints.
        overrides_key = self.module_result_key if has_overrides(self.module_result_key) else self.parent_resource
        self.overrides: Dict[str, Any] = get_overrides(overrides_key, self.cluster_mm)

        # Build the set of keys to exclude from payloads
        self._exclude = set(self._EXCLUDE_KEYS)
        if self.path_has_id and self.parent_id_param:
            self._exclude.add(self.parent_id_param)
        if self.related_sub_paths:
            self._exclude.add("action")
        if self.upload_param:
            # The upload param is a local file path, not a JSON body field.
            self._exclude.add(self.upload_param)
        if self.file_params:
            # Multipart file params are local file paths, sent as file parts.
            self._exclude.update(self.file_params)

    def _version_entity(self) -> str:
        return f"'{self.parent_resource}/{self.sub_path}'"

    @property
    def _api_base(self) -> Any:
        """Build API accessor for this sub-endpoint."""
        api = self.client.api[self.parent_resource]
        if self.path_has_id:
            parent_id = self.params[self.parent_id_param]
            return api[parent_id][self.sub_path]
        return api[self.sub_path]

    def _api_for_action(self, action: str) -> Any:
        """Build API accessor for a specific action (for multi-action sub-endpoints)."""
        api = self.client.api[self.parent_resource]
        if self.path_has_id:
            parent_id = self.params[self.parent_id_param]
            return api[parent_id][action]
        return api[action]

    def _build_payload(self) -> Dict[str, Any]:
        """Build write payload from module params, excluding framework params.

        ``None`` values are omitted unless the key is in ``nullable_body_fields``,
        in which case they are emitted as JSON null.
        """
        payload: Dict[str, Any] = {}
        for key, value in self.params.items():
            if key in self._exclude:
                continue
            if value is None and key not in self.nullable_body_fields:
                continue
            payload[key] = value
        return payload

    def _build_search_params(self) -> Dict[str, Any]:
        """Build GET query params from non-framework module params.

        Used for collection-level GETs and for parent-scoped GETs that still
        require query identity (e.g. replica_sets resource_name/namespace).
        Parent id is excluded via ``_exclude`` when ``path_has_id``.
        """
        return {k: v for k, v in self._build_payload().items() if not is_omitted_query_value(self.overrides, k, v)}

    def _get_search_params(self) -> Dict[str, Any]:
        """Choose which module params become GET query filters.

        - READ-only modules always forward non-framework params (required query
          identity on parent-scoped GETs such as replica_sets/events).
        - Writable modules only forward ``identity_params`` (e.g. nonlocal_group
          ``gid``/``groupname``) — write-body fields must not leak into the
          compare read (e.g. ``monitors/reports`` ``reports``).
        """
        all_params = self._build_search_params()
        if self.supported_operations == frozenset({CrudCapability.READ}):
            return all_params
        if self.identity_params:
            return {k: v for k, v in all_params.items() if k in self.identity_params}
        return {}

    def get(self) -> Any:
        """Read current state of the sub-endpoint.

        Returns the full list for array-typed endpoints (``returns_list=True``,
        empty -> ``[]``); otherwise the first result, or ``{}`` when empty.
        Callers can therefore treat the return value uniformly without
        re-normalizing the empty case.

        Query params are selected by :meth:`_get_search_params` so READ-only
        parent-scoped endpoints keep required query identity while READ+UPDATE
        compare-reads do not send write-body fields as filters.
        """
        try:
            return self._read()
        except Exception as e:
            self.module.fail_json(msg=f"Failed to read {self.sub_path}: {str(e)}")

    def _read(self) -> Any:
        """Raw read behind :meth:`get`; raises instead of calling ``fail_json``."""
        search = self._get_search_params()
        if self.returns_list or self.overrides.get("response_normalizer"):
            results = normalize_list_response(self.overrides, self._api_base.get(**search) or [])
            if self.returns_list:
                return results
            return results[0] if results else {}
        return self._api_base.first(**search) or {}

    def _read_write_source(self, sub_path: str) -> Dict[str, Any]:
        """Read a sibling sub-endpoint used to construct an action body."""
        api = self.client.api[self.parent_resource]
        if self.path_has_id:
            api = api[self.params[self.parent_id_param]]
        try:
            return api[sub_path].first() or {}
        except VastError as e:
            raise VastAPIError(f"Failed to read {sub_path}: {e}") from e

    def _shape_write_payload(self, payload: Dict[str, Any], current: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Apply an optional endpoint-specific full-body builder."""
        builder = self.overrides.get("write_body_builder")
        if not builder:
            return payload
        if current is None:
            source = self.overrides.get("write_source_sub_path")
            if not source:
                raise VastAPIError(f"No write source configured for {self.sub_path}")
            current = self._read_write_source(source)
        return builder(current, payload)

    def create(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Create via POST."""
        try:
            result = self._api_base.post(**payload)
        except Exception as e:
            raise VastAPIError(f"Failed to create {self.sub_path}: {e}") from e
        if self.is_async:
            self._wait_for_task(result)
        return result or {}

    def update(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Update via PATCH."""
        try:
            result = self._api_base.patch(**payload)
        except Exception as e:
            raise VastAPIError(f"Failed to update {self.sub_path}: {e}") from e
        if self.is_async:
            self._wait_for_task(result)
        return result or {}

    def _build_delete_body(self) -> Dict[str, Any]:
        """Body params for a DELETE request (Swagger DELETE request body).

        Only params declared in ``delete_body_fields`` and set to a non-None
        value are sent, so multi-operation sub-endpoints never leak UPDATE/CREATE
        fields into the delete body. Empty for path-id deletes.
        """
        return {key: self.params[key] for key in self.delete_body_fields if self.params.get(key) is not None}

    def delete(self) -> Dict[str, Any]:
        """Delete the sub-endpoint resource."""
        try:
            result = self._api_base.delete(**self._build_delete_body())
        except Exception as e:
            raise VastAPIError(f"Failed to delete {self.sub_path}: {e}") from e
        if self.is_async:
            self._wait_for_task(result)
        return result or {}

    def trigger_action(self, action: str) -> Dict[str, Any]:
        """Trigger a named action (for multi-action sub-endpoints like encryption_group_control)."""
        try:
            result = self._api_for_action(action).post()
        except Exception as e:
            raise VastAPIError(f"Failed to {action}: {e}") from e
        if self.is_async:
            self._wait_for_task(result)
        return result or {}

    def run(self) -> None:
        """Main execution logic -- dispatches based on supported_operations."""
        caps = self.supported_operations
        state = self.params.get("state", "present")

        # Multi-action trigger (e.g. encryption_group_control)
        if self.related_sub_paths:
            self._run_action_trigger()
            return

        # Read-only sub-endpoint
        if caps == frozenset({CrudCapability.READ}):
            self._run_read_only()
            return

        # Read + Update (idempotent sub-resource); ``create_replaces`` endpoints
        # POST the full desired state, so they compare-then-write the same way.
        if CrudCapability.READ in caps and (
            CrudCapability.UPDATE in caps or (CrudCapability.CREATE in caps and self.overrides.get("create_replaces"))
        ):
            self._run_read_update(state)
            return

        # Action sub-endpoint (POST/PATCH/PUT, possibly with DELETE)
        if CrudCapability.DELETE in caps and state == "absent":
            self._perform_delete()
            return

        self._run_action()

    def _run_read_only(self) -> None:
        """Read-only query module."""
        self.module.exit_json(changed=False, **{self.module_result_key: self.get()})

    def _run_read_update(self, state: str) -> None:
        """Read, compare, then PATCH (or POST for ``create_replaces``) only on drift."""
        current = self.get()
        payload = self._build_payload()
        body = {k: v for k, v in payload.items() if k not in self.identity_params}
        compared = self._normalize_for_compare(current)
        desired = self._normalize_for_compare(body)

        if state == "absent" or self._is_clear_request(body, desired):
            self._clear_if_configured(current, compared)
            return
        if not payload:
            self._exit_unchanged(current)
            return
        if self.overrides.get("write_merges") and not desired:
            self._exit_unchanged(current)
            return
        if compared and not has_changes(compared, desired, self.overrides):
            if not self._current_unreliable():
                self._exit_unchanged(current)
                return
            compared = {}

        before = dict(compared) if compared else {}
        normalized = bool(self.overrides.get("compare_normalizer"))
        expected = {**before, **desired} if self.overrides.get("write_merges") else dict(desired)
        if self.check_mode:
            after = expected if normalized else {**before, **payload}
            result = list(current or []) if self.returns_list else after
        else:
            result = self._write_desired(payload, current)
            after = dict(self._normalize_for_compare(result))
            if normalized and not result:
                # Write returned no body (e.g. PATCH /monitors/reports/): re-read the stored state.
                try:
                    result = self._read()
                except VastError as e:
                    self.module.fail_json(
                        msg=f"Write succeeded for {self._entity_ref()} but re-read failed: {e}",
                        changed=True,
                    )
                after = dict(self._normalize_for_compare(result))
        self.module.exit_json(
            changed=True,
            diff={"before": before, "after": after},
            **{self.module_result_key: result},
        )

    def _normalize_for_compare(self, data: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        """Apply the optional ``compare_normalizer`` so reads and user input compare equal."""
        if not data:
            return {}
        normalizer = self.overrides.get("compare_normalizer")
        return normalizer(data) if normalizer else data

    def _is_clear_request(self, body: Dict[str, Any], desired: Dict[str, Any]) -> bool:
        """A non-empty body that normalizes to nothing (``cors_rules: []``) means "clear".

        A POST of it would never compare equal to the read, so it is served by
        DELETE instead when the sub-endpoint supports it.
        """
        return bool(body) and not desired and CrudCapability.DELETE in self.supported_operations

    def _current_unreliable(self) -> bool:
        """Whether a matching read cannot prove the desired state is stored.

        Wired via the ``current_unreliable`` schema override (for example
        ``view_s3cors_configuration`` under cluster-wide ``s3_allow_cors``).
        Called only when a matching read would otherwise skip the write.
        """
        hook = self.overrides.get("current_unreliable")
        if not hook:
            return False
        try:
            return bool(hook(self.client))
        except VastError as e:
            self.module.fail_json(msg=f"{self._entity_ref()}: {e}")
            return False

    def _clear_if_configured(self, current: Optional[Dict[str, Any]], compared: Optional[Dict[str, Any]]) -> None:
        """DELETE when something is configured; otherwise exit unchanged."""
        if not compared or CrudCapability.DELETE not in self.supported_operations:
            self._exit_unchanged(current)
            return
        if not self.check_mode:
            try:
                self.delete()
            except VastAPIError as e:
                self.module.fail_json(msg=str(e))
                return
        self.module.exit_json(
            changed=True,
            diff={"before": dict(compared), "after": {}},
            **{self.module_result_key: {}},
        )

    def _exit_unchanged(self, current: Optional[Dict[str, Any]]) -> None:
        self.module.exit_json(changed=False, **{self.module_result_key: current if current is not None else {}})

    def _write_desired(self, payload: Dict[str, Any], current: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        """PATCH when supported, else POST the full desired state (``create_replaces``)."""
        write = self.update if CrudCapability.UPDATE in self.supported_operations else self.create
        try:
            return write(self._shape_write_payload(payload, current))
        except VastAPIError as e:
            self.module.fail_json(msg=str(e))

    def _entity_ref(self) -> str:
        """Human-readable identifier used in error messages ('kerberos/42/keytab')."""
        if self.path_has_id and self.parent_id_param:
            parent_id = self.params.get(self.parent_id_param)
            if parent_id is not None:
                return f"{self.parent_resource}/{parent_id}/{self.sub_path}"
        return self.sub_path

    def upload(self, file_path: str) -> Dict[str, Any]:
        """Upload a file via multipart PUT (Swagger ``in: formData`` uploads).

        Wraps any failure (file I/O or transport/API) with the entity path
        + local file, mirroring ``create()``/``update()``/``delete()``.
        """
        entity = self._entity_ref()
        try:
            result = self._api_base.put_file(self.upload_param, file_path)
        except Exception as e:
            raise VastAPIError(f"Failed to upload {entity} from {file_path!r}: {e}") from e
        if self.is_async:
            self._wait_for_task(result)
        return result or {}

    def upload_multipart(self) -> Dict[str, Any]:
        """POST files + form fields as multipart/form-data.

        Params in ``file_params`` hold local file paths sent as file parts; the
        remaining (non-file) params are sent as form fields. The action-endpoint
        counterpart of ``BaseResource._collect_upload_files``.
        """
        files = select_file_params(self.file_params, self.params)
        fields = self._build_payload()
        entity = self._entity_ref()
        try:
            result = self._api_base.post_file(files, **fields)
        except Exception as e:
            raise VastAPIError(f"Failed to upload {entity}: {e}") from e
        if self.is_async:
            self._wait_for_task(result)
        return result or {}

    def _run_action(self) -> None:
        """Action sub-endpoint (POST/PATCH/PUT with body)."""
        is_upload = bool(self.upload_param and self.params.get(self.upload_param))
        upload_files = select_file_params(self.file_params, self.params)
        is_multipart = bool(upload_files)
        reports_changed = self.overrides.get("action_reports_changed", True)
        payload = self._build_payload()
        if not is_upload and not is_multipart:
            try:
                payload = self._shape_write_payload(payload)
            except VastAPIError as e:
                self.module.fail_json(msg=str(e))

        if self.check_mode:
            if is_upload:
                result: Any = {self.upload_param: self.params[self.upload_param]}
            elif is_multipart:
                result = upload_files
            else:
                result = payload
            self.module.exit_json(changed=reports_changed, result=result)

        try:
            if is_upload:
                result = self.upload(self.params[self.upload_param])
            elif is_multipart:
                result = self.upload_multipart()
            else:
                if CrudCapability.CREATE in self.supported_operations:
                    result = self.create(payload)
                elif CrudCapability.UPDATE in self.supported_operations:
                    result = self.update(payload)
                else:
                    result = self.create(payload)
        except VastAPIError as e:
            self.module.fail_json(msg=str(e))

        self.module.exit_json(
            changed=reports_changed,
            result=self._normalize_action_result(result),
        )

    def _normalize_action_result(self, result: Any) -> Any:
        """Apply an optional ``action_response_normalizer`` to a single action result.

        This is distinct from the read-path ``response_normalizer``: action
        endpoints return async_task/warnings dicts or a ``{data: {...}}`` envelope,
        never a ``{count, next, previous, results}`` list envelope, so they must not
        be run through ``unwrap_list_envelope``.
        """
        normalizer = self.overrides.get("action_response_normalizer")
        if result is None or not normalizer:
            return result or {}
        normalized = normalizer([result])
        return normalized[0] if normalized else {}

    def _perform_delete(self) -> None:
        """Delete action."""
        if not self.check_mode:
            try:
                self.delete()
            except VastAPIError as e:
                self.module.fail_json(msg=str(e))
        self.module.exit_json(changed=True, **{self.module_result_key: {}})

    def _run_action_trigger(self) -> None:
        """Multi-action trigger (e.g. encryption_group_control)."""
        action = self.params.get("action", self.sub_path)

        if self.check_mode:
            self.module.exit_json(changed=True, result={})

        try:
            result = self.trigger_action(action)
        except VastAPIError as e:
            self.module.fail_json(msg=str(e))

        self.module.exit_json(changed=True, result=result)

    @property
    def module_result_key(self) -> str:
        """Key name for the result in module output.

        Defaults to the module name (derived from class name).
        Subclasses can override for custom result keys.
        """
        # Convert CamelCase to snake_case
        name = type(self).__name__
        return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()

    def _wait_for_task(self, response: Any) -> None:
        """Wait for an async task to complete."""
        if not self.params.get("wait", True):
            return
        if response is None:
            return

        task_id = VastClient.extract_task_id(response)
        if task_id:
            try:
                self.client.wait_for_task(task_id, timeout=self.params.get("wait_timeout"))
            except VastError as e:
                # Mutation already accepted by VMS; wait failure is not "no change".
                self.module.fail_json(
                    msg=f"Async task {task_id} failed: {str(e)}",
                    changed=True,
                )
