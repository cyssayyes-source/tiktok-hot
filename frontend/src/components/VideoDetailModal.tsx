import { useEffect, useMemo, useRef, useState } from 'react'
import { ExternalLink, X } from 'lucide-react'
import type { TikTokVideo } from '@/api'

interface VideoDetailModalProps {
  video: TikTokVideo
  onClose: () => void
}

function formatMetric(value: number): string {
  if (value >= 100000000) return `${(value / 100000000).toFixed(1)}亿`
  if (value >= 10000) return `${(value / 10000).toFixed(1)}万`
  return value.toLocaleString('zh-CN')
}

function parseHashtags(value: string): string[] {
  if (!value) return []
  try {
    const parsed = JSON.parse(value) as unknown
    if (Array.isArray(parsed)) return parsed.filter((item): item is string => typeof item === 'string' && item.trim().length > 0)
  } catch {
    // Older records may contain a plain comma-separated value.
  }
  return value.split(/[\s,，]+/).map((item) => item.trim()).filter(Boolean)
}

function formatDate(value?: string): string {
  if (!value) return '暂无'
  const numericValue = Number(value)
  const date = Number.isFinite(numericValue) && numericValue > 1000000000
    ? new Date(numericValue * 1000)
    : new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString('zh-CN', { dateStyle: 'medium', timeStyle: 'short' })
}

function getVideoUrl(video: TikTokVideo): string {
  if (video.video_url) return video.video_url
  if (!video.id) return ''
  const username = video.author_username ? `@${encodeURIComponent(video.author_username)}/` : ''
  return `https://www.tiktok.com/${username}video/${encodeURIComponent(video.id)}`
}

function DetailMetric({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-xl border border-gray-100 bg-gray-50/80 px-3 py-2.5">
      <dt className="text-[11px] text-gray-400">{label}</dt>
      <dd className="mt-1 text-sm font-semibold text-gray-800">{formatMetric(Number(value || 0))}</dd>
    </div>
  )
}

export function VideoDetailModal({ video, onClose }: VideoDetailModalProps) {
  const dialogRef = useRef<HTMLDivElement>(null)
  const [coverFailed, setCoverFailed] = useState(false)
  const videoUrl = useMemo(() => getVideoUrl(video), [video])
  const hashtags = useMemo(() => parseHashtags(video.hashtags), [video.hashtags])

  useEffect(() => {
    setCoverFailed(false)
    const previousActiveElement = document.activeElement instanceof HTMLElement ? document.activeElement : null
    const previousOverflow = document.body.style.overflow
    const focusTimer = window.setTimeout(() => dialogRef.current?.focus(), 0)
    document.body.style.overflow = 'hidden'

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        onClose()
        return
      }
      if (event.key !== 'Tab') return

      const focusable = dialogRef.current
        ? Array.from(dialogRef.current.querySelectorAll<HTMLElement>('button:not([disabled]), a[href], [tabindex]:not([tabindex="-1"])'))
        : []
      if (focusable.length === 0) {
        event.preventDefault()
        return
      }

      const first = focusable[0]
      const last = focusable[focusable.length - 1]
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first.focus()
      }
    }
    document.addEventListener('keydown', handleKeyDown)

    return () => {
      window.clearTimeout(focusTimer)
      document.removeEventListener('keydown', handleKeyDown)
      document.body.style.overflow = previousOverflow
      previousActiveElement?.focus()
    }
  }, [onClose, video.id])

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-gray-950/45 p-4 backdrop-blur-[2px] sm:p-6"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="video-detail-title"
        aria-describedby="video-detail-description"
        tabIndex={-1}
        className="flex max-h-[calc(100dvh-2rem)] w-full max-w-3xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl outline-none sm:max-h-[calc(100dvh-3rem)]"
      >
        <div className="flex shrink-0 items-start justify-between gap-4 border-b border-gray-100 px-5 py-4 sm:px-6">
          <div className="min-w-0">
            <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-brand">视频详情</p>
            <h2 id="video-detail-title" className="mt-1 truncate text-base font-semibold text-gray-900 sm:text-lg">
              {video.title || video.description || '未命名视频'}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="关闭视频详情"
            className="flex size-8 shrink-0 items-center justify-center rounded-lg text-gray-400 hover:bg-gray-100 hover:text-gray-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand"
          >
            <X className="size-4" aria-hidden="true" />
          </button>
        </div>

        <div className="min-h-0 overflow-y-auto px-5 py-5 sm:px-6">
          <div className="grid gap-5 md:grid-cols-[minmax(220px,0.85fr)_minmax(0,1.15fr)]">
            <div className="overflow-hidden rounded-xl bg-gray-100">
              {video.cover_url && !coverFailed ? (
                <img
                  src={video.cover_url}
                  alt="视频封面"
                  className="aspect-video w-full object-cover md:aspect-[4/5]"
                  onError={() => setCoverFailed(true)}
                />
              ) : (
                <div className="flex aspect-video items-center justify-center bg-gradient-to-br from-brand/10 to-violet-100 text-sm font-semibold text-brand md:aspect-[4/5]">TikTok</div>
              )}
            </div>

            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-gray-500">
                <span className="font-medium text-gray-800">{video.author_name || '未知创作者'}</span>
                {video.author_username && <span>@{video.author_username}</span>}
              </div>
              <p id="video-detail-description" className="mt-3 whitespace-pre-wrap break-words text-sm leading-6 text-gray-600">
                {video.description || video.title || '暂无描述'}
              </p>

              <dl className="mt-5 grid grid-cols-2 gap-2 sm:grid-cols-5 md:grid-cols-2">
                <DetailMetric label="播放" value={video.play_count} />
                <DetailMetric label="点赞" value={video.like_count} />
                <DetailMetric label="评论" value={video.comment_count} />
                <DetailMetric label="分享" value={video.share_count} />
                <DetailMetric label="收藏" value={video.save_count} />
              </dl>

              {videoUrl && (
                <a
                  href={videoUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="mt-5 inline-flex min-h-10 w-full items-center justify-center gap-2 rounded-lg bg-brand px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-brand/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand focus-visible:ring-offset-2"
                >
                  在新标签页打开 TikTok
                  <ExternalLink className="size-4" aria-hidden="true" />
                </a>
              )}
            </div>
          </div>

          <div className="mt-5 border-t border-gray-100 pt-5">
            <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
              <div className="flex min-w-0 justify-between gap-4"><dt className="shrink-0 text-gray-400">音乐</dt><dd className="truncate text-right text-gray-700" title={video.music_title || '暂无'}>{video.music_title || '暂无'}</dd></div>
              <div className="flex min-w-0 justify-between gap-4"><dt className="shrink-0 text-gray-400">时长</dt><dd className="text-right text-gray-700">{video.duration ? `${video.duration} 秒` : '暂无'}</dd></div>
              <div className="flex min-w-0 justify-between gap-4"><dt className="shrink-0 text-gray-400">地区</dt><dd className="text-right text-gray-700">{video.region || '暂无'}</dd></div>
              <div className="flex min-w-0 justify-between gap-4"><dt className="shrink-0 text-gray-400">分类</dt><dd className="text-right text-gray-700">{video.category || '未分类'}</dd></div>
              <div className="flex min-w-0 justify-between gap-4"><dt className="shrink-0 text-gray-400">采集时间</dt><dd className="text-right text-gray-700">{formatDate(video.crawled_at)}</dd></div>
              <div className="flex min-w-0 justify-between gap-4"><dt className="shrink-0 text-gray-400">平台</dt><dd className="text-right text-gray-700">{video.platform || 'TikTok'}</dd></div>
            </dl>

            {hashtags.length > 0 && (
              <div className="mt-5">
                <p className="text-xs font-medium text-gray-400">话题标签</p>
                <div className="mt-2 flex flex-wrap gap-2">
                  {hashtags.map((hashtag) => <span key={hashtag} className="rounded-full bg-brand/8 px-2.5 py-1 text-xs text-brand">#{hashtag.replace(/^#/, '')}</span>)}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
