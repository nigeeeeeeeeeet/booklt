import { useEffect, useState } from "react"
import { createRoot } from "react-dom/client"
import { PasswordStrength, defaultPasswordRules, type PasswordRule } from "@/components/ui/password-strength"

const UK_LABELS: Record<string, string> = {
  length: "Щонайменше 12 символів",
  case: "Великі та малі літери",
  digit: "Цифра",
  symbol: "Спецсимвол",
}

const RULES: readonly PasswordRule[] = defaultPasswordRules.map((r) => ({
  ...r,
  label: UK_LABELS[r.id] ?? r.label,
}))

const LABELS = ["Порожній", "Слабкий", "Середній", "Добрий", "Сильний"] as const

function BoundStrength({ input }: { input: HTMLInputElement }) {
  const [value, setValue] = useState(input.value)
  useEffect(() => {
    const onInput = () => setValue(input.value)
    input.addEventListener("input", onInput)
    return () => input.removeEventListener("input", onInput)
  }, [input])
  return (
    <PasswordStrength
      value={value}
      rules={RULES}
      labels={LABELS}
      guessableLabel="Часто підбирають"
    />
  )
}

export function mountPasswordStrength(el: HTMLElement, input: HTMLInputElement) {
  createRoot(el).render(<BoundStrength input={input} />)
}