from django.test import SimpleTestCase, override_settings

from superapp.apps.multi_tenant.checks import check_tenant_model


class TenantModelCheckTests(SimpleTestCase):
    def test_missing_tenant_model(self):
        with override_settings(TENANT_MODEL=None):
            self.assertEqual([error.id for error in check_tenant_model(None)], ["multi_tenant.E001"])

    def test_unknown_tenant_model(self):
        with override_settings(TENANT_MODEL="nope.Missing"):
            self.assertEqual([error.id for error in check_tenant_model(None)], ["multi_tenant.E002"])

    def test_missing_tenant_model_says_what_to_add(self):
        with override_settings(TENANT_MODEL=None):
            (error,) = check_tenant_model(None)
        for expected in ("AppTenantModel", "get_tenants_for_user", 'main_settings["TENANT_MODEL"]', "makemigrations"):
            self.assertIn(expected, error.hint)
