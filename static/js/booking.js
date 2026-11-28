// Перевірка доступності обраного періоду в реальному часі (AJAX)
(function () {
  const form = document.getElementById("booking-form");
  if (!form) return;
  const box = document.getElementById("availability");
  const room = form.querySelector("[name=room]");
  const start = form.querySelector("[name=start_datetime]");
  const end = form.querySelector("[name=end_datetime]");
  let timer;

  async function check() {
    if (!room.value || !start.value || !end.value) return;
    const params = new URLSearchParams({ room: room.value, start: start.value, end: end.value });
    if (form.dataset.exclude) params.set("exclude", form.dataset.exclude);
    try {
      const r = await fetch(window.CHECK_URL + "?" + params.toString());
      const data = await r.json();
      box.textContent = data.message;
      box.className = "alert py-2 small " + (data.ok ? "alert-success" : "alert-danger");
    } catch (e) {
      box.textContent = "Не вдалося перевірити доступність.";
      box.className = "alert alert-warning py-2 small";
    }
  }

  [room, start, end].forEach((el) =>
    el.addEventListener("change", () => { clearTimeout(timer); timer = setTimeout(check, 250); })
  );
  check();
})();
