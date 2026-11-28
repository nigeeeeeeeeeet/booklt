// Ряб і підсвітка під курсором для .liquid-btn (чорне liquid-скло)
(() => {
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches

  document.addEventListener("pointerdown", (e) => {
    const btn = e.target.closest(".liquid-btn")
    if (!btn || reduce) return
    const r = btn.getBoundingClientRect()
    const d = Math.max(r.width, r.height)
    const s = document.createElement("span")
    s.className = "lb-ripple"
    s.style.width = s.style.height = `${d}px`
    s.style.left = `${e.clientX - r.left - d / 2}px`
    s.style.top = `${e.clientY - r.top - d / 2}px`
    btn.appendChild(s)
    s.addEventListener("animationend", () => s.remove())
  })

  document.addEventListener("pointermove", (e) => {
    const btn = e.target.closest(".liquid-btn")
    if (!btn) return
    const r = btn.getBoundingClientRect()
    btn.style.setProperty("--mx", `${((e.clientX - r.left) / r.width) * 100}%`)
    btn.style.setProperty("--my", `${((e.clientY - r.top) / r.height) * 100}%`)
  })
})()