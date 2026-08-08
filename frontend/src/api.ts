import axios from 'axios'

const ACCESS_TOKEN_KEY = 'tiktok_pulse_access_token'

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || undefined,
  timeout: 15000,
  withCredentials: true,
})

api.interceptors.request.use((config) => {
  if (typeof window !== 'undefined') {
    const token = window.localStorage.getItem(ACCESS_TOKEN_KEY)
    if (token) config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

export interface TikTokVideo {
  id: string
  title: string
  description: string
  author_name: string
  author_username: string
  author_avatar: string
  play_count: number
  like_count: number
  comment_count: number
  share_count: number
  save_count: number
  duration: number
  cover_url: string
  video_url?: string
  music_title: string
  hashtags: string
  region: string
  platform: string
  category: string
  create_time?: string
  crawled_at: string
  created_at?: string
}

export interface DashboardStats {
  total_videos: number
  total_plays: number
  avg_plays: number
  avg_likes: number
  unique_authors: number
  regions: number
  latest_crawled_at?: string | null
  platforms?: Record<string, number>
}

export interface MarketTrendPoint {
  date: string
  plays: number
  likes: number
  videos: number
}

export interface MarketBreakdownItem {
  name: string
  value: number
  videos: number
}

export interface Creator {
  rank: number
  name: string
  videos: number
  total_plays: number
  avg_plays: number
  category: string
}

export interface Opportunity {
  type: string
  title: string
  video_count: number
  total_plays: number
  avg_plays: number
  change: string
  like_rate?: number | null
  growth_rate?: number | null
  data_freshness?: string | null
  source?: string
}

export interface EventItem {
  id: string
  title: string
  description: string
  event_type: string
  starts_at: string
  source_url: string
  source_type?: string
  source?: string
  data_freshness?: string | null
}

export interface Watchlist {
  id: string
  name: string
  item_count: number
  created_at: string
}

export interface ScrapeJob {
  id: string
  mode: 'trending' | 'search'
  region: string
  keyword: string
  count: number
  state: 'queued' | 'running' | 'completed' | 'failed' | 'canceled' | 'paused'
  error?: string | null
  result_count: number
  started_at?: string | null
  finished_at?: string | null
  resume_at?: string | null
  governance_reason?: string | null
  created_at: string
}

export interface ScrapeJobResponse {
  job_id: string
  state: ScrapeJob['state']
  queue: string
  mode?: ScrapeJob['mode']
  region?: string
  keyword?: string | null
}

export interface WatchlistItemResponse {
  watchlist_id: string
  video_id: string
}

export interface AuthResponse {
  access_token: string
  token_type: string
  user: { id: string; email: string; display_name: string }
  workspaces: Array<{ id: string; name: string; role: string }>
}

export interface WorkspaceMember {
  workspace_id: string
  user_id: string
  email: string
  display_name: string
  role: 'owner' | 'admin' | 'member'
  created_at: string
}

export interface WorkspaceInvitation {
  id: string
  workspace_id: string
  email: string
  role: 'admin' | 'member'
  expires_at: string
  accepted_at?: string | null
  invite_token?: string | null
}

export const setAccessToken = (token: string | null) => {
  if (typeof window === 'undefined') return
  if (token) window.localStorage.setItem(ACCESS_TOKEN_KEY, token)
  else window.localStorage.removeItem(ACCESS_TOKEN_KEY)
}

export const getAccessToken = () =>
  typeof window === 'undefined' ? null : window.localStorage.getItem(ACCESS_TOKEN_KEY)

export const getApiErrorMessage = (error: unknown, fallback = '请求失败，请稍后重试') => {
  if (axios.isAxiosError(error)) {
    const payload = error.response?.data as { error?: { message?: string }; detail?: string } | undefined
    return payload?.error?.message || payload?.detail || fallback
  }
  return fallback
}

export const getTrending = (region = '', limit = 50, offset = 0) =>
  api.get<{ videos: TikTokVideo[]; total: number }>('/api/videos/trending', { params: { region, limit, offset } })

export const searchVideos = (q: string, limit = 50, offset = 0) =>
  api.get<{ videos: TikTokVideo[]; total: number }>('/api/videos/search', { params: { q, limit, offset } })

export const getStats = () => api.get<DashboardStats>('/api/dashboard/summary')
export const getDashboardSummary = getStats

export const getMarketTrends = (category = '', granularity: 'day' | 'week' | 'month' = 'day') =>
  api.get<{ points: MarketTrendPoint[]; category: string; granularity: string }>('/api/markets/trends', {
    params: { category, granularity },
  })

export const getMarketBreakdown = (view: 'category' | 'creator' = 'category') =>
  api.get<{ view: string; items: MarketBreakdownItem[] }>('/api/markets/breakdown', { params: { view } })

export const getCreators = (limit = 20) => api.get<{ items: Creator[] }>('/api/creators', { params: { limit } })
export const getOpportunities = (limit = 30, category = '') => api.get<{ items: Opportunity[]; category: string }>('/api/opportunities', { params: { limit, category } })
export const getEvents = (limit = 30) => api.get<{ items: EventItem[] }>('/api/events', { params: { limit } })

export const triggerScrape = (mode = 'trending', region = 'US', keyword = '', count = 30) =>
  api.post<ScrapeJobResponse>('/api/scraper/run', { mode, region, keyword, count })
export const getScrapeJobs = (limit = 30) => api.get<{ jobs: ScrapeJob[] }>('/api/scraper/jobs', { params: { limit } })
export const getScrapeJob = (jobId: string) => api.get<ScrapeJob>(`/api/scraper/jobs/${jobId}`)
export const cancelScrapeJob = (jobId: string) => api.post<ScrapeJob>(`/api/scraper/jobs/${jobId}/cancel`)
export const retryScrapeJob = (job: Pick<ScrapeJob, 'mode' | 'region' | 'keyword' | 'count'>) =>
  triggerScrape(job.mode, job.region, job.keyword, job.count)

export const getWatchlists = () => api.get<{ items: Watchlist[] }>('/api/watchlists')
export const createWatchlist = (name: string) => api.post<Watchlist>('/api/watchlists', { name })
export const getWatchlistItems = (watchlistId: string) =>
  api.get<{ items: TikTokVideo[] }>(`/api/watchlists/${watchlistId}/items`)
export const addWatchlistItem = (watchlistId: string, videoId: string) =>
  api.post<WatchlistItemResponse>(`/api/watchlists/${watchlistId}/items`, { video_id: videoId })
export const removeWatchlistItem = (watchlistId: string, videoId: string) =>
  api.delete(`/api/watchlists/${watchlistId}/items/${encodeURIComponent(videoId)}`)

export const login = (email: string, password: string) =>
  api.post<AuthResponse>('/api/auth/login', { email, password }).then((response) => {
    setAccessToken(response.data.access_token)
    return response
  })

export const register = (email: string, password: string, displayName: string) =>
  api.post<AuthResponse>('/api/auth/register', { email, password, display_name: displayName }).then((response) => {
    setAccessToken(response.data.access_token)
    return response
  })

export const logout = () => api.post('/api/auth/logout').finally(() => setAccessToken(null))
export const refreshSession = () =>
  api.post<AuthResponse>('/api/auth/refresh').then((response) => {
    setAccessToken(response.data.access_token)
    return response
  })

export const getWorkspaceMembers = (workspaceId: string) =>
  api.get<{ items: WorkspaceMember[] }>(`/api/workspaces/${workspaceId}/members`)

export const updateWorkspaceMemberRole = (workspaceId: string, memberId: string, role: 'admin' | 'member') =>
  api.patch<WorkspaceMember>(`/api/workspaces/${workspaceId}/members/${memberId}`, { role })

export const inviteWorkspaceMember = (workspaceId: string, email: string, role: 'admin' | 'member' = 'member') =>
  api.post<WorkspaceInvitation>(`/api/workspaces/${workspaceId}/invitations`, { email, role })

export const getCurrentSession = () =>
  api.get<{ user: AuthResponse['user']; workspaces: AuthResponse['workspaces'] }>('/api/auth/me')

export const isUnauthorizedError = (error: unknown) =>
  axios.isAxiosError(error) && error.response?.status === 401

export const isNotFoundError = (error: unknown) =>
  axios.isAxiosError(error) && error.response?.status === 404

let refreshPromise: Promise<string | null> | null = null

api.interceptors.response.use(undefined, async (error) => {
  const request = error.config as (typeof error.config & { _retry?: boolean }) | undefined
  const isAuthRequest = typeof request?.url === 'string' && request.url.includes('/api/auth/')
  if (error.response?.status !== 401 || !request || request._retry || isAuthRequest || !getAccessToken()) {
    return Promise.reject(error)
  }
  request._retry = true
  refreshPromise ??= refreshSession()
    .then(() => getAccessToken())
    .catch(() => {
      setAccessToken(null)
      return null
    })
    .finally(() => { refreshPromise = null })
  const token = await refreshPromise
  if (!token) return Promise.reject(error)
  request.headers.Authorization = `Bearer ${token}`
  return api(request)
})
