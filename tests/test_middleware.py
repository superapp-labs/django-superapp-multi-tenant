import json
from types import SimpleNamespace
from unittest import mock

from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase, override_settings
from django_multitenant.utils import get_current_tenant, set_current_tenant, unset_current_tenant

from superapp.apps.multi_tenant.middleware import TenantMiddleware


class FakeTenantModel:
    class DoesNotExist(Exception):
        pass

    tenants = {1: SimpleNamespace(id=1, pk=1, name="Tenant 1")}

    class objects:
        @staticmethod
        def get(id):
            try:
                return FakeTenantModel.tenants[id]
            except KeyError:
                raise FakeTenantModel.DoesNotExist from None

    @classmethod
    def get_tenants_for_user(cls, user):
        tenants = mock.MagicMock()
        tenants.first.return_value = cls.tenants[1]
        tenants.filter.return_value.exists.return_value = True
        return tenants


@mock.patch("superapp.apps.multi_tenant.middleware.get_tenant_model", return_value=FakeTenantModel)
class TenantMiddlewareTests(SimpleTestCase):
    def request(self, cookie=None, superuser=False, authenticated=True):
        request = RequestFactory().get("/admin/")
        if cookie is not None:
            request.COOKIES["tenant_id"] = cookie
        request.user = SimpleNamespace(is_superuser=superuser, is_authenticated=authenticated)
        return request

    def tearDown(self):
        unset_current_tenant()

    def test_sets_the_tenant_for_the_view_and_clears_it_afterwards(self, _):
        seen = []

        def view(request):
            seen.append(get_current_tenant())
            return HttpResponse()

        TenantMiddleware(view)(self.request(cookie="1"))
        self.assertEqual(seen[0].name, "Tenant 1")
        self.assertIsNone(get_current_tenant())

    def test_clears_the_tenant_when_the_view_raises(self, _):
        def view(request):
            raise RuntimeError("boom")

        with self.assertRaises(RuntimeError):
            TenantMiddleware(view)(self.request(cookie="1"))
        self.assertIsNone(get_current_tenant())

    def test_a_tenant_left_by_an_earlier_request_does_not_leak(self, _):
        set_current_tenant(FakeTenantModel.tenants[1])
        seen = []

        def view(request):
            seen.append(get_current_tenant())
            return HttpResponse()

        TenantMiddleware(view)(self.request(cookie="ALL", superuser=True))
        self.assertEqual(seen, [None])

    def test_a_malformed_cookie_falls_back_instead_of_failing(self, _):
        seen = []

        def view(request):
            seen.append(get_current_tenant())
            return HttpResponse()

        response = TenantMiddleware(view)(self.request(cookie="not-a-number"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(seen[0].name, "Tenant 1")

    def test_anonymous_requests_run_without_a_tenant(self, get_tenant_model):
        seen = []

        def view(request):
            seen.append(get_current_tenant())
            return HttpResponse()

        for cookie in (None, "1"):
            with self.subTest(cookie=cookie):
                response = TenantMiddleware(view)(self.request(cookie=cookie, authenticated=False))
                self.assertEqual(response.status_code, 200)
        self.assertEqual(seen, [None, None])


class NoTenantModel(FakeTenantModel):
    """A tenant model where the user has no tenant at all."""

    tenants = {}
    _meta = SimpleNamespace(verbose_name="organization")

    @classmethod
    def get_tenants_for_user(cls, user):
        tenants = mock.MagicMock()
        tenants.first.return_value = None
        return tenants


@mock.patch("superapp.apps.multi_tenant.middleware.get_tenant_model", return_value=NoTenantModel)
class UserWithoutTenantTests(SimpleTestCase):
    def request(self, path="/admin/", superuser=False, **headers):
        request = RequestFactory().get(path, **headers)
        request.user = SimpleNamespace(is_superuser=superuser, is_authenticated=True, is_staff=True)
        return request

    def run_view(self, request):
        seen = []

        def view(request):
            seen.append(get_current_tenant())
            return HttpResponse("page")

        return TenantMiddleware(view)(request), seen

    def test_a_superuser_uses_the_site_without_a_tenant(self, _):
        response, seen = self.run_view(self.request(superuser=True))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(seen, [None])

    def test_other_users_get_the_no_tenant_page_instead_of_a_404(self, _):
        with mock.patch("superapp.apps.multi_tenant.no_tenant.admin_context", return_value={}):
            response, seen = self.run_view(self.request())
        self.assertEqual(response.status_code, 403)
        self.assertEqual(seen, [])
        self.assertContains(response, "not assigned to any organization", status_code=403)
        self.assertContains(response, "Ask an administrator of this site", status_code=403)

    @override_settings(MULTI_TENANT_NO_TENANT_CONTACT="the IT service desk")
    def test_the_page_names_the_configured_contact(self, _):
        with mock.patch("superapp.apps.multi_tenant.no_tenant.admin_context", return_value={}):
            response, _seen = self.run_view(self.request())
        self.assertContains(response, "Ask the IT service desk", status_code=403)

    def test_api_requests_get_json(self, _):
        response, seen = self.run_view(self.request(HTTP_ACCEPT="application/json"))
        self.assertEqual(response.status_code, 403)
        self.assertEqual(json.loads(response.content)["error"], "no_tenant")
        self.assertEqual(seen, [])

    def test_signing_out_and_static_files_still_work(self, _):
        with mock.patch("superapp.apps.multi_tenant.no_tenant.resolve") as resolve:
            resolve.return_value = SimpleNamespace(view_name="account_logout")
            response, seen = self.run_view(self.request("/accounts/logout/"))
        self.assertEqual(response.status_code, 200)
        with override_settings(STATIC_URL="/static/"):
            response, _seen = self.run_view(self.request("/static/unfold/css/styles.css"))
        self.assertEqual(response.status_code, 200)
