from django.urls import path

from . import views

urlpatterns = [
    path("new/", views.booking_create, name="booking_create"),
    path("my/", views.my_bookings, name="my_bookings"),
    path("<int:pk>/edit/", views.booking_edit, name="booking_edit"),
    path("<int:pk>/cancel/", views.booking_cancel, name="booking_cancel"),
    path("api/check/", views.check_availability, name="check_availability"),
    path("calendar/", views.calendar_view, name="calendar"),
    path("api/events/", views.calendar_events, name="calendar_events"),
    path("<int:pk>/pay/", views.booking_pay, name="booking_pay"),
    path("manage/dashboard/", views.staff_dashboard, name="staff_dashboard"),
    path("manage/", views.staff_booking_list, name="staff_booking_list"),
    path("manage/<int:pk>/edit/", views.staff_booking_edit, name="staff_booking_edit"),
    path("manage/<int:pk>/<str:action>/", views.staff_booking_action, name="staff_booking_action"),
]
