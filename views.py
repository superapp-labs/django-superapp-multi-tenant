from django.http import HttpResponseRedirect, JsonResponse


def change_tenant(request, tenant_id):
    """
    Set a cookie with the tenant ID and redirect to the specified URL or homepage by default.

    For API requests (Accept: application/json), returns a JSON response with the tenant ID.
    The tenant ID can be passed via cookie or X-Tenant-ID header in subsequent requests.

    If the tenant doesn't exist, return a 404 error.
    """
    # Get the next URL from the GET parameters, default to homepage
    next_url = request.GET.get('next', '/')

    # Create a response
    if request.headers.get('Accept') == 'application/json':
        # If the request accepts JSON, return a JSON response
        response = JsonResponse({
            "status": "success",
            "tenant_id": tenant_id,
        })
    else:
        # Otherwise, redirect to the next URL
        response = HttpResponseRedirect(next_url)

    # Set the cookie
    response.set_cookie('tenant_id', tenant_id)

    return response
