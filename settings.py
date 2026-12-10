import logging

from django.conf import settings
from django.urls import reverse_lazy
from django.utils.translation import gettext_lazy as _
from django_multitenant.utils import get_current_tenant

from superapp.apps.multi_tenant.contexts import get_tenant_model

logger = logging.getLogger(__name__)


def extend_superapp_settings(main_settings):
    main_settings["INSTALLED_APPS"] = [
        "superapp.apps.multi_tenant",
    ] + main_settings["INSTALLED_APPS"]
    main_settings["MIDDLEWARE"] += [
        "superapp.apps.multi_tenant.middleware.TenantMiddleware",
    ]

    def get_tenant_dropdown(request):
        # The sign-in pages render the admin's context too. Anonymous visitors get no switcher, and the project's
        # get_tenants_for_user() is never asked about an AnonymousUser (many implementations only handle real users).
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return []
        # A failing hook must not break the page: the admin context is built in one piece, and the sign-in pages
        # fall back to an empty one (no colours, an invisible sign-in button) when any part of it raises.
        try:
            return build_tenant_dropdown(request)
        except Exception:
            logger.exception("Tenant switcher: get_tenants_for_user() failed; showing no tenant switcher")
            return []

    def build_tenant_dropdown(request):
        tenant_model = get_tenant_model()
        tenants = tenant_model.get_tenants_for_user(request.user).all()

        # Get the current path to use as the 'next' parameter
        current_path = request.get_full_path()

        # Build the dropdown items
        dropdown_items = []
        if request.user.is_superuser:
            dropdown_items.append(
                {
                    "icon": "diamond",
                    "title": _("All tenants"),
                    "link": reverse_lazy("change_tenant", kwargs={"tenant_id": "ALL"}) + f"?next={current_path}",
                }
            )
        for tenant in tenants:
            dropdown_items.append(
                {
                    "icon": "diamond",
                    "title": f"{tenant.name} (id: {tenant.id})" if request.user.is_superuser else tenant.name,
                    "link": reverse_lazy("change_tenant", kwargs={"tenant_id": tenant.id}) + f"?next={current_path}",
                }
            )

        # A switcher with a single entry has nothing to switch to; unfold hides the dropdown for an empty list.
        if len(dropdown_items) <= 1:
            return []
        return dropdown_items

    # setdefault: this app can load before admin-portal (which creates UNFOLD) or without it.
    unfold = main_settings.setdefault("UNFOLD", {})

    # The tenant switcher, unless the project configured its own site dropdown.
    unfold.setdefault("SITE_DROPDOWN", get_tenant_dropdown)

    # The header shows the current tenant. Without one it shows the header configured before this app (admin-portal
    # sets SITE_HEADER from SUPERAPP_SITE_NAME, or the project's own), so projects don't edit this file to replace
    # a hardcoded "SuperApp". The fallback is wrapped, not replaced: setting the header only when none exists would
    # drop the tenant name whenever admin-portal loads first.
    configured_site_header = unfold.get("SITE_HEADER")

    def get_site_header(request):
        # The middleware already loaded the tenant object; reading it back costs no query.
        tenant = get_current_tenant()
        if tenant is not None:
            return tenant.name
        fallback = configured_site_header or getattr(settings, "SUPERAPP_SITE_NAME", None) or _("SuperApp")
        return fallback(request) if callable(fallback) else fallback

    unfold["SITE_HEADER"] = get_site_header
