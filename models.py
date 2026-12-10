from django.db import models
from django_multitenant.models import TenantModel

from superapp.apps.multi_tenant import compat

# Before any tenant model is saved: django-multitenant 4.1.1 breaks save() of existing rows on Django 6.0.
compat.apply()


class AppTenantModel(TenantModel):
    all_objects = models.Manager()

    class Meta:
        abstract = True
        default_manager_name = "objects"

    @classmethod
    def get_tenants_for_user(cls, user):
        """
        Returns a list of tenants for the given user.
        """
        raise NotImplementedError(f"{cls.__name__} does not implement get_tenants_for_user method.")


class AppAwareTenantModel(TenantModel):
    all_objects = models.Manager()

    class Meta:
        abstract = True
        default_manager_name = "objects"
