// Переходи між сторінками без перезавантаження (PJAX) + курсорний відблиск на склі.
//
// Навіщо: раніше кожен перехід був повним перезавантаженням — панель-крапля, фон і скрипти створювалися
// заново, а браузерний cross-fade на мить «провалював» фон у чорний. Тепер панель і фон НІКОЛИ не
// перезавантажуються: при кліку крапля панелі одразу пливе до нового пункту, а змінюється лише <main>.
// Будь-яка нестандартна ситуація (інший CSS, інший користувач, помилка мережі) → звичайний перехід.
(() => {
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches
  const MAIN = "#main"
  const nonce = (document.querySelector('meta[name="csp-nonce"]') || {}).content || ""
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
  const loadedLibs = new Set([...document.querySelectorAll("script[src^='http']")].map((s) => s.getAttribute("src")))
  const prefetched = new Map()      // url → { t, p }  (одноразовий короткоживучий кеш)
  const TTL = 8000
  let navId = 0
  let current = location.pathname + location.search

  // ---------------------------------------------------------------- поява контенту (каскад)
  const REVEAL = ".hero, .card, .auth-card, .glass-card, .metric, .alert, .table-responsive, .calendar-box, .pay-panel, .auth-join"
  function reveal() {
    if (reduce) return
    const seen = new Set()
    let i = 0
    document.querySelectorAll("main " + REVEAL).forEach((el) => {
      if (seen.has(el) || el.closest(".pc-scene")) return
      seen.add(el)
      el.classList.add("rv")
      el.style.setProperty("--rv-delay", `${Math.min(i++, 7) * 40}ms`)
    })
  }

  function countUp() {
    if (reduce) return
    document.querySelectorAll(".hero-stats strong").forEach((el) => {
      const target = parseInt(el.textContent, 10)
      if (!Number.isFinite(target) || target <= 0 || el.textContent.trim() !== String(target)) return
      const t0 = performance.now()
      const tick = (t) => {
        const p = Math.min((t - t0) / 900, 1)
        el.textContent = Math.round(target * (1 - Math.pow(1 - p, 3)))
        if (p < 1) requestAnimationFrame(tick)
      }
      requestAnimationFrame(tick)
    })
  }

  // ---------------------------------------------------------------- індикатор завантаження
  const bar = document.createElement("div")
  bar.className = "pjax-bar"
  bar.setAttribute("aria-hidden", "true")
  document.body.appendChild(bar)
  let barTimer = 0
  const barStart = () => {
    clearTimeout(barTimer)
    barTimer = setTimeout(() => { bar.className = "pjax-bar"; void bar.offsetWidth; bar.classList.add("on") }, 160)
  }
  const barDone = () => {
    clearTimeout(barTimer)
    if (bar.classList.contains("on")) { bar.classList.remove("on"); bar.classList.add("done") }
  }

  // ---------------------------------------------------------------- які посилання перехоплюємо
  function eligible(a) {
    if (!a || !a.href) return null
    if ((a.target && a.target !== "_self") || a.hasAttribute("download") || a.closest("[data-no-pjax]")) return null
    if (/\bexternal\b/.test(a.getAttribute("rel") || "")) return null
    let url
    try { url = new URL(a.href, location.href) } catch { return null }
    if (url.origin !== location.origin || !/^https?:$/.test(url.protocol)) return null
    if (url.pathname.startsWith("/static/") || url.pathname.startsWith("/media/")) return null
    if (/\.[a-z0-9]{2,5}$/i.test(url.pathname) && !/\.html?$/i.test(url.pathname)) return null   // файли
    if (url.pathname === location.pathname && url.search === location.search && url.hash) return null   // якір на цій сторінці
    return url
  }

  // ---------------------------------------------------------------- завантаження сторінки
  function fetchPage(url) {
    const key = url.href
    const hit = prefetched.get(key)
    if (hit && Date.now() - hit.t < TTL) return hit.p
    const p = fetch(key, { credentials: "same-origin", headers: { "X-Requested-With": "pjax", Accept: "text/html" } })
      .then(async (r) => {
        if (!(r.headers.get("content-type") || "").includes("text/html")) throw new Error("not html")
        const doc = new DOMParser().parseFromString(await r.text(), "text/html")
        if (!doc.querySelector(MAIN)) throw new Error("no main")
        return { url: r.url, doc }
      })
    prefetched.set(key, { t: Date.now(), p })
    p.catch(() => prefetched.delete(key))
    return p
  }

  // Чи безпечно підмінити лише контент? Інакше робимо звичайний перехід.
  function compatible(doc) {
    const css = (d) => [...d.querySelectorAll('link[rel="stylesheet"]')].map((l) => l.getAttribute("href")).sort().join("|")
    const who = (d) => ((d.querySelector(".site-navbar .navbar-text") || {}).textContent || "").trim()
    const staff = (d) => !!d.querySelector(".site-navbar .dropdown-toggle")
    return css(doc) === css(document) && who(doc) === who(document) && staff(doc) === staff(document)
  }

  // ---------------------------------------------------------------- підміна сторінки
  function runPageScripts(doc) {
    const holder = document.getElementById("page-scripts")
    if (!holder) return
    holder.textContent = ""
    const next = doc.getElementById("page-scripts")
    if (!next) return
    next.querySelectorAll("script").forEach((old) => {
      const src = old.getAttribute("src")
      // CDN-бібліотеки (FullCalendar тощо) вантажимо один раз; власні скрипти сторінки виконуємо щоразу.
      if (src && /^https?:/.test(src)) { if (loadedLibs.has(src)) return; loadedLibs.add(src) }
      const s = document.createElement("script")
      for (const { name, value } of old.attributes) if (name !== "nonce" && name !== "defer") s.setAttribute(name, value)
      s.async = false                       // зберігаємо порядок виконання
      if (!src) s.textContent = old.textContent
      s.nonce = nonce
      holder.appendChild(s)
    })
  }

  function syncNav(doc) {
    try {
      const el = doc.getElementById("liquid-nav-data")
      if (el && window.__liquidNav) window.__liquidNav.sync(JSON.parse(el.textContent))
    } catch { /* панель оновиться при наступному переході */ }
  }

  function apply(res, push) {
    const main = document.querySelector(MAIN)
    const next = res.doc.querySelector(MAIN)
    document.title = res.doc.title
    main.innerHTML = next.innerHTML
    syncNav(res.doc)
    runPageScripts(res.doc)
    if (push) {
      history.replaceState({ ...(history.state || {}), y: window.scrollY }, "")   // запам'ятовуємо прокрутку «звідки»
      history.pushState({ pjax: true }, "", res.url)
    }
    current = location.pathname + location.search
    const hash = location.hash && document.getElementById(decodeURIComponent(location.hash.slice(1)))
    if (hash) hash.scrollIntoView()
    else window.scrollTo({ top: push ? 0 : (history.state && history.state.y) || 0, left: 0, behavior: "instant" })
    main.setAttribute("tabindex", "-1")
    main.focus({ preventScroll: true })
    reveal()
    countUp()
    document.dispatchEvent(new CustomEvent("page:load", { detail: { url: res.url } }))
  }

  async function go(url, push = true) {
    const id = ++navId
    const main = document.querySelector(MAIN)
    if (!reduce) main.classList.add("pjax-out")
    barStart()
    let res
    try {
      ;[res] = await Promise.all([fetchPage(url), reduce ? 0 : sleep(110)])
      prefetched.delete(url.href)
      if (id !== navId) return                         // користувач уже клікнув ще кудись
      if (!compatible(res.doc)) throw new Error("incompatible")
    } catch {
      if (id === navId) location.href = url.href       // звичайний перехід
      return
    }
    main.classList.remove("pjax-out")
    main.classList.remove("pjax-in")
    apply(res, push)
    if (!reduce) {
      void main.offsetWidth
      main.classList.add("pjax-in")
      main.addEventListener("animationend", (e) => { if (e.target === main) main.classList.remove("pjax-in") }, { once: true })
    }
    barDone()
  }

  // ---------------------------------------------------------------- події
  document.addEventListener("click", (e) => {
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
    const url = eligible(e.target.closest && e.target.closest("a[href]"))
    if (!url) return
    e.preventDefault()
    go(url)
  })

  addEventListener("popstate", () => {
    const now = location.pathname + location.search
    if (now === current) return                        // змінився лише якір
    go(new URL(location.href), false)
  })

  // Підвантаження наперед: при наведенні/дотику сторінка вже майже готова до кліку.
  let hoverTimer = 0
  const warm = (e) => {
    const url = eligible(e.target.closest && e.target.closest("a[href]"))
    if (!url || url.pathname + url.search === current) return
    clearTimeout(hoverTimer)
    hoverTimer = setTimeout(() => fetchPage(url).catch(() => {}), e.type === "touchstart" ? 0 : 70)
  }
  document.addEventListener("mouseover", warm, { passive: true })
  document.addEventListener("touchstart", warm, { passive: true })
  document.addEventListener("submit", () => prefetched.clear(), true)    // після дій дані на сторінках змінюються

  // ---------------------------------------------------------------- курсорний відблиск на склі
  const GLASS = ".card, .glass-card, .auth-card, .metric, .calendar-box, .table-responsive, .pay-panel"
  let raf = 0
  let pending = null
  document.addEventListener("pointermove", (e) => {
    if (reduce) return
    const el = e.target.closest(GLASS)
    if (!el) return
    pending = { el, x: e.clientX, y: e.clientY }
    if (!raf) raf = requestAnimationFrame(() => {
      raf = 0
      const { el, x, y } = pending
      const r = el.getBoundingClientRect()
      el.style.setProperty("--gx", `${x - r.left}px`)
      el.style.setProperty("--gy", `${y - r.top}px`)
      el.classList.add("glass-live")
    })
  }, { passive: true })
  document.addEventListener("pointerout", (e) => {
    const el = e.target.closest && e.target.closest(GLASS)
    if (el && !el.contains(e.relatedTarget)) el.classList.remove("glass-live")
  })

  // ---------------------------------------------------------------- делеговані обробники (CSP без unsafe-inline)
  document.addEventListener("submit", (e) => {
    const form = e.target.closest("form[data-confirm]")
    if (form && !window.confirm(form.dataset.confirm)) e.preventDefault()
  })
  document.addEventListener("change", (e) => {
    const el = e.target
    if (el.matches && el.matches("select[data-autosubmit]") && el.form) el.form.requestSubmit()
  })

  addEventListener("pageshow", (e) => { if (e.persisted) reveal() })
  reveal()
  countUp()
})()
