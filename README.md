# Django SuperApp - Multi Tenant
[CHANGELOG.md](CHANGELOG.md) lists the changes of every version and the upgrade steps to do by hand after `copier update`.

### What you get

![Tenant switcher](docs/screenshots/tenant-switcher.png)
**Tenant switcher**: users with more than one tenant pick one in the admin header (superusers also "All tenants").

![Tenant-scoped list](docs/screenshots/tenant-scoped-list.png)
**Scoped data**: the header names the current tenant and every tenant-aware model shows only that tenant's rows.

### Getting Started
1. Create the project with `django_superapp bootstrap-project` (run `django_superapp docs` to download the latest best practices).
2. Setup `multi_tenant` app using the below instructions:
```bash
cd my_superapp;
cd superapp/apps;
django_superapp bootstrap-app \
    --template-repo https://github.com/django-superapp/django-superapp-multi-tenant ./multi_tenant;
cd ../../;
```
3. No migrations in this app: it has only abstract base models (`superapp.yml`: `migrations: shipped`). The tenant
model is yours, in a project app, with the project's own migrations; shared apps that add a tenant foreign key (like
backups) say `migrations: project` and leave their migrations to the project too.

### Configuration
1. Make sure to define `main_settings['TENANT_MODEL'] = 'my_org_app.Organization'` in your settings.py file.
2. Update your `models.py` as follow
```python
# my_org_app/models/organization.py
from django.db import models
from superapp.apps.multi_tenant.models import AppTenantModel
from django.utils.translation import gettext_lazy as _

class Organization(AppTenantModel):
    name = models.CharField(_("Name"), max_length=255)

    class TenantMeta:
        tenant_field_name = "id"

    @classmethod
    def get_tenants_for_user(cls, user):
        """
        Check if the user can access this tenant model instance.
        This method should be overridden in subclasses to implement
        specific access control logic.
        """
        if user.is_superuser:
            # If the user is a superuser, they can access all tenants
            return cls.all_objects.all()

        return cls.all_objects.filter(users__user=user, users__role="admin", users__is_active=True)

    def __str__(self):
        return self.name

# my_org_app/models/organization_user.py
from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _
from django_multitenant.fields import TenantForeignKey

from superapp.apps.my_org_app.models.organization import Organization
from superapp.apps.multi_tenant.models import AppAwareTenantModel

class OrganizationUser(AppAwareTenantModel):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='organization_users',
        null=True,
        blank=True,
    )
    organization = TenantForeignKey(Organization, on_delete=models.CASCADE, related_name='users')
    role = models.CharField(_("Role"), choices=[], max_length=100)

    is_active = models.BooleanField(_("Is active"), default=True)

    class TenantMeta:
        tenant_field_name = "organization_id"

    class Meta:
        verbose_name = _("Organization User")
        verbose_name_plural = _("Organization Users")
        unique_together = ["organization", "user"]

    def __str__(self):
        return f"{self.user} - {self.organization}"


# my_org_app/models/organization_products.py    
from django.db import models
from django.utils.translation import gettext_lazy as _
from django_multitenant.fields import TenantForeignKey
from superapp.apps.my_org_app.models.organization import Organization
from superapp.apps.multi_tenant.models import AppAwareTenantModel


class OrganizationProduct(AppAwareTenantModel):
    organization = TenantForeignKey(Organization, on_delete=models.CASCADE, related_name='profiles')
    name = models.CharField(_("Name"), max_length=255)

    class TenantMeta:
        tenant_field_name = "organization_id"

    class Meta:
        unique_together = ['id','organization',]
        ordering = ['organization', 'order', 'profile__name']
        verbose_name = _("Organization Product")
        verbose_name_plural = _("Organization Products")

    def __str__(self):
        return self.name
```

Anonymous requests (login page, public pages) never have a current tenant; `get_tenants_for_user()` is only called
for logged-in users.

Superusers can use the site without a tenant and see every tenant. Other signed-in users whose
`get_tenants_for_user()` is empty get a 403 page in the admin's look ("Your account is not assigned to any …", whom to
ask, a sign-out button; JSON for API requests). `MULTI_TENANT_NO_TENANT_CONTACT` names whom to ask (default: an
administrator of this site); `MULTI_TENANT_NO_TENANT_ALLOWED_URL_NAMES` lists the URL names they can still open
(default: sign-out, `change_tenant`, `set_language`).

`python manage.py check` reports a missing or wrong `TENANT_MODEL` (`multi_tenant.E001` / `E002`).

### Django 6.0 and django-multitenant
django-multitenant 4.1.1 (the latest release, December 2023) breaks `save()` of existing tenant rows on Django 6.0.
`compat.py` fixes that one method when the app loads and turns itself off once an installed django-multitenant
accepts Django 6.0's arguments. Keep the app installed before saving tenant models from scripts outside Django's
app loading.

### Admin header and tenant switcher
- The admin header shows the current tenant's name. Without a current tenant (a superuser on "All tenants") it shows
  the site name the project already configured: `UNFOLD["SITE_HEADER"]`, which admin-portal fills from
  `SUPERAPP_SITE_NAME`. Set `SUPERAPP_SITE_NAME = _("My Product")` in your `superapp/settings.py` instead of editing
  this app's `settings.py`.
- The tenant switcher (unfold's site dropdown) only appears when there is something to switch to: users with access to
  a single tenant don't see it.
- A site dropdown the project configured itself (`UNFOLD["SITE_DROPDOWN"]`) is kept; the switcher is added only when
  there is none. The switcher only redirects back to pages on the same host.

### Useful commands
- `python manage.py tenant_dumpdata --tenant <tenant_pk> --output <filename>.json app_name.model_name`
- `python manage.py tenant_loaddata --tenant <tenant_pk> <filename>.json` (obs, if <tenant_pk> is different from the one in the json file, all the fixtures will be imported in the specified tenant)


### Documentation
For more information please check out the following documentation:
- [django-multitenant](https://django-multitenant.readthedocs.io/en/latest/)
- django-superapp: run `django_superapp docs` to download the latest best practices.
