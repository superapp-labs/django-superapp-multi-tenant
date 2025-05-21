from django_multitenant.models import TenantModel
from django.db import models


class AppTenantModel(TenantModel):
    all_objects = models.Manager()

    class Meta:
        abstract = True
        default_manager_name = 'objects'

    @classmethod
    def get_tenants_for_user(cls, user):
        """
        Returns a list of tenants for the given user.
        """
        raise NotImplementedError(
            f"{cls.__name__} does not implement get_tenants_for_user method."
        )


class AppAwareTenantModel(TenantModel):
    all_objects = models.Manager()

    class Meta:
        abstract = True
        default_manager_name = 'objects'
