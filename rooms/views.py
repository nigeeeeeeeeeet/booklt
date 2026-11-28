from django.contrib import messages
from django.db.models import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from booking_project.decorators import staff_required

from .forms import RoomForm
from .models import Room, RoomType


def room_list(request):
    rooms = Room.objects.filter(is_active=True).select_related("room_type").prefetch_related("features")
    type_id = request.GET.get("type")
    if type_id and type_id.isdigit():
        rooms = rooms.filter(room_type_id=type_id)
    return render(request, "rooms/room_list.html", {
        "rooms": rooms,
        "room_types": RoomType.objects.all(),
        "selected_type": type_id,
    })


def room_detail(request, pk):
    room = get_object_or_404(Room.objects.select_related("room_type").prefetch_related("features"), pk=pk)
    return render(request, "rooms/room_detail.html", {"room": room})


# ---------- Керування кімнатами (персонал) ----------
@staff_required
def staff_room_list(request):
    rooms = Room.objects.select_related("room_type").all()
    return render(request, "staff/room_list.html", {"rooms": rooms})


@staff_required
def staff_room_create(request):
    form = RoomForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Кімнату додано.")
        return redirect("staff_room_list")
    return render(request, "staff/form.html", {"form": form, "title": "Нова кімната", "back_url": "staff_room_list", "multipart": True})


@staff_required
def staff_room_edit(request, pk):
    room = get_object_or_404(Room, pk=pk)
    form = RoomForm(request.POST or None, request.FILES or None, instance=room)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Кімнату оновлено.")
        return redirect("staff_room_list")
    return render(request, "staff/form.html", {"form": form, "title": f"Редагувати: {room.name}", "back_url": "staff_room_list", "multipart": True})


@staff_required
@require_POST
def staff_room_delete(request, pk):
    room = get_object_or_404(Room, pk=pk)
    try:
        room.delete()
        messages.success(request, "Кімнату видалено.")
    except ProtectedError:
        messages.error(request, "Неможливо видалити кімнату з бронюваннями.")
    return redirect("staff_room_list")
