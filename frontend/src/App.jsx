import React, { useEffect, useState, useCallback } from 'react'
import {
  LayoutDashboard,
  ListChecks,
  Briefcase,
  Newspaper,
  BookOpenCheck,
  Plug,
  RefreshCw,
  ShieldCheck,
} from 'lucide-react'
import { api } from './lib/api.js'
import { OverviewTab } from './components/OverviewTab.jsx'
import { WatchlistTab } from './components/WatchlistTab.jsx'
import { PortfolioTab } from './components/PortfolioTab.jsx'
import { NewsTab } from './components/NewsTab.jsx'
import { JournalTab } from './components/JournalTab.jsx'
import { BrokersTab } from './components/BrokersTab.jsx'
import { StockDetailDrawer } from './components/StockDetailDrawer.jsx'

const NAV = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'watchlist', label: 'Watchlist Advisor', icon: ListChecks },
  { id: 'portfolio', label: 'Portfolio', icon: Briefcase },
  { id: 'news', label: 'Local & Global News', icon: Newspaper },
  { id: 'journal', label: 'Advice Journal', icon: BookOpenCheck },
  { id: 'brokers', label: 'Brokers (Read-Only)', icon: Plug },
]

export default function App() {
  const [tab, setTab] = useState('overview')
  const [dashboard, setDashboard] = useState(null)
  const [portfolio, setPortfolio] = useState(null)
  const [news, setNews] = useState([])
  const [journal, setJournal] = useState([])
  const [brokers, setBrokers] = useState(null)
  const [selectedCard, setSelectedCard] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [autoRefreshSec, setAutoRefreshSec] = useState(0)

  const loadAll = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [d, p, n, j, b] = await Promise.all([
        api.getDashboard(),
        api.getPortfolio(),
        api.getNews(),
        api.getJournal(),
        api.getBrokers(),
      ])
      setDashboard(d)
      setPortfolio(p)
      setNews(n.news || [])
      setJournal(j.entries || [])
      setBrokers(b)
      if (selectedCard) {
        const updated = (d.cards || []).find((c) => c.symbol === selectedCard.symbol)
        if (updated) setSelectedCard(updated)
      }
    } catch (err) {
      setError(err.message || 'Could not reach backend API on http://127.0.0.1:8765')
    } finally {
      setLoading(false)
    }
  }, [selectedCard?.symbol])

  useEffect(() => {
    loadAll()
  }, [])

  useEffect(() => {
    if (!autoRefreshSec) return undefined
    const id = setInterval(() => {
      loadAll()
    }, autoRefreshSec * 1000)
    return () => clearInterval(id)
  }, [autoRefreshSec, loadAll])

  return (
    <div className="flex min-h-screen bg-ink text-slate-100">
      {/* Sidebar */}
      <aside className="hidden w-64 flex-col border-r border-line bg-panel lg:flex">
        <div className="border-b border-line px-5 py-4">
          <div className="text-base font-bold tracking-tight text-white">India Advisory Desk</div>
          <div className="mt-1 inline-flex items-center gap-1 rounded bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold text-emerald-300">
            <ShieldCheck className="h-3 w-3" /> READ-ONLY • NO AUTO ORDERS
          </div>
        </div>
        <nav className="flex-1 space-y-1 p-3">
          {NAV.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              onClick={() => setTab(id)}
              className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition ${
                tab === id
                  ? 'bg-sky-500/15 text-sky-300'
                  : 'text-slate-400 hover:bg-card hover:text-white'
              }`}
            >
              <Icon className="h-4 w-4" />
              {label}
            </button>
          ))}
        </nav>
        <div className="border-t border-line p-4 text-[11px] text-slate-500">
          Personal research & timing support only. Not registered investment advice.
        </div>
      </aside>

      {/* Main */}
      <div className="flex flex-1 flex-col">
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-line bg-panel/80 px-6 py-3.5 backdrop-blur">
          <div className="flex items-center gap-3">
            <h1 className="text-lg font-semibold text-white">
              {NAV.find((n) => n.id === tab)?.label}
            </h1>
            {dashboard?.meta?.data_mode === 'demo' && (
              <span className="rounded-md border border-amber-500/40 bg-amber-500/15 px-2 py-0.5 text-[11px] font-semibold text-amber-300">
                SIMULATED DEMO DATA
              </span>
            )}
            {dashboard?.meta?.data_mode === 'live' && (
              <span className="rounded-md border border-emerald-500/40 bg-emerald-500/15 px-2 py-0.5 text-[11px] font-semibold text-emerald-300">
                LIVE DATA • NSE + Screener + yfinance + RSS
              </span>
            )}
          </div>
          <button
            onClick={loadAll}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-card px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-sky-500/50 hover:text-white disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        </header>

        {/* Mobile nav */}
        <div className="flex gap-2 overflow-x-auto border-b border-line bg-panel px-4 py-2 lg:hidden">
          {NAV.map(({ id, label }) => (
            <button
              key={id}
              onClick={() => setTab(id)}
              className={`whitespace-nowrap rounded-md px-2.5 py-1 text-xs font-medium ${
                tab === id ? 'bg-sky-500/20 text-sky-300' : 'text-slate-400'
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        <main className="flex-1 p-6">
          {error && (
            <div className="mb-4 rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-200">
              {error}
              <div className="mt-1 text-xs text-rose-200/80">
                Start the backend with: <code className="rounded bg-black/30 px-1.5 py-0.5">python3 -m backend.dev_server</code>
              </div>
            </div>
          )}

          {!dashboard && loading ? (
            <div className="flex h-64 items-center justify-center text-sm text-slate-400">
              Running 6-gate analysis on your watchlist...
            </div>
          ) : (
            dashboard && (
              <>
                {tab === 'overview' && (
                  <OverviewTab
                    dashboard={dashboard}
                    onSelectCard={setSelectedCard}
                    autoRefreshSec={autoRefreshSec}
                    onAutoRefreshChange={setAutoRefreshSec}
                  />
                )}
                {tab === 'watchlist' && (
                  <WatchlistTab
                    cards={dashboard.cards}
                    onSelectCard={setSelectedCard}
                    onRefresh={loadAll}
                  />
                )}
                {tab === 'portfolio' && portfolio && (
                  <PortfolioTab portfolio={portfolio} onRefresh={loadAll} />
                )}
                {tab === 'news' && <NewsTab news={news} />}
                {tab === 'journal' && <JournalTab entries={journal} onRefresh={loadAll} />}
                {tab === 'brokers' && <BrokersTab brokers={brokers} />}
              </>
            )
          )}
        </main>
      </div>

      <StockDetailDrawer card={selectedCard} onClose={() => setSelectedCard(null)} />
    </div>
  )
}
