"""
What a signed-in user without a tenant sees.

Superusers use the site without a tenant and see every tenant. Anyone else whose get_tenants_for_user() is empty used
to get a bare 404 on every page; they now get a 403 page in the admin's look that says what is missing and whom to
ask, with a way to sign out. API requests get the same as JSON.

Settings (optional):
    MULTI_TENANT_NO_TENANT_CONTACT: whom to ask, e.g. "the IT service desk (it@example.com)". Default: "an
        administrator of this site".
    MULTI_TENANT_NO_TENANT_ALLOWED_URL_NAMES: URL names such a user can still open (sign-out, language switch, ...).
"""

import logging

from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.template.loader import render_to_string
from django.urls import NoReverseMatch, Resolver404, resolve, reverse
from django.utils.translation import gettext as _

logger = logging.getLogger(__name__)

DEFAULT_ALLOWED_URL_NAMES = ("account_logout", "admin:logout", "change_tenant", "set_language")
LOGOUT_URL_NAMES = ("account_logout", "admin:logout")


def is_allowed_without_tenant(request):
    """Static and media files, and the pages a user without a tenant still needs (signing out first of all)."""
    for prefix in (getattr(settings, "STATIC_URL", None), getattr(settings, "MEDIA_URL", None)):
        if prefix and prefix.startswith("/") and prefix != "/" and request.path.startswith(prefix):
            return True
    try:
        match = resolve(request.path_info)
    except Resolver404:
        return False
    allowed = getattr(settings, "MULTI_TENANT_NO_TENANT_ALLOWED_URL_NAMES", DEFAULT_ALLOWED_URL_NAMES)
    return match.view_name in allowed


def wants_json(request):
    return (
        "application/json" in request.headers.get("Accept", "")
        or request.content_type == "application/json"
        or "X-Tenant-ID" in request.headers
    )


def logout_url():
    for name in LOGOUT_URL_NAMES:
        try:
            return reverse(name)
        except NoReverseMatch:
            continue
    return ""


def admin_context(request):
    """The admin site's unfold context (colours, site title), so the page looks like the admin."""
    try:
        try:
            from superapp.apps.admin_portal.sites import superapp_admin_site as site
        except ImportError:
            from django.contrib.admin import site
        return site.each_context(request)
    except Exception:
        logger.exception("No-tenant page: could not read the admin site's context")
        return {}


def no_tenant_response(request, tenant_model):
    tenant_label = str(tenant_model._meta.verbose_name)
    contact = getattr(settings, "MULTI_TENANT_NO_TENANT_CONTACT", "")
    message = _("Your account is not assigned to any %(tenant)s. Ask %(contact)s for access.") % {
        "tenant": tenant_label,
        "contact": contact or _("an administrator of this site"),
    }
    if wants_json(request):
        return JsonResponse({"error": "no_tenant", "detail": message}, status=403)

    context = {
        **admin_context(request),
        "tenant_label": tenant_label,
        "contact": contact,
        "logout_url": logout_url(),
    }
    try:
        content = render_to_string("multi_tenant/no_tenant.html", context, request=request)
    except Exception:
        logger.exception("No-tenant page: the template could not be rendered")
        return HttpResponse(message, status=403, content_type="text/plain; charset=utf-8")
    return HttpResponse(content, status=403)
