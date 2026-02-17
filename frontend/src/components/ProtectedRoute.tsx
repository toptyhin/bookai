import { useEffect } from 'react'
import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '@/hooks/useAuth'

export function ProtectedRoute() {
  const { token, isLoading, isError, logout } = useAuth()
  const location = useLocation()

  useEffect(() => {
    if (token && isError) {
      logout()
    }
  }, [token, isError, logout])

  if (!token) {
    return <Navigate to="/login" state={{ from: location }} replace />
  }

  if (isLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <p className="text-muted-foreground">Загрузка...</p>
      </div>
    )
  }

  if (isError) {
    return null
  }

  return <Outlet />
}
