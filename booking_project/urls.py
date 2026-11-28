from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from booking_project.security import throttle_admin_login

admin.site.login = throttle_admin_login(admin.site.login)

urlpatterns = [
    # Шлях адмінки береться з DJANGO_ADMIN_URL, щоб не стояти на передбачуваному /admin/.
    path(settings.ADMIN_URL, admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("bookings/", include("bookings.urls")),
    path("", include("rooms.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
