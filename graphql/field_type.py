from django_multitenant.fields import TenantForeignKey
from strawberry_django.fields.types import field_type_map, DjangoModelType

field_type_map.update({
    TenantForeignKey: DjangoModelType,
})
