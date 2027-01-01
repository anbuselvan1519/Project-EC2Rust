import React, { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { api, clearStoredToken, getStoredToken, setStoredToken } from '../api/client'
import type { User } from '../types'

interface AuthContextValue {
  user: User | null
  loading: boolean
  login: (email: string, password: string, remember?: boolean) => Promise<void>
  register: (username: string, email: string, password: string, institution?: string) => Promise<void>
  acceptToken: (token: string) => Promise<void>
  logout: () => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)

  const loadMe = useCallback(async () => {
    const token = getStoredToken()
    if (!token) {
      setUser(null)
      setLoading(false)
      return
    }
    try {
      const profile = await api.me()
      setUser(profile)
    } catch {
      clearStoredToken()
      setUser(null)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadMe()
  }, [loadMe])

  const login = async (email: string, password: string, remember = true) => {
    const res = await api.login({ email, password })
    setStoredToken(res.access_token, remember)
    setUser(res.user)
  }

  const register = async (username: string, email: string, password: string, institution?: string) => {
    const res = await api.register({ username, email, password, institution })
    setStoredToken(res.access_token, true)
    setUser(res.user)
  }

  const acceptToken = async (token: string) => {
    setStoredToken(token, true)
    const profile = await api.me()
    setUser(profile)
  }

  const logout = () => {
    clearStoredToken()
    setUser(null)
  }

  return (
    <AuthContext.Provider value={{ user, loading, login, register, acceptToken, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
