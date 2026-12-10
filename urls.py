from django.urls import path

from superapp.apps.multi_tenant import converters, views  # noqa: F401 (importing converters registers int_or_str)


def extend_superapp_urlpatterns(main_urlpatterns):
    main_urlpatterns += [
        path("tenant/<int_or_str:tenant_id>/", views.change_tenant, name="change_tenant"),
    ]


def extend_superapp_admin_urlpatterns(main_admin_urlpatterns):
    main_admin_urlpatterns += []
