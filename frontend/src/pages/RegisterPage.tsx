import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth, useRegisterMutation } from '@/hooks/useAuth'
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

export function RegisterPage() {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const { isAuthenticated } = useAuth()
  const registerMutation = useRegisterMutation()
  const navigate = useNavigate()

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    try {
      await registerMutation.mutateAsync({ email, password })
      navigate('/', { replace: true })
    } catch {
      // Error is shown via registerMutation.error
    }
  }

  if (isAuthenticated) {
    navigate('/', { replace: true })
    return null
  }

  const error = registerMutation.isError
    ? registerMutation.error instanceof Error
      ? registerMutation.error.message
      : 'Ошибка регистрации'
    : null

  return (
    <div className="flex min-h-screen items-center justify-center p-4">
      <Card className="w-full max-w-sm">
        <CardHeader>
          <CardTitle>Регистрация</CardTitle>
          <CardDescription>Создайте аккаунт (пароль не менее 8 символов)</CardDescription>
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
              minLength={8}
              autoComplete="new-password"
            />
          </CardContent>
          <CardFooter className="flex flex-col gap-2">
            <Button type="submit" className="w-full" disabled={registerMutation.isPending}>
              Зарегистрироваться
            </Button>
            <Link to="/login" className="text-muted-foreground text-sm hover:underline">
              Уже есть аккаунт? Вход
            </Link>
          </CardFooter>
        </form>
      </Card>
    </div>
  )
}
