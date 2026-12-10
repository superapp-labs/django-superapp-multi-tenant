import inspect
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase
from django_multitenant.mixins import TenantModelMixin

from superapp.apps.multi_tenant import compat


class FakeModelBase:
    def _do_update(self, *args, **kwargs):
        return args, kwargs


class FakeTenantModel(TenantModelMixin, FakeModelBase):
    """Stands in for a tenant model: the mixin's _do_update calls super(), here FakeModelBase."""

    _meta = SimpleNamespace(model=SimpleNamespace(__name__="FakeTenantModel"))

    def __init__(self):  # skip TenantModelMixin.__init__ (it patches Django query classes)
        pass

    def __str__(self):
        return "fake"


class DjangoMultitenantCompatTests(SimpleTestCase):
    def test_update_override_accepts_django_6_arguments(self):
        # Applied when the app's models load; Django 6.0 passes returning_fields as a seventh argument.
        parameters = inspect.signature(TenantModelMixin._do_update).parameters.values()
        self.assertTrue(any(p.kind is inspect.Parameter.VAR_POSITIONAL for p in parameters))

    def test_forwards_returning_fields_and_keeps_the_tenant_filter(self):
        base_qs = mock.Mock()
        base_qs.filter.return_value = "filtered queryset"
        with (
            mock.patch("django_multitenant.utils.get_current_tenant", return_value=SimpleNamespace(pk=7)),
            mock.patch("django_multitenant.utils.get_tenant_filters", return_value={"tenant_id": 7}),
        ):
            args, kwargs = FakeTenantModel()._do_update(base_qs, "default", 1, [], None, False, ["returned"])
        base_qs.filter.assert_called_once_with(tenant_id=7)
        self.assertEqual(args, ("filtered queryset", "default", 1, [], None, False, ["returned"]))
        self.assertEqual(kwargs, {})

    def test_without_a_tenant_it_warns_like_the_library(self):
        with self.assertLogs("django_multitenant.mixins", level="WARNING") as logs:
            args, _ = FakeTenantModel()._do_update("qs", "default", 1, [], None, False, [])
        self.assertEqual(args[0], "qs")
        self.assertIn("without a current tenant set", logs.output[0])

    def test_apply_is_idempotent(self):
        patched = TenantModelMixin._do_update
        compat.apply()
        self.assertIs(TenantModelMixin._do_update, patched)
