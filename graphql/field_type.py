from django_multitenant.fields import TenantForeignKey
from strawberry_django.fields.types import DjangoModelType, field_type_map

field_type_map.update(
    {
        TenantForeignKey: DjangoModelType,
    }
)
