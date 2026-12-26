# PaaS (`client.paas`)

<!-- این صفحه را `python -m codegen` می‌سازد؛ آن را ویرایش نکنید. -->

131 عملیات.

## `client.paas.account`

Account

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list_namespaces()` | `GET /public/v1/my-namespaces` | `paas_list_my_namespaces` | read-only, paginated | `Page[AccountNamespace]` | List my namespaces |
| `create_namespace(*, name, label, user_id)` | `POST /public/v1/namespaces` | `paas_create_a_namespace` |  | `Ack` | Create a namespace |
| `delete_namespace(namespace)` | `DELETE /public/v1/namespaces/{namespace}` | `paas_delete_a_namespace` | destructive | `Ack` | Delete a namespace |
| `list_api_keys()` | `GET /public/v1/developer-settings/api-keys` | `paas_list_api_keys` | read-only, paginated | `Page[Any]` | List API keys |
| `create_api_key(*, name, description=None, expires_at=None, is_active=None, permissions=None)` | `POST /public/v1/developer-settings/api-keys` | `paas_create_an_api_key` |  | `Ack` | Create an API key |
| `update_api_key(api_key_id, *, description=None, expires_at=None, is_active=None, permissions=None)` | `PUT /public/v1/developer-settings/api-keys/{apiKey_id}` | `paas_update_an_api_key` |  | `Ack` | Update an API key |
| `delete_api_key(api_key_id)` | `DELETE /public/v1/developer-settings/api-keys/{apiKey_id}` | `paas_delete_an_api_key` | destructive | `Ack` | Delete an API key |
| `get_user_settings()` | `GET /public/v1/user-setting` | `paas_get_user_settings` | read-only | `AccountUserSettings` | Get user settings |

## `client.paas.applications`

Applications

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `delete_via_put(id, *, reason=None, other_reason=None, namespace=None)` | `PUT /public/v2/applications/{id}` | `paas_put_delete_an_application` | destructive | `Ack` | Delete an application |
| `delete(id, *, reason=None, other_reason=None, namespace=None)` | `DELETE /public/v2/applications/{id}` | `paas_delete_an_application` | destructive | `Ack` | Delete an application |
| `generate_signed_upload_url(*, type=None)` | `POST /public/v1/generate-signed-url` | `paas_generate_a_signed_upload_url` |  | `Page[ApplicationGenerateSignedUploadUrlResult]` | Generate a signed upload URL |
| `check_name_availability(application)` | `POST /public/v1/applications/{application}/exists` | `paas_check_application_name_availability` |  | `ApplicationCheckNameAvailabilityResult` | Check application name availability |
| `list_delete_reasons()` | `GET /public/v1/applications/delete-reasons` | `paas_list_delete_reasons` | read-only, paginated | `Page[ApplicationDeleteReason]` | List delete reasons |
| `list_images(application_id, *, namespace=None)` | `GET /public/v1/applications/{application_id}/images` | `paas_list_application_images` | read-only, paginated | `Page[ApplicationImage]` | List application images |
| `update_parameters(application_id, *, parameters, domain=None, builder_region_id=None, expose=None, nodeport=None, …)` | `PUT /public/v1/applications/{application_id}/parameters` | `paas_update_application_parameters` |  | `Ack` | Update application parameters |
| `set_image_retention_limit(application, *, image_history_limit, namespace=None)` | `POST /public/v1/applications/{application}/image-retention-limit` | `paas_set_image_retention_limit` | destructive | `Ack` | Set image retention limit |
| `rollback_image(application, image_tag, *, namespace=None)` | `POST /public/v1/applications/{application}/images/{imageTag}/rollback` | `paas_roll_back_an_application_image` | destructive | `Ack` | Roll back an application image |
| `delete_image(application_id, image_tag, *, namespace=None)` | `DELETE /public/v1/applications/{application_id}/images/{imageTag}` | `paas_delete_an_application_image` | destructive | `Ack` | Delete an application image |
| `get_ai_response(application_id, *, namespace=None)` | `GET /public/v1/applications/{application_id}/ai-response` | `paas_get_the_ai_response` | read-only, paginated | `Page[Any]` | Get the AI response |
| `generate_ai_response(application, *, namespace=None)` | `PUT /public/v1/applications/{application}/generate-ai-response` | `paas_generate_an_ai_response` |  | `Ack` | Generate an AI response |
| `list_deployments(*, namespace=None)` | `GET /public/v1/deployment-configs` | `paas_list_deployments_in_the_namespace` | read-only, paginated | `Page[ApplicationDeployment]` | List deployments in the namespace |
| `get_source_code_info(application_service_kind, deployment_config, *, cluster_id=None, namespace=None)` | `GET /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/source-info` | `paas_get_source_code_info` | read-only | `ApplicationSourceCodeInfo` | Get source code info |
| `validate_file_path(application_service_kind, deployment_config, *, file_path, cluster_id=None, namespace=None)` | `POST /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/validate-file-path` | `paas_validate_a_file_path` |  | `Ack` | Validate a file path |
| `deploy_uploaded_file(application_service_kind, deployment_config, *, file_path, context_dir, cluster_id=None, namespace=None)` | `PUT /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/deploy` | `paas_deploy_an_uploaded_file` |  | `Ack` | Deploy an uploaded file |
| `get_template_config_details(application_service_kind, deployment_config, *, cluster_id=None, namespace=None)` | `GET /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/config-details` | `paas_get_template_config_details` | read-only, paginated | `Page[ApplicationTemplateConfigDetail]` | Get template config details |
| `change_image_tag(application_service_kind, deployment_config, *, tag, cluster_id=None, namespace=None)` | `PUT /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/change-tag` | `paas_change_the_image_tag` |  | `Ack` | Change the image tag |
| `change_replica_count(application_service_kind, deployment_config, count, *, cluster_id=None, namespace=None)` | `PUT /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/change-replicas/{count}` | `paas_change_replica_count` | billable | `Ack` | Change replica count |
| `generate_ci_cd_webhook(application_service_kind, deployment_config, *, branch, cluster_id=None, namespace=None)` | `PUT /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/generate-webhook` | `paas_generate_the_ci_cd_webhook` |  | `ApplicationGenerateCiCdWebhookResult` | Generate the CI/CD webhook |
| `remove_ci_cd_webhook(application_service_kind, deployment_config, *, cluster_id=None, namespace=None)` | `DELETE /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/remove-webhook` | `paas_remove_the_ci_cd_webhook` | destructive | `Ack` | Remove the CI/CD webhook |
| `get_ci_cd_webhook(application_service_kind, deployment_config, *, cluster_id=None, namespace=None)` | `GET /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/get-webhook` | `paas_get_the_ci_cd_webhook` | read-only | `ApplicationCiCdWebhook` | Get the CI/CD webhook |
| `delete_service(application_service_kind, deployment_config, *, cluster_id=None, namespace=None)` | `DELETE /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}` | `paas_delete_an_application_service` | destructive | `ApplicationDeleteServiceResult` | Delete an application service |
| `switch_source_to_git(application_service_kind, deployment_config, *, source_repository_url, source_repository_ref, template_slug, cluster_id=None, source_git_type=None, git_secret_name=None, parameters=None, …)` | `PUT /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/update-with-git` | `paas_switch_the_source_to_git` |  | `Ack` | Switch the source to Git |
| `switch_source_to_binary_file(application_service_kind, deployment_config, *, file_path, template_slug, cluster_id=None, parameters=None, domain=None, namespace=None)` | `PUT /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/update-with-binary` | `paas_switch_the_source_to_a_binary_file` |  | `Ack` | Switch the source to a binary file |
| `deploy_from_file_path(application_service_kind, deployment_config, *, file_path, deployment_config_info, cluster_id=None, namespace=None)` | `POST /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/deploy-from-file` | `paas_deploy_from_a_file_path` |  | `Ack` | Deploy from a file path |
| `check_readiness(application_service_kind, deployment_config, *, cluster_id=None, namespace=None)` | `GET /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/check-ready` | `paas_check_readiness` | read-only | `ApplicationCheckReadiness` | Check readiness |
| `sync_persistent_volumes(application_service_kind, deployment_config, *, cluster_id=None, pvc=None, namespace=None)` | `POST /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/persistent-volume-claim/sync` | `paas_sync_persistent_volumes` | destructive | `Ack` | Sync persistent volumes |
| `list_features(application_service_kind, deployment_config, *, cluster_id=None, namespace=None)` | `GET /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/features` | `paas_list_application_features` | read-only | `ApplicationFeatures` | List application features |
| `run_feature_action(application_service_kind, deployment_config, feature, action, *, cluster_id=None, namespace=None)` | `POST /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/features/{feature}/{action}` | `paas_run_a_feature_action` |  | `Ack` | Run a feature action |
| `list_pods(application_service_kind, deployment_config, *, cluster_id=None, namespace=None)` | `GET /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/pods` | `paas_list_pods` | read-only, paginated | `Page[ApplicationPod]` | List pods |
| `get_pod_logs(application_service_kind, deployment_config, pod, *, cluster_id=None, namespace=None)` | `GET /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/pods/{pod}/logs` | `paas_get_pod_logs` | read-only | `ApplicationPodLogs` | Get pod logs |
| `get_pod_metrics(application_service_kind, deployment_config, pod, *, period, types, cluster_id=None, namespace=None)` | `GET /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/pods/{pod}/monitoring` | `paas_pod_metrics` | read-only, paginated | `Page[ApplicationPodMetric]` | Pod metrics |
| `get_pod_metric_series(application_service_kind, deployment_config, pod, type, *, period, cluster_id=None, namespace=None)` | `GET /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/pods/{pod}/monitoring/{type}` | `paas_pod_metric_series` | read-only | `Page[ApplicationPodMetricSery]` | Pod metric series |
| `restart_pod(application_service_kind, deployment_config, pod, *, cluster_id=None, namespace=None)` | `PUT /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/pods/{pod}/restart` | `paas_restart_a_pod` |  | `Ack` | Restart a pod |
| `get_pod(application_service_kind, deployment_config, id, *, cluster_id=None, namespace=None)` | `GET /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/pods/{id}` | `paas_get_a_pod` | read-only | `ApplicationPod` | Get a pod |
| `list_events(application_service_kind, deployment_config, *, cluster_id=None, namespace=None)` | `GET /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/events` | `paas_list_events` | read-only, paginated | `Page[ApplicationEvent]` | List events |
| `list_builds(application_service_kind, deployment_config, *, cluster_id=None, namespace=None)` | `GET /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/builds` | `paas_list_builds` | read-only, paginated | `Page[Any]` | List builds |
| `redeploy_build(application_service_kind, deployment_config, build, *, cluster_id=None, namespace=None)` | `POST /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/builds/{build}/deploy` | `paas_redeploy_a_build` |  | `Ack` | Redeploy a build |
| `update_build_history_limit(application_service_kind, deployment_config, build_config, *, successful_builds_history_limit, cluster_id=None, namespace=None)` | `PUT /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/build-configs/{buildConfig}` | `paas_update_the_build_history_limit` |  | `Ack` | Update the build history limit |
| `list_deployment_names(application_service_kind, application_name, *, cluster_id=None, namespace=None)` | `GET /public/v1/application-services/{applicationServiceKind}/names-by-application/{applicationName}` | `paas_list_deployment_names_for_an_application` | read-only | `Page[Any]` | List deployment names for an application |
| `get_service_details(application_service_kind, *, cluster_id=None, namespace=None)` | `GET /public/v1/application-services/{applicationServiceKind}` | `paas_get_application_service_details` | read-only | `ApplicationServiceDetails` | Get application service details |
| `validate_source(*, name, validation_type, template_slug=None, source_repository_url=None, source_repository_ref=None, file_path=None, …)` | `PUT /public/v1/validate` | `paas_validate_an_application_source` |  | `ApplicationValidateSourceResult` | Validate an application source |
| `list()` | `GET /public/v2/all-application-services` | `paas_list_applications` | read-only, paginated | `Page[Application]` | List applications |
| `power_on(application_service_kind, deployment_config, *, cluster_id=None, namespace=None)` | `PUT /public/v2/application-services/{applicationServiceKind}/{deploymentConfig}/power-on` | `paas_power_on_an_application` |  | `Ack` | Power on an application |
| `power_off(application_service_kind, deployment_config, *, cluster_id=None, namespace=None)` | `PUT /public/v2/application-services/{applicationServiceKind}/{deploymentConfig}/power-off` | `paas_power_off_an_application` | destructive | `Ack` | Power off an application |
| `restart(application_service_kind, deployment_config, *, cluster_id=None, namespace=None)` | `PUT /public/v2/application-services/{applicationServiceKind}/{deploymentConfig}/restart` | `paas_restart_an_application` |  | `Ack` | Restart an application |
| `create(template, *, name, cluster_id, parameters, domain=None, expose=None, auto_backup=None, nodeport=None, …)` | `POST /public/v2/templates/{template}/applications` | `paas_create_an_application` | billable | `Application` | Create an application |
| `rate_ai_response(application, job_id, *, rate, message=None, namespace=None)` | `POST /public/v2/applications/{application}/ai-response/{jobId}` | `paas_rate_an_ai_response` |  | `Ack` | Rate an AI response |
| `update_source(application_id, *, type, cluster_id, parameters, file_path=None, source_repository_url=None, source_repository_ref=None, validation_type=None, …)` | `POST /public/v2/applications/{application_id}/images` | `paas_update_application_source` |  | `Ack` | Update application source |
| `get_parameters(application_id, *, namespace=None)` | `GET /public/v2/applications/{application_id}/parameters` | `paas_get_application_parameters` | read-only, paginated | `Page[Any]` | Get application parameters |
| `get_upgrade_template(application_id, *, namespace=None)` | `GET /public/v2/applications/{application_id}/upgrade-template` | `paas_get_the_upgrade_template` | read-only, paginated | `Page[Any]` | Get the upgrade template |
| `upgrade_template(application_id, *, application, upgrade_template, parameters, domain_value=None, env_file_name=None, namespace=None)` | `POST /public/v2/applications/{application_id}/upgrade-template` | `paas_upgrade_the_application_template` |  | `Ack` | Upgrade the application template |
| `list_services_for_template_upgrade(application, *, namespace=None)` | `GET /public/v2/applications/{application}/upgrade-template/application-services` | `paas_list_application_services_for_a_template_upgrade` | read-only, paginated | `Page[ApplicationServicesForTemplateUpgrade]` | List application services for a template upgrade |
| `change_resources(application_service_kind, deployment_config, *, cluster_id=None, cpu=None, ram=None, storage=None, …)` | `PUT /public/v2/application-services/{applicationServiceKind}/{deploymentConfig}` | `paas_change_resources_v2_supports_disks` | billable | `Ack` | Change resources (v2, supports disks) |

## `client.paas.backups`

Backups

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list(application_service_kind, deployment_config, *, cluster_id=None, namespace=None)` | `GET /public/v2/application-services/{applicationServiceKind}/{deploymentConfig}/backups` | `paas_list_backups` | read-only, paginated | `Page[Backup]` | List backups |
| `create(application_service_kind, deployment_config, *, cluster_id=None, namespace=None)` | `POST /public/v2/application-services/{applicationServiceKind}/{deploymentConfig}/backups` | `paas_create_a_backup` |  | `Ack` | Create a backup |
| `restore(application_service_kind, deployment_config, backup, *, cluster_id=None, namespace=None)` | `POST /public/v2/application-services/{applicationServiceKind}/{deploymentConfig}/backups/{backup}/restore` | `paas_restore_a_backup` | destructive | `Ack` | Restore a backup |
| `preview_restore(application_service_kind, deployment_config, backup, *, cluster_id=None, namespace=None)` | `GET /public/v2/application-services/{applicationServiceKind}/{deploymentConfig}/backups/{backup}/restore/confirm` | `paas_preview_a_restore` | read-only | `BackupPreviewRestore` | Preview a restore |
| `pause_or_resume_schedule(application_service_kind, deployment_config, *, paused, cluster_id=None, namespace=None)` | `POST /public/v2/application-services/{applicationServiceKind}/{deploymentConfig}/backups/toggle-schedule` | `paas_pause_or_resume_the_backup_schedule` |  | `BackupPauseOrResumeScheduleResult` | Pause or resume the backup schedule |
| `set_schedule_count(application_service_kind, deployment_config, *, count, cluster_id=None, namespace=None)` | `POST /public/v2/application-services/{applicationServiceKind}/{deploymentConfig}/backups/schedule-count` | `paas_set_the_backup_schedule_count` | destructive | `Ack` | Set the backup schedule count |
| `delete(application_service_kind, deployment_config, backup, *, cluster_id=None, namespace=None)` | `DELETE /public/v2/application-services/{applicationServiceKind}/{deploymentConfig}/backups/{backup}` | `paas_delete_a_backup` | destructive | `Ack` | Delete a backup |
| `list_available_buckets(application_service_kind, deployment_config, backup, *, cluster_id=None, namespace=None)` | `GET /public/v2/application-services/{applicationServiceKind}/{deploymentConfig}/backups/{backup}/available-buckets` | `paas_list_buckets_available_for_a_backup` | read-only, paginated | `Page[Any]` | List buckets available for a backup |
| `upload_to_cloud_storage(application_service_kind, deployment_config, backup, *, bucket_name, cluster_id=None, namespace=None)` | `POST /public/v2/application-services/{applicationServiceKind}/{deploymentConfig}/backups/{backup}/upload-to-cloud-storage` | `paas_upload_a_backup_to_cloud_storage` |  | `Ack` | Upload a backup to cloud storage |
| `prepare_download(application_service_kind, deployment_config, backup, *, cluster_id=None, namespace=None)` | `GET /public/v2/application-services/{applicationServiceKind}/{deploymentConfig}/backups/{backup}/download/confirm` | `paas_prepare_a_backup_download` | read-only | `BackupPrepareDownload` | Prepare a backup download |
| `download(application_service_kind, deployment_config, backup, *, cluster_id=None, namespace=None)` | `POST /public/v2/application-services/{applicationServiceKind}/{deploymentConfig}/backups/{backup}/download` | `paas_download_a_backup` |  | `Ack` | Download a backup |

## `client.paas.billing`

Billing

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `get_credit(*, application_name=None)` | `GET /public/v1/my-credit` | `paas_show_credit` | read-only | `BillingCredit` | Show credit |
| `get_credit_chart(*, start, end)` | `GET /public/v1/my-credit/chart` | `paas_show_the_credit_chart` | read-only | `BillingCreditChart` | Show the credit chart |
| `charge_wallet(*, event, payload)` | `POST /public/v1/my-credit/charge` | `paas_charge_the_wallet` | billable, deprecated | `Ack` | Charge the wallet |
| `list_usage_by_namespace(*, start=None, end=None)` | `GET /public/v1/usage-resources` | `paas_list_usage_by_namespace` | read-only, paginated | `Page[Any]` | List usage by namespace |
| `list_usage_by_deployment(namespace, *, start=None, end=None, status=None, application_name=None)` | `GET /public/v1/usage-resources/namespaces/{namespace}` | `paas_list_usage_by_deployment` | read-only | `Page[Any]` | List usage by deployment |
| `claim_gift(*, code)` | `POST /public/v1/gifts/claim` | `paas_claim_a_gift` |  | `Ack` | Claim a gift |

## `client.paas.catalog`

Catalog

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list_active_templates()` | `GET /public/v1/active-templates` | `paas_list_active_templates` | read-only, paginated | `Page[CatalogActiveTemplate]` | List active templates |
| `get_template(id)` | `GET /public/v1/templates/{id}` | `paas_get_a_template` | read-only | `CatalogTemplate` | Get a template |
| `list_active_clusters()` | `GET /public/v1/active-clusters` | `paas_list_active_clusters` | read-only, paginated | `Page[Any]` | List active clusters |
| `list_allowed_resource_values()` | `GET /public/v1/resources` | `paas_list_allowed_resource_values` | read-only | `CatalogAllowedResourceValues` | List allowed resource values |
| `list_plans()` | `GET /public/v1/plans` | `paas_list_plans` | read-only, paginated | `Page[Any]` | List plans |
| `list_plans_for_template(template_slug)` | `GET /public/v1/templates/{templateSlug}/plans` | `paas_list_plans_for_a_template` | read-only, paginated | `Page[Any]` | List plans for a template |
| `list_template_categories()` | `GET /public/v1/template-categories` | `paas_list_template_categories` | read-only, paginated | `Page[CatalogTemplateCategory]` | List template categories |
| `list_cost_plans_for_default_cluster()` | `GET /public/v1/cost-plans` | `paas_list_cost_plans_for_the_default_cluster` | read-only, paginated | `Page[Any]` | List cost plans for the default cluster |
| `list_cost_plans_for_cluster(cluster_id)` | `GET /public/v1/clusters/{cluster_id}/cost-plans` | `paas_list_cost_plans_for_a_cluster` | read-only, paginated | `Page[Any]` | List cost plans for a cluster |
| `list_zones()` | `GET /public/v1/zones` | `paas_list_zones_data_centers` | read-only, paginated | `Page[CatalogZone]` | List zones (data centers) |
| `get_template_total_cost(*, cluster_id=None)` | `GET /public/v1/templates-total-cost` | `paas_get_template_total_cost` | read-only, paginated | `Page[Any]` | Get template total cost |

## `client.paas.environment`

Environment

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `get_variables(application_service_kind, deployment_config, *, cluster_id=None, namespace=None)` | `GET /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/env` | `paas_get_environment_variables` | read-only, paginated | `Page[EnvironmentVariable]` | Get environment variables |
| `update_variables(application_service_kind, deployment_config, *, containers, cluster_id=None, namespace=None)` | `PUT /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/env` | `paas_update_environment_variables` |  | `Ack` | Update environment variables |
| `delete_config_map(*, name, project_id, namespace=None)` | `DELETE /public/v1/configmaps` | `paas_delete_a_config_map` | destructive | `Ack` | Delete a config map |
| `delete_secret(*, name, project_id, namespace=None)` | `DELETE /public/v1/secrets` | `paas_delete_a_secret` | destructive | `Ack` | Delete a secret |
| `parse_env_file(*, file_path, name, namespace=None)` | `POST /public/v1/configs/parser` | `paas_parse_an_env_file` |  | `Ack` | Parse an env file |
| `list_config_maps(*, namespace=None)` | `GET /public/v2/configmaps` | `paas_list_config_maps` | read-only, paginated | `Page[EnvironmentConfigMap]` | List config maps |
| `list_secrets(*, namespace=None)` | `GET /public/v2/secrets` | `paas_list_secrets` | read-only, paginated | `Page[EnvironmentSecret]` | List secrets |
| `list_configs_and_secrets(*, type=None, namespace=None)` | `GET /public/v2/configs` | `paas_list_configs_and_secrets` | read-only, paginated | `Page[EnvironmentConfigsAndSecret]` | List configs and secrets |
| `create_or_update_config_map(*, name, items=None, request_id=None, namespace=None)` | `PUT /public/v3/configmaps` | `paas_create_or_update_a_config_map` |  | `Ack` | Create or update a config map |
| `create_or_update_secret(*, name, items=None, request_id=None, namespace=None)` | `PUT /public/v3/secrets` | `paas_create_or_update_a_secret` |  | `Ack` | Create or update a secret |

## `client.paas.jobs`

Jobs

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list(*, application=None)` | `GET /public/v1/jobs` | `paas_list_jobs` | read-only, paginated | `Page[Job]` | List jobs |
| `get(job_id)` | `GET /public/v1/jobs/{jobId}` | `paas_get_a_job` | read-only | `Job` | Get a job |
| `get_logs(task_model)` | `GET /public/v1/jobs/{taskModel}/logs` | `paas_get_job_logs` | read-only, paginated | `Page[Any]` | Get job logs |

## `client.paas.networking`

Networking

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `check_whether_domain_exists(*, domain)` | `POST /public/v1/domains/exists` | `paas_check_whether_a_domain_exists` |  | `NetworkingCheckWhetherDomainExistsResult` | Check whether a domain exists |
| `list_domains_of_service(application_service_kind, deployment_config, service, *, cluster_id=None, namespace=None)` | `GET /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/routes/service/{service}` | `paas_list_domains_of_a_service` | read-only | `Page[NetworkingDomainsOfService]` | List domains of a service |
| `list_services(application_service_kind, deployment_config, *, cluster_id=None, namespace=None)` | `GET /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/services` | `paas_list_services` | read-only, paginated | `Page[NetworkingService]` | List services |
| `create_service(application_service_kind, deployment_config, *, name, type, ports, cluster_id=None, namespace=None)` | `POST /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/services` | `paas_create_a_service` |  | `NetworkingCreateServiceResult` | Create a service |
| `add_or_change_service_ports(application_service_kind, deployment_config, service, *, cluster_id=None, ports=None, namespace=None)` | `PUT /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/services/{service}/add-port` | `paas_add_or_change_service_ports` |  | `Ack` | Add or change service ports |
| `add_load_balancer_service(application_service_kind, deployment_config, service, *, cluster_id=None, namespace=None)` | `POST /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/services/{service}/add-load-balancer-type` | `paas_add_a_load_balancer_service` |  | `NetworkingAddLoadBalancerServiceResult` | Add a load balancer service |
| `delete_service(application_service_kind, deployment_config, id, *, cluster_id=None, namespace=None)` | `DELETE /public/v1/application-services/{applicationServiceKind}/{deploymentConfig}/services/{id}` | `paas_delete_a_service` | destructive | `Ack` | Delete a service |
| `add_domain_route(application_service_kind, deployment_config, *, domain, service, has_ssl, private_ssl, cluster_id=None, port=None, key_path=None, cert_path=None, …)` | `POST /public/v2/application-services/{applicationServiceKind}/{deploymentConfig}/routes` | `paas_add_a_domain_route` |  | `Ack` | Add a domain (route) |
| `update_domain_route(application_service_kind, deployment_config, id, *, domain, service, has_ssl, private_ssl, cluster_id=None, port=None, namespace=None)` | `PUT /public/v2/application-services/{applicationServiceKind}/{deploymentConfig}/routes/{id}` | `paas_update_a_domain_route` |  | `Ack` | Update a domain (route) |
| `delete_domain_route(application_service_kind, deployment_config, id, *, cluster_id=None, namespace=None)` | `DELETE /public/v2/application-services/{applicationServiceKind}/{deploymentConfig}/routes/{id}` | `paas_delete_a_domain` | destructive | `Ack` | Delete a domain |

## `client.paas.registries`

Registries

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `list(*, namespace=None)` | `GET /public/v1/registries` | `paas_list_registries` | read-only, paginated | `Page[Any]` | List registries |
| `create(*, host, project_id, name, username, password, namespace=None)` | `POST /public/v1/registries` | `paas_create_a_registry` |  | `Ack` | Create a registry |
| `get(name, *, project_id, namespace=None)` | `GET /public/v1/registries/{name}` | `paas_get_a_registry` | read-only | `Page[Any]` | Get a registry |
| `delete(name, *, project_id, namespace=None)` | `DELETE /public/v1/registries/{name}` | `paas_delete_a_registry` | destructive | `Ack` | Delete a registry |

## `client.paas.source_control`

Source control

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `start_github_redirect(*, namespace=None)` | `GET /public/v1/github/redirect` | `paas_start_the_github_redirect` | read-only | `SourceControlStartGithubRedirect` | Start the GitHub redirect |
| `complete_github_callback(*, code, namespace=None)` | `POST /public/v1/github/callback` | `paas_complete_the_github_callback` |  | `Ack` | Complete the GitHub callback |
| `list_github_repositories(*, namespace=None)` | `GET /public/v1/github/repositories` | `paas_list_github_repositories` | read-only, paginated | `Page[Any]` | List GitHub repositories |
| `disconnect_github()` | `DELETE /public/v1/github` | `paas_disconnect_github` | destructive | `Ack` | Disconnect GitHub |
| `list_github_branches()` | `GET /public/v1/github/branches` | `paas_list_github_branches` | read-only, paginated | `Page[Any]` | List GitHub branches |
| `list_private_git_accounts()` | `GET /public/v1/private-git-accounts` | `paas_list_private_git_accounts` | read-only, paginated | `Page[Any]` | List private Git accounts |
| `create_private_git_account(*, name, type, address, ssh_key=None, username=None, password=None)` | `POST /public/v1/private-git-accounts` | `paas_create_a_private_git_account` |  | `Ack` | Create a private Git account |
| `get_private_git_account(private_git_account)` | `GET /public/v1/private-git-accounts/{privateGitAccount}` | `paas_get_a_private_git_account` | read-only | `Page[Any]` | Get a private Git account |
| `update_private_git_account(private_git_account, *, type, ssh_key=None, username=None, password=None)` | `PUT /public/v1/private-git-accounts/{privateGitAccount}` | `paas_update_a_private_git_account` |  | `Ack` | Update a private Git account |
| `delete_private_git_account(private_git_account)` | `DELETE /public/v1/private-git-accounts/{privateGitAccount}` | `paas_delete_a_private_git_account` | destructive | `Ack` | Delete a private Git account |
| `list_private_git_branches(private_git_account)` | `GET /public/v1/private-git-accounts/{privateGitAccount}/branches` | `paas_list_private_git_branches` | read-only, paginated | `Page[Any]` | List private Git branches |
| `list_private_git_repositories(private_git_account)` | `GET /public/v1/private-git-accounts/{privateGitAccount}/repositories` | `paas_list_private_git_repositories` | read-only, paginated | `Page[Any]` | List private Git repositories |

## `client.paas.system`

System

| متد | HTTP | شناسهٔ عملیات | برچسب‌ها | خروجی | خلاصه |
|---|---|---|---|---|---|
| `healthcheck()` | `GET /public/v1/healthcheck` | `paas_show_healthcheck` | read-only | `SystemHealthcheck` | Show healthcheck |
