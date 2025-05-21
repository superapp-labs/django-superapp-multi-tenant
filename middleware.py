from django.http import Http404, HttpResponse
from django_multitenant.utils import set_current_tenant, unset_current_tenant

from superapp.apps.multi_tenant.utils import get_tenant_model


class TenantMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.cookie_name = 'tenant_id'
        self.header_name = 'X-Tenant-ID'

    def __call__(self, request):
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
        except tenant_model.DoesNotExist:
            tenant = None

        if not tenant:
            if request.user.is_superuser:
                # If the tenant_id is "ALL" and the user is a superuser, set the tenant to None
                # This allows access to all tenants
                return self.get_response(request)
            else:
                tenant = tenant_model.get_tenants_for_user(request.user).first()

        if not tenant:
            raise Http404(
                f"Tenant with ID {tenant_id} does not exist."
            )

        if not tenant_model.get_tenants_for_user(request.user).filter(id=tenant.id).exists():
            return HttpResponse('Unauthorized', status=401)

        set_current_tenant(tenant)

        response = self.get_response(request)

        """
        The following unsetting of the tenant is essential because of how webservers work
        Since the tenant is set as a thread local, the thread is not killed after the request is processed
        So after processing of the request, we need to ensure that the tenant is unset
        Especially required if you have public users accessing the site
   
        This is also essential if you have admin users not related to a tenant (not possible in actual citus env)
        """
        unset_current_tenant()

        return response
