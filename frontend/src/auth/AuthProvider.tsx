import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { ApiError, errorMessage } from '../services/api'
import { getMe, login, logout, type Principal } from '../services/auth'

type Status = 'loading' | 'authenticated' | 'anonymous' | 'unavailable'

interface SessionState {
  user: Principal | null
  status: Status
  error: string | null
}

interface AuthContextValue extends SessionState {
  reload: () => Promise<void>
  signIn: (email: string, password: string) => Promise<void>
  signOut: () => Promise<void>
  updateUser: (user: Principal) => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const queries = useQueryClient()
  const [state, setState] = useState<SessionState>({ user: null, status: 'loading', error: null })
  const generation = useRef(0)
  const current = useRef(state)
  current.current = state

  const reload = useCallback(async () => {
    const revision = ++generation.current
    setState((previous) => previous.user ? previous : { ...previous, status: 'loading', error: null })
    try {
      const user = await getMe()
      if (revision === generation.current) {
        if (current.current.user?.user_id !== user.user_id) queries.clear()
        setState({ user, status: 'authenticated', error: null })
      }
    } catch (error: unknown) {
      if (revision !== generation.current) return
      if (error instanceof ApiError && (error.status === 401 || error.status === 403)) {
        queries.clear()
        setState({ user: null, status: 'anonymous', error: null })
      } else {
        // An outage is not proof that the user signed out. Preserve the identity
        // while the router shows a retryable unavailable state.
        setState((previous) => ({ ...previous, status: 'unavailable', error: errorMessage(error) }))
      }
    }
  }, [queries])

  useEffect(() => {
    void reload()
    const expired = () => {
      ++generation.current
      queries.clear()
      setState({
        user: null,
        status: 'anonymous',
        error: current.current.user ? 'Your session has ended. Sign in again to continue.' : null,
      })
    }
    const focus = () => {
      if (current.current.status === 'authenticated') void reload()
    }
    let channel: BroadcastChannel | null = null
    try {
      if (typeof BroadcastChannel !== 'undefined') channel = new BroadcastChannel('loanquality-session')
    } catch {
      // Focus checks still revalidate sessions when cross-tab messaging is restricted.
    }
    if (channel) channel.onmessage = () => { void reload() }
    window.addEventListener('loanquality:session-expired', expired)
    window.addEventListener('focus', focus)
    return () => {
      ++generation.current
      window.removeEventListener('loanquality:session-expired', expired)
      window.removeEventListener('focus', focus)
      channel?.close()
    }
  }, [reload, queries])

  const signIn = useCallback(async (email: string, password: string) => {
    const result = await login(email, password)
    ++generation.current
    queries.clear()
    setState({ user: result.user, status: 'authenticated', error: null })
  }, [queries])

  const signOut = useCallback(async () => {
    await logout()
    ++generation.current
    queries.clear()
    setState({ user: null, status: 'anonymous', error: null })
  }, [queries])

  const updateUser = useCallback((user: Principal) => {
    // An earlier profile request can finish after a different account signs in
    // in another tab. Never let that stale response replace the current identity.
    setState((previous) => previous.status === 'authenticated' && previous.user?.user_id === user.user_id
      ? { user, status: 'authenticated', error: null } : previous)
  }, [])

  return <AuthContext value={{ ...state, reload, signIn, signOut, updateUser }}>{children}</AuthContext>
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth must be used inside AuthProvider.')
  return context
}
