# Copyright: (c) 2026, VAST Data
# Apache License 2.0 (see LICENSE or https://www.apache.org/licenses/LICENSE-2.0)
# SPDX-License-Identifier: Apache-2.0
"""Canonicalize view S3 CORS rules so live reads and user input compare equal."""

from typing import Any, Dict

from .client import RESTFailure
from .errors import VastAPIError, VastError

AWS_TO_SNAKE = {
    "AllowedOrigins": "allowed_origins",
    "AllowedMethods": "allowed_methods",
    "AllowedHeaders": "allowed_headers",
    "ExposeHeaders": "expose_headers",
    "MaxAgeSeconds": "max_age_seconds",
}
# Server-assigned per-rule identifier, never accepted on write.
SERVER_ONLY_KEYS = ("s3_id",)


def _canonical_value(value: Any) -> Any:
    """Sort string lists so origin/method/header order does not look like drift."""
    if isinstance(value, list) and value and all(isinstance(item, str) for item in value):
        return sorted(value)
    return value


def canonical_rule(rule: Dict[str, Any]) -> Dict[str, Any]:
    """Drop server-only keys and unset optionals (VMS echoes them as ``[]`` / ``null``)."""
    return {
        AWS_TO_SNAKE.get(key, key): _canonical_value(value)
        for key, value in rule.items()
        if key not in SERVER_ONLY_KEYS and value not in (None, [], "")
    }


def s3cors_compare_normalizer(state: Dict[str, Any]) -> Dict[str, Any]:
    """Express a GET body or write payload as snake_case ``cors_rules``; no rules -> ``{}``."""
    rules = state.get("cors_rules") or state.get("aws_cors_rules")
    if not rules:
        return {}
    return {"cors_rules": [canonical_rule(rule) for rule in rules]}


def s3cors_current_unreliable(client: Any) -> bool:
    """With cluster-wide ``s3_allow_cors`` on, VMS reports the cluster default for views with no stored rules.

    The read is then indistinguishable from stored rules, and they are lost
    once the setting is turned off, so a matching read must not skip the write.
    Tenant admins get 403 on ``/clusters/``; with the flag unknown the read is
    treated as unreliable too, so they always rewrite matching rules.
    """
    try:
        return bool(client.cluster.get("s3_allow_cors"))
    except RESTFailure as e:
        if e.status != 403:
            raise VastAPIError(f"Failed to read cluster s3_allow_cors flag: {e}") from e
        return True
    except (VastError, IndexError) as e:
        raise VastAPIError(f"Failed to read cluster s3_allow_cors flag: {e}") from e
