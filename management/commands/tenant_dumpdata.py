from django.core.management.commands.dumpdata import Command as DumpDataCommand
from django_multitenant.utils import unset_current_tenant

from superapp.apps.multi_tenant.contexts import get_tenant_model
from superapp.apps.multi_tenant.middleware import set_current_tenant


class Command(DumpDataCommand):
    help = 'Dumps the data for a specific tenant'

    def add_arguments(self, parser):
        super().add_arguments(parser)
        parser.add_argument(
            '--tenant-pk', '--tenant',
            required=True,
            help='The primary key of the tenant to dump data for'
        )

    def handle(self, *args, **options):
        tenant_pk = options.get('tenant_pk')

        tenant_model = get_tenant_model()

        # Clear any existing tenant first
        unset_current_tenant()

        # Try to get the tenant by tenant_pk
        tenant = tenant_model.objects.get(pk=int(tenant_pk))
        if not tenant:
            self.stderr.write(self.style.ERROR(f'Tenant with pk {tenant_pk} does not exist'))
            return
        self.stdout.write(self.style.SUCCESS(f'Exporting data for tenant: {tenant} with pk {tenant_pk}'))
        set_current_tenant(tenant)

        # Call the parent dumpdata command
        result = super().handle(*args, **options)

        # Clean up tenant context
        unset_current_tenant()

        return result
