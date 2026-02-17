import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth, useLoginMutation } from '@/hooks/useAuth'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'

export function LoginPage() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const { isAuthenticated } = useAuth()
  const loginMutation = useLoginMutation()
  const navigate = useNavigate()

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    try {
      await loginMutation.mutateAsync({ email, password })
      navigate('/', { replace: true })
    } catch {
      // Error is shown via loginMutation.error
    }
  }

  if (isAuthenticated) {
    navigate('/', { replace: true })
    return null
  }

  const error = loginMutation.isError
    ? loginMutation.error instanceof Error
      ? loginMutation.error.message
      : 'Ошибка входа'
    : null

  return (
    <div className="flex min-h-screen items-center justify-center p-4">
      <Card className="w-full max-w-sm">
        <CardHeader>
          <CardTitle>Вход</CardTitle>
          <CardDescription>Введите email и пароль</CardDescription>
        </CardHeader>
        <form onSubmit={handleSubmit}>
          <CardContent className="space-y-4">
            {error && (
              <p className="text-destructive text-sm" role="alert">
                {error}
              </p>
            )}
            <Input
              type="email"
              placeholder="Email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              autoComplete="email"
            />
            <Input
              type="password"
              placeholder="Пароль"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              autoComplete="current-password"
            />
          </CardContent>
          <CardFooter className="flex flex-col gap-2 mt-4">
            <Button type="submit" className="w-full" disabled={loginMutation.isPending}>
              Войти
            </Button>
            <Link to="/register" className="text-muted-foreground text-sm hover:underline">
              Нет аккаунта? Регистрация
            </Link>
          </CardFooter>
        </form>
      </Card>
    </div>
  )
}
