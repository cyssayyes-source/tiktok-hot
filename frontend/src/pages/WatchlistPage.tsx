import { useCallback, useEffect, useState } from 'react'
import { Bookmark, Plus, Trash2 } from 'lucide-react'
import { Link } from 'react-router-dom'
import { VideoDetailModal } from '@/components/VideoDetailModal'
import {
  createWatchlist,
  getApiErrorMessage,
  getWatchlistItems,
  getWatchlists,
  isUnauthorizedError,
  removeWatchlistItem,
} from '@/api'
import type { TikTokVideo, Watchlist } from '@/api'

export function WatchlistPage() {
  const [lists, setLists] = useState<Watchlist[]>([])
  const [items, setItems] = useState<TikTokVideo[]>([])
  const [activeId, setActiveId] = useState('')
  const [loading, setLoading] = useState(true)
  const [itemsLoading, setItemsLoading] = useState(false)
  const [creating, setCreating] = useState(false)
  const [removingId, setRemovingId] = useState('')
  const [authRequired, setAuthRequired] = useState(false)
  const [error, setError] = useState('')
  const [selectedVideo, setSelectedVideo] = useState<TikTokVideo | null>(null)

  const loadItems = useCallback(async (watchlistId: string) => {
    setItemsLoading(true)
    try {
      const response = await getWatchlistItems(watchlistId)
      setItems(response.data.items)
    } catch (loadError) {
      if (isUnauthorizedError(loadError)) setAuthRequired(true)
      setError(getApiErrorMessage(loadError, '清单内容加载失败'))
      setItems([])
    } finally {
      setItemsLoading(false)
    }
  }, [])

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    setAuthRequired(false)
    try {
      const response = await getWatchlists()
      const nextLists = response.data.items
      setLists(nextLists)
      const firstList = nextLists[0]
      if (firstList) {
        setActiveId(firstList.id)
        await loadItems(firstList.id)
      } else {
        setActiveId('')
        setItems([])
      }
    } catch (loadError) {
      if (isUnauthorizedError(loadError)) setAuthRequired(true)
      setError(getApiErrorMessage(loadError, '选品清单加载失败'))
    } finally {
      setLoading(false)
    }
  }, [loadItems])

  useEffect(() => { void load() }, [load])

  const addList = async () => {
    setCreating(true)
    setError('')
    try {
      const response = await createWatchlist(`选品清单 ${lists.length + 1}`)
      setLists((current) => [...current, response.data])
      setActiveId(response.data.id)
      setItems([])
    } catch (createError) {
      if (isUnauthorizedError(createError)) setAuthRequired(true)
      setError(getApiErrorMessage(createError, '创建清单失败'))
    } finally {
      setCreating(false)
    }
  }

  const selectList = async (watchlistId: string) => {
    setActiveId(watchlistId)
    setError('')
    await loadItems(watchlistId)
  }

  const removeItem = async (videoId: string) => {
    if (!activeId || removingId) return
    setRemovingId(videoId)
    setError('')
    try {
      await removeWatchlistItem(activeId, videoId)
      setItems((current) => current.filter((item) => item.id !== videoId))
      setLists((current) => current.map((list) => list.id === activeId ? { ...list, item_count: Math.max(0, list.item_count - 1) } : list))
    } catch (removeError) {
      if (isUnauthorizedError(removeError)) setAuthRequired(true)
      setError(getApiErrorMessage(removeError, '移除视频失败'))
    } finally {
      setRemovingId('')
    }
  }

  return (
    <section className="min-w-0 space-y-5 pb-12">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-gray-900">选品清单</h1>
          <p className="mt-1 text-sm text-gray-500">集中保存值得复盘和跟进的 TikTok 视频。</p>
        </div>
        <button type="button" onClick={() => void addList()} disabled={creating || authRequired} className="inline-flex h-9 items-center gap-2 rounded-lg bg-brand px-3 text-sm font-medium text-white hover:bg-brand/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand disabled:cursor-not-allowed disabled:opacity-50">
          <Plus className="size-4" aria-hidden="true" />
          {creating ? '创建中' : '新建清单'}
        </button>
      </div>

      {authRequired && <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800" role="alert">请先<Link className="mx-1 font-semibold underline" to="/login?next=/app/discover/watchlist">登录</Link>后使用选品清单。</div>}
      {error && !authRequired && <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">{error}</div>}

      {loading ? (
        <div className="h-52 animate-pulse rounded-2xl border border-gray-100 bg-white/70" aria-label="加载选品清单" aria-busy="true" />
      ) : lists.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-gray-200 bg-white/60 px-5 py-14 text-center">
          <Bookmark className="mx-auto size-7 text-gray-300" aria-hidden="true" />
          <p className="mt-3 text-sm text-gray-600">还没有选品清单</p>
          <p className="mt-1 text-xs text-gray-400">从趋势视频点击“加入清单”时，也会自动创建默认清单。</p>
          <button type="button" onClick={() => void addList()} disabled={creating || authRequired} className="mt-4 inline-flex h-9 items-center gap-2 rounded-lg border border-brand/30 px-3 text-sm font-medium text-brand hover:bg-brand/5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand disabled:opacity-50">
            <Plus className="size-4" aria-hidden="true" />新建第一张清单
          </button>
        </div>
      ) : (
        <>
          <div className="scrollbar-hide flex min-w-0 gap-2 overflow-x-auto border-b border-gray-200 pb-2" role="tablist" aria-label="选品清单">
            {lists.map((list) => (
              <button type="button" role="tab" aria-selected={activeId === list.id} key={list.id} onClick={() => void selectList(list.id)} className={`shrink-0 rounded-full px-3 py-1.5 text-xs font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand ${activeId === list.id ? 'bg-gray-900 text-white' : 'bg-gray-100 text-gray-600 hover:bg-gray-200'}`}>
                {list.name}<span className="ml-1 opacity-60">{list.item_count}</span>
              </button>
            ))}
          </div>

          {itemsLoading ? (
            <div className="h-52 animate-pulse rounded-2xl bg-white/70" aria-label="加载清单内容" aria-busy="true" />
          ) : items.length === 0 ? (
            <div className="rounded-2xl border border-gray-100 bg-white/80 px-5 py-14 text-center shadow-sm">
              <Bookmark className="mx-auto size-7 text-gray-300" aria-hidden="true" />
              <p className="mt-3 text-sm text-gray-500">当前清单还没有视频</p>
              <Link to="/app/discover/overview/pulse" className="mt-2 inline-block text-sm font-medium text-brand focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand">去查看趋势</Link>
            </div>
          ) : (
            <div className="grid min-w-0 grid-cols-1 gap-3 md:grid-cols-2">
              {items.map((item) => (
                <article key={item.id} className="flex min-w-0 gap-3 rounded-2xl border border-gray-100 bg-white/80 p-3 shadow-sm">
                  <button type="button" onClick={() => setSelectedVideo(item)} aria-haspopup="dialog" aria-label={`查看${item.title || item.description || '视频'}详情`} className="size-16 shrink-0 overflow-hidden rounded-xl bg-gray-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand focus-visible:ring-offset-2">
                    {item.cover_url ? <img src={item.cover_url} alt="" loading="lazy" className="size-full object-cover" /> : <span className="flex size-full items-center justify-center text-xs text-gray-400">TikTok</span>}
                  </button>
                  <div className="min-w-0 flex-1">
                    <button type="button" onClick={() => setSelectedVideo(item)} className="block max-w-full truncate text-left text-sm font-medium text-gray-800 hover:text-brand focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand" title={item.title || item.description}>{item.title || item.description || '未命名视频'}</button>
                    <p className="mt-1 truncate text-xs text-gray-400">@{item.author_username || item.author_name || '未知创作者'} · {Number(item.play_count || 0).toLocaleString('zh-CN')}</p>
                  </div>
                  <button type="button" onClick={() => void removeItem(item.id)} disabled={removingId === item.id} aria-label={`从当前清单移除 ${item.title || '视频'}`} className="flex size-8 shrink-0 items-center justify-center rounded-lg text-gray-400 hover:bg-red-50 hover:text-red-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand disabled:opacity-50">
                    <Trash2 className="size-4" aria-hidden="true" />
                  </button>
                </article>
              ))}
            </div>
          )}
        </>
      )}
      {selectedVideo && <VideoDetailModal video={selectedVideo} onClose={() => setSelectedVideo(null)} />}
    </section>
  )
}
