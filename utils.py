from django.apps import apps
from django.conf import settings


def get_tenant_model_name():
    """Get the tenant model from settings"""
    tenant_model_name = getattr(settings, "TENANT_MODEL", None)
    if not tenant_model_name:
        raise ValueError("TENANT_MODEL is not set in settings")
    return tenant_model_name


def get_tenant_model():
    """Get the tenant model from settings"""
    tenant_model_path = get_tenant_model_name()
    try:
        app_label, model_name = tenant_model_path.split(".")
        return apps.get_model(app_label, model_name)
    except (ValueError, LookupError):
        raise ValueError(
            f"Invalid TENANT_MODEL: {tenant_model_path}. Ensure it is in the format 'app_label.ModelName'."
        )
