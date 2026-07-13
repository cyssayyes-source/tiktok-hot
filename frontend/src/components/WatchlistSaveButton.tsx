import { useState } from 'react'
import { BookmarkPlus, Check, LoaderCircle } from 'lucide-react'
import { Link } from 'react-router-dom'
import {
  addWatchlistItem,
  createWatchlist,
  getApiErrorMessage,
  getWatchlistItems,
  getWatchlists,
  isNotFoundError,
  isUnauthorizedError,
} from '@/api'
import type { Watchlist } from '@/api'

type SaveState = 'idle' | 'loading' | 'saved' | 'duplicate' | 'auth' | 'error'

interface WatchlistSaveButtonProps {
  videoId: string
}

export function WatchlistSaveButton({ videoId }: WatchlistSaveButtonProps) {
  const [lists, setLists] = useState<Watchlist[]>([])
  const [savedListIds, setSavedListIds] = useState<string[]>([])
  const [state, setState] = useState<SaveState>('idle')
  const [message, setMessage] = useState('')
  const [menuOpen, setMenuOpen] = useState(false)

  const saveToList = async (list: Watchlist) => {
    setState('loading')
    setMessage('')
    try {
      await addWatchlistItem(list.id, videoId)
      setSavedListIds((current) => current.includes(list.id) ? current : [...current, list.id])
      setState('saved')
      setMessage(`已保存到「${list.name}」`)
      setMenuOpen(false)
    } catch (error) {
      if (isUnauthorizedError(error)) {
        setState('auth')
        setMessage('登录后才能保存视频')
        return
      }
      if (isNotFoundError(error)) {
        setState('duplicate')
        setMessage(`视频已在「${list.name}」中`)
        setMenuOpen(false)
        return
      }
      setState('error')
      setMessage(getApiErrorMessage(error, '保存失败，请稍后重试'))
    }
  }

  const openPicker = async () => {
    if (state === 'loading') return
    if (lists.length > 1 && (state === 'saved' || state === 'duplicate')) {
      setMenuOpen((current) => !current)
      return
    }

    setState('loading')
    setMessage('')
    try {
      const response = await getWatchlists()
      const availableLists = response.data.items
      setLists(availableLists)

      if (availableLists.length === 0) {
        const createdResponse = await createWatchlist('默认选品清单')
        const created = createdResponse.data
        setLists([created])
        await saveToList(created)
        return
      }

      const savedResults = await Promise.all(
        availableLists.map(async (list) => {
          const itemResponse = await getWatchlistItems(list.id)
          return itemResponse.data.items.some((item) => item.id === videoId) ? list.id : null
        }),
      )
      const currentSavedIds = savedResults.filter((id): id is string => Boolean(id))
      setSavedListIds(currentSavedIds)

      if (currentSavedIds.length > 0) {
        setState('duplicate')
        setMessage(`视频已在「${availableLists.find((list) => list.id === currentSavedIds[0])?.name}」中`)
        if (availableLists.length > 1) setMenuOpen(true)
        return
      }

      if (availableLists.length === 1) {
        await saveToList(availableLists[0])
        return
      }

      setState('idle')
      setMenuOpen(true)
    } catch (error) {
      if (isUnauthorizedError(error)) {
        setState('auth')
        setMessage('登录后才能保存视频')
      } else {
        setState('error')
        setMessage(getApiErrorMessage(error, '无法读取选品清单'))
      }
    }
  }

  const buttonLabel = state === 'loading' ? '处理中' : state === 'saved' || state === 'duplicate' ? '已保存' : '加入清单'
  const buttonClass = state === 'saved' || state === 'duplicate'
    ? 'border-emerald-200 bg-emerald-50 text-emerald-700 hover:bg-emerald-100'
    : 'border-gray-200 bg-white text-gray-600 hover:border-brand/40 hover:bg-brand/5 hover:text-brand'

  return (
    <div className="relative shrink-0">
      {state === 'auth' ? (
        <Link
          to="/login?next=/app/discover/overview/pulse"
          className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-amber-200 bg-amber-50 px-2.5 text-xs font-medium text-amber-700 hover:bg-amber-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand"
        >
          登录后保存
        </Link>
      ) : (
        <button
          type="button"
          onClick={() => void openPicker()}
          disabled={state === 'loading'}
          aria-label={`${buttonLabel}视频到选品清单`}
          aria-expanded={menuOpen}
          aria-haspopup={lists.length > 1 ? 'menu' : undefined}
          className={`inline-flex h-8 items-center gap-1.5 rounded-lg border px-2.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand disabled:cursor-wait disabled:opacity-70 ${buttonClass}`}
        >
          {state === 'loading' ? <LoaderCircle className="size-3.5 animate-spin" aria-hidden="true" /> : state === 'saved' || state === 'duplicate' ? <Check className="size-3.5" aria-hidden="true" /> : <BookmarkPlus className="size-3.5" aria-hidden="true" />}
          {buttonLabel}
        </button>
      )}

      {menuOpen && lists.length > 1 && (
        <div role="menu" aria-label="选择选品清单" className="absolute right-0 top-full z-30 mt-2 w-56 rounded-xl border border-gray-200 bg-white p-2 shadow-lg">
          <p className="px-2 pb-1 text-[11px] text-gray-400">选择要保存的清单</p>
          {lists.map((list) => {
            const alreadySaved = savedListIds.includes(list.id)
            return (
              <button
                key={list.id}
                type="button"
                role="menuitem"
                onClick={() => alreadySaved ? (setState('duplicate'), setMessage(`视频已在「${list.name}」中`), setMenuOpen(false)) : void saveToList(list)}
                className="flex w-full items-center justify-between gap-2 rounded-lg px-2 py-2 text-left text-xs text-gray-700 hover:bg-gray-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand"
              >
                <span className="min-w-0 truncate">{list.name}</span>
                {alreadySaved && <Check className="size-3.5 shrink-0 text-emerald-600" aria-label="已保存" />}
              </button>
            )
          })}
        </div>
      )}

      {message && <p role={state === 'error' ? 'alert' : 'status'} aria-live="polite" className={`mt-1 max-w-56 text-[11px] ${state === 'error' || state === 'auth' ? 'text-red-600' : 'text-emerald-600'}`}>{message}</p>}
    </div>
  )
}
