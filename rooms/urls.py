from django.urls import path

from . import views

urlpatterns = [
    path("", views.room_list, name="room_list"),
    path("rooms/<int:pk>/", views.room_detail, name="room_detail"),
    path("manage/rooms/", views.staff_room_list, name="staff_room_list"),
    path("manage/rooms/new/", views.staff_room_create, name="staff_room_create"),
    path("manage/rooms/<int:pk>/edit/", views.staff_room_edit, name="staff_room_edit"),
    path("manage/rooms/<int:pk>/delete/", views.staff_room_delete, name="staff_room_delete"),
]
