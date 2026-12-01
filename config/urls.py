from django.contrib import admin
from django.urls import include, path

from warehouse.views import health

urlpatterns = [
    path("health/", health, name="health"),
    path("admin/", admin.site.urls),
    path("api/auth/", include("accounts.urls_auth")),
    path("api/users/", include("accounts.urls_users")),
    path("api/", include("warehouse.urls")),
]
