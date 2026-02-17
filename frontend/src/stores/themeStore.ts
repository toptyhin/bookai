import { create } from 'zustand'

const THEME_KEY = 'theme'

export type Theme = 'light' | 'dark' | 'system'

function getSystemDark(): boolean {
  if (typeof window === 'undefined') return false
  return window.matchMedia('(prefers-color-scheme: dark)').matches
}

function applyToDocument(isDark: boolean) {
  if (typeof document === 'undefined') return
  const root = document.documentElement
  if (isDark) {
    root.classList.add('dark')
  } else {
    root.classList.remove('dark')
  }
}

interface ThemeState {
  theme: Theme
  isDark: boolean
  setTheme: (theme: Theme) => void
}

function getStoredTheme(): Theme {
  if (typeof window === 'undefined') return 'system'
  const stored = localStorage.getItem(THEME_KEY) as Theme | null
  return stored === 'light' || stored === 'dark' || stored === 'system'
    ? stored
    : 'system'
}

export const useThemeStore = create<ThemeState>((set) => ({
  theme: getStoredTheme(),
  isDark: getStoredTheme() === 'dark' || (getStoredTheme() === 'system' && getSystemDark()),

  setTheme: (theme) => {
    localStorage.setItem(THEME_KEY, theme)
    const isDark = theme === 'dark' || (theme === 'system' && getSystemDark())
    applyToDocument(isDark)
    set({ theme, isDark })
  },
}))

export function initTheme() {
  const theme = getStoredTheme()
  const isDark = theme === 'dark' || (theme === 'system' && getSystemDark())
  applyToDocument(isDark)
  useThemeStore.setState({ theme, isDark })

  if (typeof window !== 'undefined') {
    window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => {
      const t = useThemeStore.getState().theme
      if (t === 'system') {
        const dark = getSystemDark()
        applyToDocument(dark)
        useThemeStore.setState({ isDark: dark })
      }
    })
  }
}
