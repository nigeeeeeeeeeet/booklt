import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.http import require_GET, require_POST

from booking_project.decorators import staff_required
from booking_project.security import client_ip, is_locked, register_attempt, throttle, too_many_requests
from rooms.models import Room, RoomType

from .forms import BookingForm, StaffBookingForm
from .models import Booking

security_log = logging.getLogger("security")
PAY_LIMIT, PAY_WINDOW = 8, 10 * 60   # 8 спроб оплати за 10 хв з одного IP


def _parse_dt(value):
    """ISO-дата з query-рядка → aware datetime або None (некоректні/надто довгі значення ігноруємо)."""
    if not value or len(value) > 40:
        return None
    try:
        dt = parse_datetime(value)
    except ValueError:
        return None
    if dt is not None and timezone.is_naive(dt):
        dt = timezone.make_aware(dt)
    return dt


def _send_confirmation(booking):
    send_mail(
        subject=f"Бронювання #{booking.pk}: {booking.get_status_display()}",
        message=(
            f"Вітаємо, {booking.guest_name}!\n\n"
            f"Кімната: {booking.room.name}\n"
            f"Початок: {timezone.localtime(booking.start_datetime):%d.%m.%Y %H:%M}\n"
            f"Завершення: {timezone.localtime(booking.end_datetime):%d.%m.%Y %H:%M}\n"
            f"Вартість: {booking.total_price} грн\n"
            f"Статус: {booking.get_status_display()}\n"
        ),
        from_email=None,
        recipient_list=[booking.guest_email],
        fail_silently=True,
    )


# ---------- Користувач ----------
@login_required
@throttle("booking-write", 30, 60 * 60, methods=("POST",), per_user=True)   # не більше 30 створень/змін за годину
def booking_create(request):
    initial = {"guest_email": request.user.email, "guest_name": request.user.get_full_name() or request.user.username}
    room_id = request.GET.get("room")
    if room_id and room_id.isdigit():
        initial["room"] = room_id
    # Дати з виділення у календарі кімнати (?start=...&end=...). Лише підставляються у форму —
    # перевірки (минуле, перетини) відбуваються при відправці, як і для ручного вводу.
    for field, param in (("start_datetime", "start"), ("end_datetime", "end")):
        dt = _parse_dt(request.GET.get(param))
        if dt:
            initial[field] = timezone.localtime(dt).strftime("%Y-%m-%dT%H:%M")
    form = BookingForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        booking = form.save(commit=False)
        booking.user = request.user
        try:
            booking.save_checked()
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            _send_confirmation(booking)
            messages.success(request, "Бронювання створено. Лист із підтвердженням надіслано.")
            return redirect("my_bookings")
    return render(request, "bookings/booking_form.html", {"form": form, "title": "Нове бронювання"})


@login_required
def my_bookings(request):
    bookings = Booking.objects.filter(user=request.user).select_related("room")
    return render(request, "bookings/my_bookings.html", {"bookings": bookings, "payments_enabled": settings.DEMO_PAYMENTS})


def _own_booking_or_404(request, pk):
    booking = get_object_or_404(Booking, pk=pk)
    if booking.user_id != request.user.id:
        raise Http404
    return booking


@login_required
@throttle("booking-write", 30, 60 * 60, methods=("POST",), per_user=True)
def booking_edit(request, pk):
    booking = _own_booking_or_404(request, pk)
    if booking.status != Booking.Status.PENDING:
        messages.error(request, "Редагувати можна лише бронювання зі статусом «Очікує підтвердження».")
        return redirect("my_bookings")
    if booking.is_paid:
        # Після оплати змінювати кімнату/час не можна: сума вже сплачена за інші параметри.
        messages.error(request, "Оплачене бронювання змінити не можна. Скасуйте його або зверніться до адміністратора.")
        return redirect("my_bookings")
    form = BookingForm(request.POST or None, instance=booking)
    if request.method == "POST" and form.is_valid():
        updated = form.save(commit=False)
        try:
            updated.save_checked()
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(request, "Бронювання оновлено.")
            return redirect("my_bookings")
    return render(request, "bookings/booking_form.html", {"form": form, "title": f"Редагувати бронювання #{booking.pk}"})


@login_required
@require_POST
def booking_cancel(request, pk):
    booking = _own_booking_or_404(request, pk)
    booking.status = Booking.Status.CANCELLED
    booking.save()
    messages.info(request, "Бронювання скасовано.")
    return redirect("my_bookings")


# ---------- AJAX: перевірка доступності ----------
@login_required
@require_GET
@throttle("availability", 120, 60, per_user=True, as_json=True)
def check_availability(request):
    room = Room.objects.filter(pk=request.GET.get("room") or 0).first()
    start = parse_datetime(request.GET.get("start", ""))
    end = parse_datetime(request.GET.get("end", ""))
    if not (room and start and end):
        return JsonResponse({"ok": False, "message": "Оберіть кімнату та обидві дати."})
    if timezone.is_naive(start):
        start = timezone.make_aware(start)
    if timezone.is_naive(end):
        end = timezone.make_aware(end)
    if end <= start:
        return JsonResponse({"ok": False, "message": "Завершення має бути пізніше за початок."})
    probe = Booking(room=room, start_datetime=start, end_datetime=end)
    exclude = request.GET.get("exclude")
    if exclude and exclude.isdigit():
        probe.pk = int(exclude)
    if probe.overlapping().exists():
        return JsonResponse({"ok": False, "message": "Цей період уже зайнятий."})
    return JsonResponse({"ok": True, "message": f"Вільно. Орієнтовна вартість: {probe.calculate_price()} грн"})


# ---------- Календар ----------
def calendar_view(request):
    return render(request, "bookings/calendar.html", {
        "rooms": Room.objects.filter(is_active=True),
        "room_types": RoomType.objects.all(),
    })


@require_GET
@throttle("calendar-events", 90, 60, as_json=True)
def calendar_events(request):
    is_staff = request.user.is_authenticated and request.user.is_staff
    qs = Booking.objects.exclude(status=Booking.Status.CANCELLED).select_related("room")
    if not is_staff:
        # Ім'я й email гостя зашифровані; не-персоналу вони не потрібні, тож і не розшифровуємо
        # (раніше AES-розшифровка виконувалась для кожного рядка кожного запиту).
        qs = qs.defer("guest_name", "guest_email")
    if request.GET.get("room", "").isdigit():
        qs = qs.filter(room_id=request.GET["room"])
    if request.GET.get("type", "").isdigit():
        qs = qs.filter(room__room_type_id=request.GET["type"])
    # FullCalendar передає видимий діапазон (start/end) — віддаємо лише його, а не всю історію.
    start, end = _parse_dt(request.GET.get("start")), _parse_dt(request.GET.get("end"))
    if start:
        qs = qs.filter(end_datetime__gt=start)
    if end:
        qs = qs.filter(start_datetime__lt=end)
    qs = qs.order_by("start_datetime")[:1000]
    events = []
    for b in qs:
        pending = b.status == Booking.Status.PENDING
        events.append({
            "id": b.pk,
            "title": f"{b.room.name}: {b.guest_name}" if is_staff else f"{b.room.name} — зайнято",
            "start": b.start_datetime.isoformat(),
            "end": b.end_datetime.isoformat(),
            "color": "#f0ad4e" if pending else "#d9534f",
        })
    return JsonResponse(events, safe=False)


# ---------- Панель персоналу ----------
@staff_required
def staff_booking_list(request):
    bookings = Booking.objects.select_related("room", "user")
    status = request.GET.get("status")
    if status in Booking.Status.values:
        bookings = bookings.filter(status=status)
    return render(request, "staff/booking_list.html", {
        "bookings": bookings, "statuses": Booking.Status.choices, "selected_status": status,
    })


@staff_required
@require_POST
def staff_booking_action(request, pk, action):
    booking = get_object_or_404(Booking, pk=pk)
    if action == "confirm":
        booking.status = Booking.Status.CONFIRMED
        try:
            booking.save_checked()
        except ValidationError:
            messages.error(request, "Неможливо підтвердити: є перетин з іншим бронюванням.")
        else:
            _send_confirmation(booking)
            messages.success(request, "Бронювання підтверджено.")
    elif action == "cancel":
        booking.status = Booking.Status.CANCELLED
        booking.save()
        _send_confirmation(booking)
        messages.info(request, "Бронювання скасовано.")
    elif action == "delete":
        booking.delete()
        messages.success(request, "Бронювання видалено.")
    else:
        raise Http404
    return redirect("staff_booking_list")


@staff_required
def staff_booking_edit(request, pk):
    booking = get_object_or_404(Booking, pk=pk)
    form = StaffBookingForm(request.POST or None, instance=booking)
    if request.method == "POST" and form.is_valid():
        updated = form.save(commit=False)
        try:
            updated.save_checked()
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(request, "Бронювання оновлено.")
            return redirect("staff_booking_list")
    return render(request, "staff/form.html", {"form": form, "title": f"Редагувати бронювання #{booking.pk}", "back_url": "staff_booking_list"})


# ---------- Оплата (демо, у стилі Liquid Checkout) ----------
@login_required
def booking_pay(request, pk):
    from django.urls import reverse

    booking = _own_booking_or_404(request, pk)
    if not settings.DEMO_PAYMENTS:
        # Реального платіжного шлюзу ще немає, а демо-оплата просто ставить «оплачено» без списання.
        messages.info(request, "Онлайн-оплата тимчасово недоступна. Оплата відбудеться після підтвердження адміністратором.")
        return redirect("my_bookings")
    if booking.status == Booking.Status.CANCELLED or booking.is_paid:
        messages.info(request, "Це бронювання не потребує оплати.")
        return redirect("my_bookings")
    if request.method == "POST":
        ip = client_ip(request)
        locked, retry_after = is_locked("pay", ip, PAY_LIMIT, PAY_WINDOW)
        if locked:
            security_log.warning("Payment attempts throttled for ip=%s booking=%s", ip, booking.pk)
            return too_many_requests("Забагато спроб оплати. Спробуйте пізніше.", request, retry_after, as_json=True)
        register_attempt("pay", ip, PAY_WINDOW)
        # Демо: дані картки на сервер не надсилаються і не зберігаються
        booking.is_paid = True
        booking.save(update_fields=["is_paid"])
        security_log.info("Booking #%s marked paid by user=%s ip=%s", booking.pk, request.user, ip)
        messages.success(request, "Оплату прийнято. Дякуємо!")
        return JsonResponse({"ok": True, "redirect": reverse("my_bookings")})
    return render(request, "bookings/pay.html", {"booking": booking})


# ---------- Дашборд персоналу (у стилі Glassy Dashboard) ----------
@staff_required
def staff_dashboard(request):
    from datetime import timedelta

    from django.db.models import Count, Sum

    active = Booking.objects.exclude(status=Booking.Status.CANCELLED)
    revenue = active.aggregate(s=Sum("total_price"))["s"] or 0
    paid = active.filter(is_paid=True).aggregate(s=Sum("total_price"))["s"] or 0

    today = timezone.localdate()
    days = []
    for i in range(6, -1, -1):
        d = today - timedelta(days=i)
        days.append({"label": d.strftime("%d.%m"), "count": active.filter(start_datetime__date=d).count()})
    peak = max(1, max(d["count"] for d in days))
    for d in days:
        d["pct"] = round(d["count"] / peak * 100)

    palette = ["#d4d1c1", "#7aa2c9", "#75dac0", "#f1be58", "#ff9177", "#b4a7d6"]
    types = list(active.values("room__room_type__name").annotate(n=Count("id")).order_by("-n"))
    total = sum(t["n"] for t in types)
    segments, start = [], 0.0
    for i, t in enumerate(types):
        share = t["n"] / total * 100
        t["color"], t["pct"] = palette[i % len(palette)], round(share)
        segments.append(f'{t["color"]} {start:.2f}% {start + share:.2f}%')
        start += share
    donut = ", ".join(segments) or "#262626 0 100%"

    top = list(active.values("room__name").annotate(total=Sum("total_price")).order_by("-total")[:5])
    top_max = max([t["total"] for t in top] or [1]) or 1
    for t in top:
        t["pct"] = round(t["total"] / top_max * 100)

    return render(request, "staff/dashboard.html", {
        "revenue": revenue, "paid": paid, "total": total,
        "pending": Booking.objects.filter(status=Booking.Status.PENDING).count(),
        "rooms_count": Room.objects.filter(is_active=True).count(),
        "days": days, "types": types, "donut": donut, "top_rooms": top,
        "recent": Booking.objects.select_related("room").order_by("-created_at")[:6],
    })
