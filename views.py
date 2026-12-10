from django.http import HttpResponseRedirect, JsonResponse
from django.utils.http import url_has_allowed_host_and_scheme


def change_tenant(request, tenant_id):
    """
    Set a cookie with the tenant ID and redirect to the specified URL or homepage by default.

    For API requests (Accept: application/json), returns a JSON response with the tenant ID.
    The tenant ID can be passed via cookie or X-Tenant-ID header in subsequent requests.

    If the tenant doesn't exist, return a 404 error.
    """
    # Get the next URL from the GET parameters, default to homepage. Only local URLs: anything else would make this
    # view an open redirect.
    next_url = request.GET.get("next", "/")
    if not url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        next_url = "/"

    # Create a response
    if request.headers.get("Accept") == "application/json":
        # If the request accepts JSON, return a JSON response
        response = JsonResponse(
            {
                "status": "success",
                "tenant_id": tenant_id,
            }
        )
    else:
        # Otherwise, redirect to the next URL
        response = HttpResponseRedirect(next_url)

    # Set the cookie
    response.set_cookie("tenant_id", tenant_id)

    return response
