"""Centralized timeout constants for async VAST operations.

Values sourced from Orion's battle-tested system_consts
(comet/cluster_config.py) to ensure Ansible modules use
realistic timeouts for real-cluster operations.
"""

# Task polling fallback when neither wait_timeout nor the VMS task timeout is known
DEFAULT_TASK_TIMEOUT = 300

# Without wait_timeout: how long to retry fetching a just-submitted task (VMS restart / HA failover)
TASK_DISCOVERY_TIMEOUT = 300

# Added to the VMS task timeout so VMS reports TIMEOUT (with its reason) before we give up
TASK_TIMEOUT_GRACE = 30

# CNode operations
CNODE_STATE_CHANGE_TIMEOUT = 600
CNODE_REPLACEMENT_TIMEOUT = 3600

# DNode operations
DNODE_STATE_CHANGE_TIMEOUT = 600
DNODE_REPLACEMENT_TIMEOUT = 3600
