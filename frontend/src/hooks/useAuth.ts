import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import * as api from '@/lib/api'
import { useAuthStore } from '@/stores/authStore'

export const ME_QUERY_KEY = ['me'] as const

export function useMeQuery() {
  const token = useAuthStore((s) => s.token)
  return useQuery({
    queryKey: ME_QUERY_KEY,
    queryFn: api.fetchMe,
    enabled: !!token,
  })
}

export function useLoginMutation() {
  const setToken = useAuthStore((s) => s.setToken)
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ email, password }: { email: string; password: string }) =>
      api.login(email, password),
    onSuccess: (data) => {
      setToken(data.access_token)
      queryClient.invalidateQueries({ queryKey: ME_QUERY_KEY })
    },
  })
}

export function useRegisterMutation() {
  const setToken = useAuthStore((s) => s.setToken)
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: async ({
      email,
      password,
    }: {
      email: string
      password: string
    }) => {
      await api.register(email, password)
      return api.login(email, password)
    },
    onSuccess: (data) => {
      setToken(data.access_token)
      queryClient.invalidateQueries({ queryKey: ME_QUERY_KEY })
    },
  })
}

export function useAuth() {
  const token = useAuthStore((s) => s.token)
  const storeLogout = useAuthStore((s) => s.logout)
  const queryClient = useQueryClient()
  const meQuery = useMeQuery()

  const isAuthenticated = !!token && meQuery.isSuccess
  const isLoading = !!token && meQuery.isLoading

  const logout = () => {
    queryClient.removeQueries({ queryKey: ME_QUERY_KEY })
    storeLogout()
  }

  return {
    token,
    user: meQuery.data ?? null,
    isAuthenticated,
    isLoading,
    isError: meQuery.isError,
    logout,
    meQuery,
  }
}
