from django.conf import settings



def get_tenant_model():
    """Get the tenant model from settings"""
    tenant_model_path = getattr(settings, 'TENANT_MODEL', None)
    if not tenant_model_path:
        raise ValueError("TENANT_MODEL setting is not defined")

    from django.apps import apps
    app_label, model_name = tenant_model_path.split('.')
    return apps.get_model(app_label, model_name)

