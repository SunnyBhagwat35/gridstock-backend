from django.urls import path

from . import views

urlpatterns = [
    path("locations/", views.locations, name="locations"),
    path("pallets/", views.pallets, name="pallets"),
    path("operations/load/", views.load, name="load"),
    path("operations/unload/", views.unload, name="unload"),
    path("movements/", views.movements, name="movements"),
    path("shuttle/", views.shuttle, name="shuttle"),
    path("dashboard/", views.dashboard, name="dashboard"),
]
