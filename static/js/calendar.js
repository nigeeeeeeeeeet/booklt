// Календар доступності (FullCalendar). Працює і на сторінці «Календар» (фільтри за типом/кімнатою),
// і вбудований у сторінку кімнати (data-room): там вільний проміжок можна виділити мишею/пальцем
// і одразу перейти до форми бронювання з підставленими датами.
(function init() {
  if (document.readyState === "loading") { document.addEventListener("DOMContentLoaded", init, { once: true }); return; }
  const el = document.getElementById("calendar");
  if (!el || !window.FullCalendar) return;

  const eventsUrl = el.dataset.eventsUrl || window.EVENTS_URL;
  const fixedRoom = el.dataset.room || "";
  const bookUrl = el.dataset.bookUrl || "";
  const selectable = el.dataset.selectable === "1" && !!bookUrl;
  const compact = el.dataset.compact === "1";
  const typeSel = document.getElementById("filter-type");
  const roomSel = document.getElementById("filter-room");
  const narrow = () => window.matchMedia("(max-width: 767px)").matches;

  // Прокрутка сітки до «зараз - 1 година», щоб не починати з 7 ранку посеред дня.
  const h = Math.min(Math.max(new Date().getHours() - 1, 7), 20);

  const toolbar = (n) => n
    ? { left: "prev,next", center: "title", right: "today" }
    : { left: "prev,next today", center: "title", right: "dayGridMonth,timeGridWeek,timeGridDay" };

  const calendar = new FullCalendar.Calendar(el, {
    initialView: narrow() ? "timeGridDay" : "timeGridWeek",
    locale: "uk",
    firstDay: 1,
    height: compact ? (narrow() ? 560 : 640) : "auto",
    nowIndicator: true,
    slotMinTime: "07:00:00",
    slotMaxTime: "23:00:00",
    scrollTime: String(h).padStart(2, "0") + ":00:00",
    headerToolbar: toolbar(narrow()),
    // Вибір вільного часу
    selectable: selectable,
    selectMirror: true,
    selectOverlap: false,
    selectLongPressDelay: 350,
    selectAllow: (info) => !info.allDay && info.start.getTime() >= Date.now() - 60000,
    select: (info) => {
      const p = new URLSearchParams({ start: info.startStr, end: info.endStr });
      if (fixedRoom) p.set("room", fixedRoom);
      location.href = bookUrl + "?" + p.toString();
    },
    // Запитуємо лише видимий діапазон — раніше сервер віддавав усю історію бронювань.
    events: function (info, success, failure) {
      const p = new URLSearchParams({ start: info.startStr, end: info.endStr });
      const room = fixedRoom || (roomSel && roomSel.value);
      if (room) p.set("room", room);
      if (typeSel && typeSel.value) p.set("type", typeSel.value);
      fetch(eventsUrl + "?" + p.toString(), { headers: { Accept: "application/json" } })
        .then((r) => { if (!r.ok) throw new Error(String(r.status)); return r.json(); })
        .then(success)
        .catch(failure);
    },
    loading: (busy) => el.classList.toggle("is-loading", busy),
  });
  calendar.render();

  // Зміна розміру/орієнтації телефона: перемикаємо вигляд і панель, не перезавантажуючи сторінку.
  let wasNarrow = narrow();
  const onResize = () => {
    if (!el.isConnected) { window.removeEventListener("resize", onResize); return; }   // сторінку вже підмінено (PJAX)
    const n = narrow();
    if (n === wasNarrow) return;
    wasNarrow = n;
    calendar.setOption("headerToolbar", toolbar(n));
    calendar.changeView(n ? "timeGridDay" : "timeGridWeek");
  };
  window.addEventListener("resize", onResize);

  [typeSel, roomSel].forEach((s) => s && s.addEventListener("change", () => calendar.refetchEvents()));
})();
