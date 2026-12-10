from unittest import skipUnless

from django.apps import apps
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import NoReverseMatch, reverse

from superapp.apps.multi_tenant.no_tenant import logout_url

# The whole project as it runs: a real TENANT_MODEL and the admin portal's site (e.g. every component installed).
PROJECT_READY = bool(getattr(settings, "TENANT_MODEL", None)) and apps.is_installed("superapp.apps.admin_portal")


def make_user(email, **flags):
    user_model = get_user_model()
    fields = {user_model.USERNAME_FIELD: email}
    if user_model.USERNAME_FIELD != "email" and any(f.name == "email" for f in user_model._meta.fields):
        fields["email"] = email
    user = user_model.objects.create_user(password="demo-password-for-tests", **fields)
    for flag, value in flags.items():
        setattr(user, flag, value)
    user.save()
    return user


def admin_pages():
    """The admin start page, every model's list and the admin portal's own pages that exist in this project."""
    from superapp.apps.admin_portal.sites import superapp_admin_site

    urls = [reverse("admin:index")]
    for model in superapp_admin_site._registry:
        urls.append(reverse(f"admin:{model._meta.app_label}_{model._meta.model_name}_changelist"))
    for name in ("admin:platform_health",):
        try:
            urls.append(reverse(name))
        except NoReverseMatch:
            pass
    return urls


@skipUnless(PROJECT_READY, "needs TENANT_MODEL and the admin portal")
class NoTenantPagesTests(TestCase):
    def test_a_superuser_without_a_tenant_uses_the_admin(self):
        # All components installed and no tenant for the superuser: these pages answered 404 for staff before; a
        # superuser opens every one of them and sees every tenant.
        self.client.force_login(make_user("root@example.com", is_staff=True, is_superuser=True))
        for url in admin_pages():
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_staff_without_a_tenant_get_the_no_tenant_page_and_can_sign_out(self):
        self.client.force_login(make_user("staff@example.com", is_staff=True))
        response = self.client.get(reverse("admin:index"))
        self.assertContains(response, 'id="no-tenant-page"', status_code=403)
        self.assertContains(response, "Your account is not assigned to any", status_code=403)
        # In the admin's look: unfold's colours are on the page.
        self.assertContains(response, "--color-primary-600", status_code=403)

        response = self.client.post(logout_url())
        self.assertIn(response.status_code, (200, 302))
        self.assertNotIn("_auth_user_id", self.client.session)
