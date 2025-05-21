from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class MultiTenantConfig(AppConfig):
    name = 'superapp.apps.multi_tenant'
    verbose_name = _('Multi-Tenant')
    
    def ready(self):
        # Import signals to register them
        try:
            import superapp.apps.multi_tenant.signals  # noqa
        except ImportError:
            pass
