from django.conf import settings
from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "ZarKitob — boshqaruv paneli"
admin.site.site_title = "ZarKitob admin"
admin.site.index_title = "Kutubxonani boshqarish"

urlpatterns = [
    path(settings.ADMIN_URL, admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("", include("library.urls")),
]
