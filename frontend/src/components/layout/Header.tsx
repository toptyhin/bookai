import { Link, useNavigate } from 'react-router-dom'
import { Moon, Sun } from 'lucide-react'
import { useAuth } from '@/hooks/useAuth'
import { useThemeStore } from '@/stores/themeStore'
import { Button } from '@/components/ui/button'

export function Header() {
  const navigate = useNavigate()
  const { isAuthenticated, user, logout } = useAuth()
  const { isDark, setTheme } = useThemeStore()

  const handleLogout = () => {
    logout()
    navigate('/login', { replace: true })
  }

  const toggleTheme = () => {
    setTheme(isDark ? 'light' : 'dark')
  }

  return (
    <header className="sticky top-0 z-50 w-full border-b border-border bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/60">
      <div className="container flex h-14 items-center justify-between px-4">
        <Link to="/" className="font-semibold text-foreground hover:text-foreground/90">
          BookAI
        </Link>
        <nav className="flex items-center gap-2">
          {isAuthenticated && (
            <Link to="/">
              <Button variant="ghost" size="sm">
                Дашборд
              </Button>
            </Link>
          )}
          <Button
            variant="ghost"
            size="icon"
            onClick={toggleTheme}
            aria-label={isDark ? 'Светлая тема' : 'Тёмная тема'}
          >
            {isDark ? (
              <Sun className="size-4" />
            ) : (
              <Moon className="size-4" />
            )}
          </Button>
          {isAuthenticated ? (
            <div className="flex items-center gap-2">
              <span className="text-muted-foreground text-sm max-w-[140px] truncate">
                {user?.email}
              </span>
              <Button variant="outline" size="sm" onClick={handleLogout}>
                Выйти
              </Button>
            </div>
          ) : (
            <>
              <Link to="/login">
                <Button variant="ghost" size="sm">
                  Вход
                </Button>
              </Link>
              <Link to="/register">
                <Button size="sm">Регистрация</Button>
              </Link>
            </>
          )}
        </nav>
      </div>
    </header>
  )
}
