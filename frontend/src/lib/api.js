async function request(path, options = {}) {
  const res = await fetch(path, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    throw new Error(data.detail || `Request failed (${res.status})`)
  }
  return data
}

export const api = {
  getDashboard: () => request('/api/dashboard'),
  getPortfolio: () => request('/api/portfolio'),
  importPortfolioCsv: (csvText) =>
    request('/api/portfolio/import-csv', {
      method: 'POST',
      body: JSON.stringify({ csv_text: csvText }),
    }),
  getWatchlist: () => request('/api/watchlist'),
  addWatchlistItem: (item) =>
    request('/api/watchlist', {
      method: 'POST',
      body: JSON.stringify(item),
    }),
  removeWatchlistItem: (symbol) =>
    request(`/api/watchlist/${encodeURIComponent(symbol)}`, { method: 'DELETE' }),
  getNews: (scope) =>
    request(`/api/news${scope ? `?scope=${encodeURIComponent(scope)}` : ''}`),
  getJournal: () => request('/api/journal'),
  snapshotJournal: () => request('/api/journal/snapshot', { method: 'POST' }),
  getBrokers: () => request('/api/brokers'),
}

export function fmtINR(value, digits = 0) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—'
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: digits,
    minimumFractionDigits: digits,
  }).format(Number(value))
}

export function fmtPct(value, showSign = true) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—'
  const n = Number(value)
  const sign = showSign && n > 0 ? '+' : ''
  return `${sign}${n.toFixed(1)}%`
}
