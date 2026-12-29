# VAST Ansible Collection

Production-ready Ansible modules for VAST Data Management System (VMS). Automate VAST storage infrastructure with idempotent, declarative modules for views, policies, authentication, and networking.

[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](https://opensource.org/licenses/Apache-2.0)

## Installation

### From Ansible Galaxy (Recommended)

Install the latest version directly from Ansible Galaxy:

```bash
ansible-galaxy collection install vastdata.vms
```

To install a specific version:

```bash
ansible-galaxy collection install vastdata.vms:==2.4.0
```

To upgrade to the latest version:

```bash
ansible-galaxy collection install vastdata.vms --upgrade
```

### Using requirements.yml

Create a `requirements.yml` file:

```yaml
collections:
  - name: vastdata.vms
    version: ">=1.0.0"
```

Install the collection:

```bash
ansible-galaxy collection install -r requirements.yml
```

### From GitHub Releases

Download and install from a specific GitHub release:

```bash
# Replace 2.0.0 with the desired version
ansible-galaxy collection install https://github.com/vast-data/vast-ansible/releases/download/v2.4.0/vastdata-vms-2.4.0.tar.gz
```

### From Source

For development or testing from source:

```bash
git clone https://github.com/vast-data/vast-ansible.git
cd vast-ansible
ansible-galaxy collection build
ansible-galaxy collection install vastdata-vms-*.tar.gz
```

## Requirements

- **Python**: >= 3.9
- **Ansible**: ansible-core >= 2.15
- **requests**: Python HTTP library (typically already installed with ansible-core)

## Quick Start

### Authentication

The collection supports two authentication methods:

#### Token-based (VAST 5.3+)

```yaml
- hosts: localhost
  tasks:
    - name: Create a view
      vastdata.vms.views:
        vms:
          host: vast-vms.example.com
          token: "{{ vast_token }}"
        path: /prod/data
        state: present
```

#### Username and Password

```yaml
- hosts: localhost
  tasks:
    - name: Create a view
      vastdata.vms.views:
        vms:
          host: vast-vms.example.com
          username: admin
          password: "{{ vast_password }}"
        path: /prod/data
        state: present
```

## Supported Modules

This collection currently provides the following modules:

| Module | Description |
|--------|-------------|
| `vastdata.vms.views` | Create, update, or delete VAST View resources |
| `vastdata.vms.viewpolicies` | Create, update, or delete VAST ViewPolicy resources |
| `vastdata.vms.vippools` | Create, update, or delete VAST VIPPool resources |
| `vastdata.vms.vippool_allocate` | Manage vippool allocate |
| `vastdata.vms.quotas` | Create, update, or delete VAST Quota resources |
| `vastdata.vms.s3policies` | Create, update, or delete VAST S3Policy resources |
| `vastdata.vms.tenants` | Create, update, or delete VAST Tenant resources |
| `vastdata.vms.tenant_metric_labels` | Manage tenant metric labels |
| `vastdata.vms.tenant_metric_label_values` | Manage tenant metric label values |
| `vastdata.vms.tenant_metric_label_values_bulk` | Bulk read or replace all tenant metric label values |
| `vastdata.vms.groups` | Create, update, or delete VAST Group resources |
| `vastdata.vms.users` | Create, update, or delete VAST User resources |
| `vastdata.vms.ldaps` | Create, update, or delete VAST Ldap resources |
| `vastdata.vms.dns` | Create, update, or delete VAST DNS resources |
| `vastdata.vms.dns_allocate` | Manage dns allocate |
| `vastdata.vms.eventdefinitionconfigs` | Update VAST EventDefinitionConfig resources |
| `vastdata.vms.nonlocal_group` | Manage non-local group query data |
| `vastdata.vms.nonlocal_user` | Manage non-local user query data |
| `vastdata.vms.nativereplicationremotetargets` | Create, update, or delete VAST NativeReplicationRemoteTarget resources |
| `vastdata.vms.snapshots` | Create, update, or delete VAST Snapshot resources |
| `vastdata.vms.globalsnapstreams` | Create, update, or delete VAST GlobalSnapStream resources |
| `vastdata.vms.protectionpolicies` | Create, update, or delete VAST ProtectionPolicy resources |
| `vastdata.vms.protectedpaths` | Create, update, or delete VAST ProtectedPath resources |
| `vastdata.vms.protectedpath_streams` | Manage replication streams attached to a VAST ProtectedPath |
| `vastdata.vms.user_key` | Manage user access keys |
| `vastdata.vms.activedirectory` | Create, update, or delete VAST ActiveDirectory resources |
| `vastdata.vms.administrator_role` | Create, update, or delete VAST Role resources |
| `vastdata.vms.localproviders` | Create, update, or delete VAST LocalProvider resources |
| `vastdata.vms.s3lifecyclerules` | Create, update, or delete VAST S3LifeCycleRule resources |
| `vastdata.vms.managers` | Create, update, or delete VAST Manager resources |
| `vastdata.vms.manager_password` | Update manager password |
| `vastdata.vms.manager_authorized_status` | Query manager authorized status |
| `vastdata.vms.qospolicies` | Create, update, or delete VAST QOSPolicy resources |
| `vastdata.vms.apitokens` | Create, or update VAST ApiToken resources |
| `vastdata.vms.apitoken_revoke` | Manage apitoken revoke |
| `vastdata.vms.iamroles` | Create, update, or delete VAST IAMRole resources |
| `vastdata.vms.iam_role_credentials` | Query IAM role credentials |
| `vastdata.vms.iamrole_revoke_access_keys` | Manage iamrole revoke access keys |
| `vastdata.vms.realms` | Create, update, or delete VAST Realm resources |
| `vastdata.vms.callhomeconfigs` | Update VAST CallhomeConfig resources |
| `vastdata.vms.callhomeconfig_register_cluster` | Manage callhomeconfig register cluster |
| `vastdata.vms.callhomeconfig_send` | Manage callhomeconfig send |
| `vastdata.vms.vms` | Update VAST Vms resources |
| `vastdata.vms.vms_configured_idps` | Query VMS configured identity providers |
| `vastdata.vms.vms_saml_config` | Manage SAML configuration on VMS |
| `vastdata.vms.vms_login_banner` | Query VMS login banner |
| `vastdata.vms.vms_network_settings` | Manage vms network settings |
| `vastdata.vms.vms_network_settings_info` | Manage vms network settings |
| `vastdata.vms.vms_network_settings_summary` | Manage vms network settings summary |
| `vastdata.vms.vms_pwd_settings` | Manage vms pwd settings |
| `vastdata.vms.vms_set_certificate` | Manage vms set certificate |
| `vastdata.vms.vms_set_max_api_tokens` | Set maximum API tokens per user on VMS |
| `vastdata.vms.vms_reset_certificate` | Manage vms reset certificate |
| `vastdata.vms.vms_set_ssl_ciphers` | Manage vms set ssl ciphers |
| `vastdata.vms.vms_toggle_maintenance_mode` | Manage vms toggle maintenance mode |
| `vastdata.vms.vms_reset_ssl_ciphers` | Manage vms reset ssl ciphers |
| `vastdata.vms.vms_set_ssl_port` | Manage vms set ssl port |
| `vastdata.vms.vms_set_client_certificate` | Manage vms set client certificate |
| `vastdata.vms.vms_remove_client_certificate` | Manage vms remove client certificate |
| `vastdata.vms.nonlocal_user_key` | Manage non-local user access keys |
| `vastdata.vms.nis` | Create, update, or delete VAST NIS resources |
| `vastdata.vms.nis_set_posix_primary` | Manage nis set posix primary |
| `vastdata.vms.oidcs` | Create, update, or delete VAST OIDC resources |
| `vastdata.vms.userquotas` | Create, update, or delete VAST UserQuota resources |
| `vastdata.vms.webhooks` | Create, update, or delete VAST Webhook resources |
| `vastdata.vms.kerberos` | Create, update, or delete VAST Kerberos resources |
| `vastdata.vms.kerberos_keytab` | Generate or upload a Kerberos keytab |
| `vastdata.vms.issue_pre_install_validations` | Manage issue pre install validations |
| `vastdata.vms.permissions_info` | List VAST Permission resources |
| `vastdata.vms.views_info` | List VAST View resources |
| `vastdata.vms.viewpolicies_info` | List VAST ViewPolicy resources |
| `vastdata.vms.view_s3cors_configuration` | Manage per-view S3 CORS rules |
| `vastdata.vms.view_s3cors_configuration_info` | Read per-view S3 CORS rules |
| `vastdata.vms.vippools_info` | List VAST VIPPool resources |
| `vastdata.vms.quotas_info` | List VAST Quota resources |
| `vastdata.vms.s3policies_info` | List VAST S3Policy resources |
| `vastdata.vms.tenants_info` | List VAST Tenant resources |
| `vastdata.vms.tenant_metric_labels_info` | Manage tenant metric labels |
| `vastdata.vms.tenant_metric_label_values_info` | Manage tenant metric label values |
| `vastdata.vms.groups_info` | List VAST Group resources |
| `vastdata.vms.users_info` | List VAST User resources |
| `vastdata.vms.ldaps_info` | List VAST Ldap resources |
| `vastdata.vms.dns_info` | List VAST DNS resources |
| `vastdata.vms.eventdefinitionconfigs_info` | List VAST EventDefinitionConfig resources |
| `vastdata.vms.nativereplicationremotetargets_info` | List VAST NativeReplicationRemoteTarget resources |
| `vastdata.vms.snapshots_info` | List VAST Snapshot resources |
| `vastdata.vms.globalsnapstreams_info` | List VAST GlobalSnapStream resources |
| `vastdata.vms.protectionpolicies_info` | List VAST ProtectionPolicy resources |
| `vastdata.vms.protectedpaths_info` | List VAST ProtectedPath resources |
| `vastdata.vms.activedirectory_info` | List VAST ActiveDirectory resources |
| `vastdata.vms.administrator_role_info` | List VAST Role resources |
| `vastdata.vms.localproviders_info` | List VAST LocalProvider resources |
| `vastdata.vms.s3lifecyclerules_info` | List VAST S3LifeCycleRule resources |
| `vastdata.vms.managers_info` | List VAST Manager resources |
| `vastdata.vms.qospolicies_info` | List VAST QOSPolicy resources |
| `vastdata.vms.apitokens_info` | List VAST ApiToken resources |
| `vastdata.vms.iamroles_info` | List VAST IAMRole resources |
| `vastdata.vms.realms_info` | List VAST Realm resources |
| `vastdata.vms.callhomeconfigs_info` | List VAST CallhomeConfig resources |
| `vastdata.vms.vms_info` | List VAST Vms resources |
| `vastdata.vms.vms_pwd_settings_info` | Manage vms pwd settings |
| `vastdata.vms.nis_info` | List VAST NIS resources |
| `vastdata.vms.oidcs_info` | List VAST OIDC resources |
| `vastdata.vms.userquotas_info` | List VAST UserQuota resources |
| `vastdata.vms.webhooks_info` | List VAST Webhook resources |
| `vastdata.vms.kerberos_info` | List VAST Kerberos resources |
| `vastdata.vms.challengetokens_info` | List VAST ChallengeToken resources |
| `vastdata.vms.health_info` | List VAST Health resources |
| `vastdata.vms.issues_info` | List VAST Issue resources |
| `vastdata.vms.nonlocal_user_info` | Manage non-local user query data |
| `vastdata.vms.nonlocal_group_info` | Manage non-local group query data |
| `vastdata.vms.tlscertificates` | Create, update, or delete VAST TLSCertificate resources |
| `vastdata.vms.tlscertificates_info` | List VAST TLSCertificate resources |
| `vastdata.vms.tlscertificate_is_operation_healthy` | Manage tlscertificate is operation healthy |
| `vastdata.vms.tlscertificate_crl` | Manage tlscertificate crl |
| `vastdata.vms.quotagroups` | Create, update, or delete VAST QuotaGroup resources |
| `vastdata.vms.quotagroups_info` | List VAST QuotaGroup resources |
| `vastdata.vms.quotagroup_assign_quotas` | Manage quotagroup assign quotas |
| `vastdata.vms.quotagroup_refresh_user_quotas` | Manage quotagroup refresh user quotas |
| `vastdata.vms.quotagroup_reset_grace_period` | Manage quotagroup reset grace period |
| `vastdata.vms.supportbundlesqueue_move` | Manage supportbundlesqueue move |
| `vastdata.vms.supportbundlesqueue_info` | List VAST SupportBundle resources |
| `vastdata.vms.encryptiongroups_info` | List VAST EncryptionGroup resources |
| `vastdata.vms.blobexpansions` | Create VAST Blobexpansion resources |
| `vastdata.vms.blobexpansion_add_columns` | Manage blobexpansion add columns |
| `vastdata.vms.blobexpansion_delete` | Manage blobexpansion delete |
| `vastdata.vms.blobexpansion_drop_columns` | Manage blobexpansion drop columns |
| `vastdata.vms.blobexpansion_show` | Manage blobexpansion show |
| `vastdata.vms.blobexpansion_show_info` | Manage blobexpansion show |
| `vastdata.vms.computeclusters` | Create, update, or delete VAST ComputeClusterListItem resources |
| `vastdata.vms.computeclusters_info` | List VAST ComputeClusterListItem resources |
| `vastdata.vms.computecluster_dashboard` | Manage computecluster dashboard |
| `vastdata.vms.computecluster_dashboard_info` | Manage computecluster dashboard |
| `vastdata.vms.computecluster_deployment_detail` | Manage computecluster deployment detail |
| `vastdata.vms.computecluster_deployment_detail_info` | Manage computecluster deployment detail |
| `vastdata.vms.computecluster_deployments` | Manage computecluster deployments |
| `vastdata.vms.computecluster_deployments_info` | Manage computecluster deployments |
| `vastdata.vms.computecluster_events` | Manage computecluster events |
| `vastdata.vms.computecluster_events_info` | Manage computecluster events |
| `vastdata.vms.computecluster_metric_viewer_certificates` | Manage computecluster metric viewer certificates |
| `vastdata.vms.computecluster_namespaces` | Manage computecluster namespaces |
| `vastdata.vms.computecluster_namespaces_info` | Manage computecluster namespaces |
| `vastdata.vms.computecluster_nodes` | Manage computecluster nodes |
| `vastdata.vms.computecluster_nodes_info` | Manage computecluster nodes |
| `vastdata.vms.computecluster_pod_detail` | Manage computecluster pod detail |
| `vastdata.vms.computecluster_pod_detail_info` | Manage computecluster pod detail |
| `vastdata.vms.computecluster_pods` | Manage computecluster pods |
| `vastdata.vms.computecluster_pods_info` | Manage computecluster pods |
| `vastdata.vms.computecluster_reconcile_create` | Manage computecluster reconcile create |
| `vastdata.vms.computecluster_replica_sets` | Manage computecluster replica sets |
| `vastdata.vms.computecluster_replica_sets_info` | Manage computecluster replica sets |
| `vastdata.vms.computecluster_rotate_base_certificates` | Manage computecluster rotate base certificates |
| `vastdata.vms.computecluster_rotate_leaf_certificates` | Manage computecluster rotate leaf certificates |
| `vastdata.vms.computecluster_rotate_service_key` | Manage computecluster rotate service key |
| `vastdata.vms.computecluster_service_detail` | Manage computecluster service detail |
| `vastdata.vms.computecluster_service_detail_info` | Manage computecluster service detail |
| `vastdata.vms.computecluster_services` | Manage computecluster services |
| `vastdata.vms.computecluster_services_info` | Manage computecluster services |
| `vastdata.vms.computecluster_start` | Manage computecluster start |
| `vastdata.vms.computecluster_stop` | Manage computecluster stop |
| `vastdata.vms.computecluster_tenants` | List or look up compute cluster tenant associations |
| `vastdata.vms.computecluster_tenants_bulk` | Bulk add or remove compute cluster tenant associations |
| `vastdata.vms.computecluster_tenants_info` | List or look up compute cluster tenant associations |
| `vastdata.vms.eventdefinitions` | Update VAST EventDefinition resources |
| `vastdata.vms.eventdefinition_test` | Manage eventdefinition test |
| `vastdata.vms.eventdefinitions_info` | List VAST EventDefinition resources |
| `vastdata.vms.basicsettings_info` | List VAST BasicSettings resources |
| `vastdata.vms.envs_info` | List VAST Env resources |
| `vastdata.vms.versions_info` | List VAST Version resources |
| `vastdata.vms.vips_info` | List VAST VIP resources |
| `vastdata.vms.tenant_views_count` | Manage tenant views count |
| `vastdata.vms.tenant_views_count_info` | Manage tenant views count |
| `vastdata.vms.cluster_s3_true_ip_config` | Read the cluster S3 true client IP configuration |
| `vastdata.vms.cluster_s3_true_ip_config_info` | Read the cluster S3 true client IP configuration |
| `vastdata.vms.encryptedpaths_info` | List VAST EncryptedPath resources |
| `vastdata.vms.indestructibility_info` | List VAST Indestructibility resources |
| `vastdata.vms.config_info` | List VAST DynamicConfig resources |
| `vastdata.vms.capacity_info` | List VAST CapacityData resources |
| `vastdata.vms.monitors` | Create, update, or delete VAST Monitor resources |
| `vastdata.vms.monitors_info` | List VAST Monitor resources |
| `vastdata.vms.monitor_query` | Manage monitor query |
| `vastdata.vms.monitor_query_info` | Manage monitor query |
| `vastdata.vms.monitor_ad_hoc_query` | Manage monitor ad hoc query |
| `vastdata.vms.monitor_ad_hoc_query_info` | Manage monitor ad hoc query |
| `vastdata.vms.monitor_topn` | Manage monitor topn |
| `vastdata.vms.monitor_topn_info` | Manage monitor topn |
| `vastdata.vms.monitor_reports` | Manage monitor reports |
| `vastdata.vms.monitor_reports_info` | Manage monitor reports |
| `vastdata.vms.vastauditlog_columns` | List VAST Audit Log table columns |
| `vastdata.vms.vastauditlog_stats` | Read VAST Audit Log table stats |
| `vastdata.vms.vastauditlog_query_data` | Query VAST Audit Log rows |

## Supported Roles

This collection currently provides the following roles:

| Role | Description |
|------|-------------|
| `vastdata.vms.protectedpath` | Orchestrate VAST protected paths (VIP pools, replication peers, protection policies, protected paths, and replication/standby streams) |

### Module Documentation

View detailed module documentation:

```bash
ansible-doc vastdata.vms.views
ansible-doc vastdata.vms.quotas
ansible-doc vastdata.vms.ldaps
```

### Module Features

All modules support:
- ✅ **Idempotency** - Safe to run multiple times
- ✅ **Check Mode** - Preview changes with `--check`
- ✅ **Diff Mode** - See exact changes with `--diff`
- ✅ **Error Handling** - Clear, actionable error messages
- ✅ **Ansible Vault** - Secure credential management
- ✅ **Read-only `*_info` modules** - Discover and look up resources without making changes
- ✅ **`clear_fields`** - Explicitly reset optional fields back to their empty/null state (where supported)

### Shared Connection with `module_defaults`

Every module belongs to the `vastdata.vms.all` action group, so you can declare the `vms:` connection once for a whole play instead of repeating it on every task:

```yaml
- hosts: localhost
  module_defaults:
    group/vastdata.vms.all:
      vms:
        host: vast-vms.example.com
        token: "{{ vast_token }}"
  tasks:
    - name: List VIP pools
      vastdata.vms.vippools_info:
    - name: Create a view
      vastdata.vms.views:
        path: /prod/data
        state: present
```

## Testing

### Run Tests Locally

The collection includes comprehensive test suites:

```bash
# Sanity tests (code quality, documentation)
./test.sh sanity

# Unit tests (module structure validation)
./test.sh unit

# Build collection
./test.sh build
```

### Requirements for Testing

```bash
pip install ansible-core
```

## Compatibility

- **VAST Software**: 5.4.x and 5.5.x - a single collection auto-adapts to each cluster's VMS version (manage mixed-version fleets from one install)
- **Python**: 3.9+
- **Ansible**: ansible-core 2.15+

## Release Notes

See [CHANGELOG.md](CHANGELOG.md) for release history and version details.

## License

Apache License 2.0. See [LICENSE](LICENSE) for full details.

## About VAST Data

VAST Data is the data platform company for the AI era. Learn more at [vastdata.com](https://www.vastdata.com).

---

**Note**: This collection is independently developed and maintained. For VAST product documentation, visit [VAST Documentation](https://support.vastdata.com).
