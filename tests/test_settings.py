from types import SimpleNamespace
from unittest import mock

from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory, SimpleTestCase, override_settings

from superapp.apps.multi_tenant.settings import extend_superapp_settings


def base_settings(**values):
    return {"INSTALLED_APPS": [], "MIDDLEWARE": [], **values}


class ExtendSettingsTests(SimpleTestCase):
    def test_works_before_or_without_admin_portal(self):
        # Without UNFOLD (admin-portal not loaded yet, or not installed) this raised KeyError: 'UNFOLD'.
        main_settings = base_settings()
        extend_superapp_settings(main_settings)
        self.assertTrue(callable(main_settings["UNFOLD"]["SITE_DROPDOWN"]))
        self.assertTrue(callable(main_settings["UNFOLD"]["SITE_HEADER"]))
        self.assertIn("superapp.apps.multi_tenant.middleware.TenantMiddleware", main_settings["MIDDLEWARE"])

    def test_keeps_a_site_dropdown_the_project_configured(self):
        project_dropdown = [{"title": "Docs", "link": "/docs/"}]
        main_settings = base_settings(UNFOLD={"SITE_DROPDOWN": project_dropdown})
        extend_superapp_settings(main_settings)
        self.assertIs(main_settings["UNFOLD"]["SITE_DROPDOWN"], project_dropdown)

    @override_settings(SUPERAPP_SITE_NAME="Configured Name")
    def test_header_shows_the_tenant_else_the_configured_header(self):
        request = RequestFactory().get("/")
        for configured, expected in (({"SITE_HEADER": "Project Header"}, "Project Header"), ({}, "Configured Name")):
            with self.subTest(configured=configured):
                main_settings = base_settings(UNFOLD=dict(configured))
                extend_superapp_settings(main_settings)
                header = main_settings["UNFOLD"]["SITE_HEADER"]
                with mock.patch("superapp.apps.multi_tenant.settings.get_current_tenant", return_value=None):
                    self.assertEqual(header(request), expected)
                tenant = SimpleNamespace(name="Tenant A")
                with mock.patch("superapp.apps.multi_tenant.settings.get_current_tenant", return_value=tenant):
                    self.assertEqual(header(request), "Tenant A")


class TenantDropdownTests(SimpleTestCase):
    def dropdown(self):
        main_settings = base_settings()
        extend_superapp_settings(main_settings)
        return main_settings["UNFOLD"]["SITE_DROPDOWN"]

    def request(self, user):
        request = RequestFactory().get("/admin/")
        request.user = user
        return request

    def test_anonymous_visitors_get_no_switcher_and_the_hook_is_not_called(self):
        # Projects whose get_tenants_for_user() only handles real users raised here on the sign-in pages, which then
        # rendered without the admin's colours and with an invisible sign-in button.
        tenant_model = mock.Mock()
        with mock.patch("superapp.apps.multi_tenant.settings.get_tenant_model", return_value=tenant_model):
            self.assertEqual(self.dropdown()(self.request(AnonymousUser())), [])
            self.assertEqual(self.dropdown()(RequestFactory().get("/accounts/login/")), [])
        tenant_model.get_tenants_for_user.assert_not_called()

    def test_a_failing_hook_hides_the_switcher_and_is_logged(self):
        tenant_model = mock.Mock()
        tenant_model.get_tenants_for_user.side_effect = AttributeError("'User' object has no attribute 'members'")
        user = SimpleNamespace(is_authenticated=True, is_superuser=False)
        with (
            mock.patch("superapp.apps.multi_tenant.settings.get_tenant_model", return_value=tenant_model),
            self.assertLogs("superapp.apps.multi_tenant.settings", level="ERROR") as logs,
        ):
            self.assertEqual(self.dropdown()(self.request(user)), [])
        self.assertIn("get_tenants_for_user() failed", logs.output[0])

    def test_signed_in_users_get_their_tenants(self):
        tenants = [SimpleNamespace(id=1, name="Tenant A"), SimpleNamespace(id=2, name="Tenant B")]
        tenant_model = mock.Mock()
        tenant_model.get_tenants_for_user.return_value.all.return_value = tenants
        user = SimpleNamespace(is_authenticated=True, is_superuser=False)
        with (
            mock.patch("superapp.apps.multi_tenant.settings.get_tenant_model", return_value=tenant_model),
            mock.patch("superapp.apps.multi_tenant.settings.reverse_lazy", side_effect=lambda name, kwargs: "/t/"),
        ):
            items = self.dropdown()(self.request(user))
        self.assertEqual([item["title"] for item in items], ["Tenant A", "Tenant B"])
        tenant_model.get_tenants_for_user.assert_called_once_with(user)
