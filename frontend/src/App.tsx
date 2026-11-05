import { useEffect, useState } from 'react'
import { api } from './api'
import Artists from './pages/Artists'
import Home from './pages/Home'
import Releases from './pages/Releases'
import Review from './pages/Review'
import Settings from './pages/Settings'
import { usePoll } from './ui'

const PAGES = [
  ['home', 'Home'],
  ['artists', 'Artisti'],
  ['review', 'Revisione'],
  ['releases', 'Release'],
  ['settings', 'Impostazioni'],
] as const

const fromHash = () => {
  const h = window.location.hash.replace('#', '')
  return PAGES.some(([k]) => k === h) ? h : 'home'
}

export default function App() {
  const [page, setPage] = useState(fromHash())
  const go = (p: string) => { window.location.hash = p }
  useEffect(() => {
    const h = () => setPage(fromHash())
    window.addEventListener('hashchange', h)
    return () => window.removeEventListener('hashchange', h)
  }, [])
  const { data: pending, error: connError } = usePoll(() => api<unknown[]>('/tracks?status=awaiting_review&limit=500'), 5000)

  return (
    <div className="mx-auto max-w-4xl px-4 pb-16">
      <header className="sticky top-0 z-10 -mx-4 mb-6 border-b border-slate-200 bg-slate-50/90 px-4 py-3 backdrop-blur">
        <nav className="flex flex-wrap items-center gap-1">
          <span className="mr-3 font-bold tracking-tight">AGMS</span>
          {PAGES.map(([k, label]) => (
            <button
              key={k}
              onClick={() => go(k)}
              className={`rounded-lg px-3 py-1.5 text-sm font-medium ${page === k ? 'bg-indigo-600 text-white' : 'text-slate-600 hover:bg-slate-200'}`}
            >
              {label}
              {k === 'review' && (pending?.length ?? 0) > 0 && (
                <span className="ml-1.5 rounded-full bg-rose-500 px-1.5 py-0.5 text-xs text-white">{pending!.length}</span>
              )}
            </button>
          ))}
        </nav>
      </header>
      {connError && (
        <div className="mb-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-900 ring-1 ring-rose-200">
          Connessione al server persa: {connError}
        </div>
      )}
      {page === 'home' && <Home go={go} />}
      {page === 'artists' && <Artists go={go} />}
      {page === 'review' && <Review />}
      {page === 'releases' && <Releases />}
      {page === 'settings' && <Settings />}
    </div>
  )
}
