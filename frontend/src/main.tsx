import type { ReactNode } from "react"
import { createRoot } from "react-dom/client"
import { BookMarked, CalendarDays, PlusCircle } from "lucide-react"
import { LiquidNavbar, NimbusIcons, type LiquidNavItem, type NimbusFx } from "@/components/ui/liquid-glass-navbar"
import Demo from "@/components/liquid-glass-navbar-demo"
import "./index.css"

type NavData = {
  items: { label: string; href: string; icon: string; fx: NimbusFx; active?: boolean }[]
}

const ICONS: Record<string, ReactNode> = {
  home: NimbusIcons.home,
  calendar: <CalendarDays size={18} strokeWidth={1.8} aria-hidden="true" />,
  plus: <PlusCircle size={18} strokeWidth={1.8} aria-hidden="true" />,
  bookings: <BookMarked size={18} strokeWidth={1.8} aria-hidden="true" />,
}

const mount = document.getElementById("liquid-nav-root")
const dataEl = document.getElementById("liquid-nav-data")

const toItems = (data: NavData): LiquidNavItem[] =>
  data.items.map((it) => ({ label: it.label, href: it.href, icon: ICONS[it.icon], fx: it.fx }))

declare global {
  interface Window {
    /** Викликається transitions.js після переходу між сторінками без перезавантаження (PJAX). */
    __liquidNav?: { sync: (data: NavData) => void }
  }
}

if (mount && dataEl?.textContent) {
  const data = JSON.parse(dataEl.textContent) as NavData
  const root = createRoot(mount)
  let items = toItems(data)
  let active = Math.max(0, data.items.findIndex((it) => it.active))
  // Панель живе між переходами: крапля пливе до пункту одразу при кліку (onChange),
  // а після завантаження нової сторінки sync() ставить правильний активний пункт.
  const draw = () =>
    root.render(
      <LiquidNavbar
        tone="dark"
        items={items}
        active={active}
        onChange={(i) => {
          active = i
          draw()
        }}
      />,
    )
  draw()
  window.__liquidNav = {
    sync(next) {
      items = toItems(next)
      active = Math.max(0, next.items.findIndex((it) => it.active))
      draw()
    },
  }
} else {
  createRoot(document.getElementById("root")!).render(<Demo />)
}

const pwInput = document.getElementById("id_password1") as HTMLInputElement | null
const pwMount = document.getElementById("password-strength-root")
if (pwInput && pwMount) {
  void import("./password-strength-mount").then((m) => m.mountPasswordStrength(pwMount, pwInput))
}