from django.http import HttpResponse
from django_multitenant.utils import set_current_tenant, unset_current_tenant

from superapp.apps.multi_tenant.no_tenant import is_allowed_without_tenant, no_tenant_response
from superapp.apps.multi_tenant.utils import get_tenant_model


class TenantMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.cookie_name = "tenant_id"
        self.header_name = "X-Tenant-ID"

    def __call__(self, request):
        # The tenant lives in a thread local and worker threads serve many requests: start clean, and clear it again
        # on every way out, including exceptions raised by the view.
        unset_current_tenant()
        try:
            return self.process(request)
        finally:
            unset_current_tenant()

    def process(self, request):
        # Anonymous requests (the login page, public pages) run without a tenant. Resolving one for them asked
        # get_tenants_for_user() about an AnonymousUser and ended in a 404 or 500, so nobody could log in.
        if not request.user.is_authenticated:
            return self.get_response(request)

        # Try to get tenant_id from header first, then fall back to cookie
        tenant_id = request.headers.get(self.header_name) or request.COOKIES.get(self.cookie_name)

        tenant_model = get_tenant_model()
        tenant = None

        if tenant_id == "ALL" and request.user.is_superuser:
            # If the tenant_id is "ALL" and the user is a superuser, set the tenant to None
            # This allows access to all tenants
            return self.get_response(request)

        try:
            if tenant_id:
                tenant = tenant_model.objects.get(id=int(tenant_id))
        except (tenant_model.DoesNotExist, ValueError):
            tenant = None

        if not tenant:
            if request.user.is_superuser:
                # A superuser without a valid tenant uses the site without one and sees every tenant
                return self.get_response(request)
            else:
                tenant = tenant_model.get_tenants_for_user(request.user).first()

        if not tenant:
            # A signed-in user without any tenant: a page that says so and whom to ask, instead of a bare 404.
            # Signing out (and the other allowed pages) keeps working without a tenant.
            if is_allowed_without_tenant(request):
                return self.get_response(request)
            return no_tenant_response(request, tenant_model)

        if not tenant_model.get_tenants_for_user(request.user).filter(id=tenant.id).exists():
            return HttpResponse("Unauthorized", status=401)

        set_current_tenant(tenant)
        return self.get_response(request)
