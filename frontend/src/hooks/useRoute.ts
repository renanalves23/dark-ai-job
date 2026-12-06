import { useCallback, useEffect, useState } from 'react'

export type AppRoutePath = '/' | '/publishing'

function normalizePath(pathname: string): AppRoutePath {
  return pathname.startsWith('/publishing') ? '/publishing' : '/'
}

export function useRoute() {
  const [path, setPath] = useState<AppRoutePath>(() =>
    normalizePath(window.location.pathname),
  )
  const [search, setSearch] = useState<string>(() => window.location.search)

  useEffect(() => {
    const onPopState = () => {
      setPath(normalizePath(window.location.pathname))
      setSearch(window.location.search)
    }
    window.addEventListener('popstate', onPopState)
    return () => window.removeEventListener('popstate', onPopState)
  }, [])

  const navigate = useCallback((to: string) => {
    const url = new URL(to, window.location.origin)
    const nextPath = normalizePath(url.pathname)
    const nextUrl = `${nextPath}${url.search}`
    if (`${window.location.pathname}${window.location.search}` !== nextUrl) {
      window.history.pushState(null, '', nextUrl)
    }
    setPath(nextPath)
    setSearch(url.search)
  }, [])

  return { path, search, navigate }
}
