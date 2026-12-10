from django.apps import apps
from django.conf import settings
from django.core.checks import Error, register

# What a project adds before the app works; the README's Configuration section has the full example.
TENANT_MODEL_HINT = (
    "Add a tenant model to one of the project's apps (not to multi_tenant itself) and point TENANT_MODEL at it:\n"
    "    # superapp/apps/<your_app>/models.py\n"
    "    from django.db import models\n"
    "    from superapp.apps.multi_tenant.models import AppTenantModel\n"
    "    class Organization(AppTenantModel):\n"
    "        name = models.CharField(max_length=255)\n"
    "        class TenantMeta:\n"
    '            tenant_field_name = "id"\n'
    "        @classmethod\n"
    "        def get_tenants_for_user(cls, user):\n"
    "            return cls.all_objects.all() if user.is_superuser else cls.all_objects.filter(...)\n"
    "    # superapp/apps/<your_app>/settings.py, in extend_superapp_settings(main_settings)\n"
    '    main_settings["TENANT_MODEL"] = "<your_app>.Organization"\n'
    "Then run `make makemigrations`. A project without tenants removes superapp/apps/multi_tenant instead."
)


@register()
def check_tenant_model(app_configs, **kwargs):
    """The app needs TENANT_MODEL: without it every request fails in the middleware and every save in the signal."""
    tenant_model = getattr(settings, "TENANT_MODEL", None)
    if not tenant_model:
        return [
            Error(
                "TENANT_MODEL is not set: the multi_tenant app needs a tenant model in one of the project's apps.",
                hint=TENANT_MODEL_HINT,
                id="multi_tenant.E001",
            )
        ]
    try:
        apps.get_model(tenant_model)
    except (ValueError, LookupError):
        return [
            Error(
                f"TENANT_MODEL refers to {tenant_model!r}, which is not an installed model.",
                hint='Use the format "<app_label>.<ModelName>" of an installed model based on AppTenantModel, e.g. '
                '"organizations.Organization".',
                id="multi_tenant.E002",
            )
        ]
    return []
