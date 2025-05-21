from django.db.models.signals import pre_save
from django.dispatch import receiver
from django.db.models import ForeignKey
from django_multitenant.utils import get_current_tenant, get_tenant_column

from superapp.apps.multi_tenant.contexts import get_tenant_model
from superapp.apps.multi_tenant.models import AppAwareTenantModel


@receiver(pre_save)
def set_tenant_on_save(sender, instance, **kwargs):
    """
    Set the tenant on a model instance before saving

    This signal handler automatically:
    1. Sets the tenant field on tenant-aware models if it's not already set and there is a current tenant
    2. Sets the pk to tenant.pk for models extending TenantModel
    3. Sets the value of foreign key fields referencing tenant_model to tenant.pk
    """

    # Skip if the instance is the tenant model itself
    tenant_model = get_tenant_model()

    if not tenant_model:
        return

    # Get the current tenant
    tenant = get_current_tenant()
    if not tenant:
        return

    # Case 1: If model is tenant_model, set pk to tenant.pk
    if isinstance(instance, tenant_model) and instance.pk != tenant.pk:
        instance.pk = tenant.pk
        return

    # Case 2: Set tenant field on tenant-aware models
    if isinstance(instance, AppAwareTenantModel):
        tenant_field = get_tenant_column(instance)
        if getattr(instance, tenant_field, None) != tenant.pk:
            setattr(instance, 'pk', None)
            setattr(instance, tenant_field, tenant.pk)
            return

    # Case 3: Set foreign key fields referencing tenant_model to tenant.pk
    for field in sender._meta.fields:
        if isinstance(field, ForeignKey) and field.related_model == tenant_model:
            field_name = field.name
            # Only set if not already set
            if getattr(instance, field_name, None) != tenant:
                setattr(instance, 'pk', None)
                setattr(instance, field_name, tenant)

