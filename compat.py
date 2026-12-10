"""
Compatibility fixes for django-multitenant on current Django versions.

django-multitenant 4.1.1 (December 2023, the latest release) overrides ``Model._do_update()`` with Django 4.2's
argument list. Django 6.0 passes a new ``returning_fields`` argument, so every ``save()`` that updates an existing row
of a tenant model raised ``TypeError: TenantModelMixin._do_update() takes 7 positional arguments but 8 were given``.
Everything else the library overrides or patches (managers, foreign keys, delete collector, update batches,
many-to-many ``add``, the schema editor) still matches Django 6.0.

``apply()`` replaces the override with one that keeps the library's tenant filter and forwards any further arguments
to Django. It does nothing when the installed django-multitenant already accepts them, so a fixed release makes this
module a no-op.
"""

import inspect
import logging

from django.conf import settings

logger = logging.getLogger(__name__)


def _accepts_extra_arguments(function):
    parameters = inspect.signature(function).parameters.values()
    return any(parameter.kind is inspect.Parameter.VAR_POSITIONAL for parameter in parameters)


def apply():
    """Patch django-multitenant for the running Django version. Safe to call more than once."""
    from django_multitenant import utils
    from django_multitenant.exceptions import EmptyTenant
    from django_multitenant.mixins import TenantModelMixin

    if _accepts_extra_arguments(TenantModelMixin._do_update):
        return

    library_logger = logging.getLogger("django_multitenant.mixins")

    def _do_update(self, base_qs, using, pk_val, values, update_fields, forced_update, *args, **kwargs):
        # Same tenant filter as django-multitenant 4.1.1 (Citus needs the tenant column in the UPDATE).
        if utils.get_current_tenant():
            base_qs = base_qs.filter(**utils.get_tenant_filters(self.__class__))
        else:
            message = (
                f"Attempting to update {self._meta.model.__name__} instance {self} without a current tenant set. "
                "This may cause issues in a partitioned environment. "
                "Recommend calling set_current_tenant() before performing this operation."
            )
            if getattr(settings, "TENANT_STRICT_MODE", False):
                raise EmptyTenant(message)
            library_logger.warning(message)

        return super(TenantModelMixin, self)._do_update(
            base_qs, using, pk_val, values, update_fields, forced_update, *args, **kwargs
        )

    _do_update.__qualname__ = "TenantModelMixin._do_update"
    TenantModelMixin._do_update = _do_update
    logger.debug("Patched django_multitenant TenantModelMixin._do_update for this Django version")
