from django.test import RequestFactory, SimpleTestCase

from superapp.apps.multi_tenant.views import change_tenant


class ChangeTenantViewTests(SimpleTestCase):
    def test_redirects_only_to_local_urls(self):
        factory = RequestFactory()
        for next_url, expected in (
            ("/admin/backups/", "/admin/backups/"),
            ("https://evil.example.com/", "/"),
            ("//evil.example.com/", "/"),
        ):
            with self.subTest(next_url=next_url):
                response = change_tenant(factory.get("/tenant/1/", {"next": next_url}), tenant_id=1)
                self.assertEqual(response.url, expected)
                self.assertEqual(response.cookies["tenant_id"].value, "1")
