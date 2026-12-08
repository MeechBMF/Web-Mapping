"""Top-level URL routing: the admin site and the REST API."""
from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "CycleSafe admin"
admin.site.site_title = "CycleSafe admin"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("cycling.urls")),
]
