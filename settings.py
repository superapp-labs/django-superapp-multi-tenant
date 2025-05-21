from django_multitenant.utils import get_current_tenant_value, unset_current_tenant, set_current_tenant

from superapp.apps.multi_tenant.contexts import get_tenant_model
from django.urls import reverse_lazy
from django.utils.translation import gettext_lazy as _

def extend_superapp_settings(main_settings):
    main_settings['INSTALLED_APPS'] = [
        'superapp.apps.multi_tenant',
    ] + main_settings['INSTALLED_APPS']
    main_settings['MIDDLEWARE'] += [
        'superapp.apps.multi_tenant.middleware.TenantMiddleware',
    ]

    def get_tenant_dropdown(request):
        tenant_model = get_tenant_model()
        tenants = tenant_model.get_tenants_for_user(request.user).all()

        # Get the current path to use as the 'next' parameter
        current_path = request.get_full_path()

        # Build the dropdown items
        dropdown_items = []
        if request.user.is_superuser:
            dropdown_items.append({
                "icon": "diamond",
                "title": _("All tenants"),
                "link": reverse_lazy("change_tenant", kwargs={"tenant_id": "ALL"}) + f"?next={current_path}",
            })
        for tenant in tenants:
            dropdown_items.append({
                "icon": "diamond",
                "title": f"{tenant.name} (id: {tenant.id})" if request.user.is_superuser else tenant.name,
                "link": reverse_lazy("change_tenant", kwargs={"tenant_id": tenant.id}) + f"?next={current_path}",
            })

        return dropdown_items
    main_settings['UNFOLD']['SITE_DROPDOWN'] = lambda request: get_tenant_dropdown(request)

    def get_current_tenant(request):
        tenant_model = get_tenant_model()
        tenant_id = get_current_tenant_value()
        if tenant_id == "ALL" and request.user.is_superuser:
            # If the tenant_id is "ALL" and the user is a superuser, set the tenant to None
            # This allows access to all tenants
            return _('All tenants')
        if tenant_id:
            tenant = tenant_model.objects.get(id=tenant_id)
            if tenant:
                # Return the tenant name
                return tenant.name
        return _('SuperApp')

    main_settings['UNFOLD']['SITE_HEADER'] = lambda request: get_current_tenant(request)
