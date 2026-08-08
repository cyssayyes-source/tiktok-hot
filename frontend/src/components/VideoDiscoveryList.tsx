import { useState } from 'react'
import { ExternalLink } from 'lucide-react'
import type { TikTokVideo } from '@/api'
import { VideoDetailModal } from '@/components/VideoDetailModal'
import { WatchlistSaveButton } from '@/components/WatchlistSaveButton'

interface VideoDiscoveryListProps {
  videos: TikTokVideo[]
  loading: boolean
  error?: boolean
  title: string
  description: string
  emptyText?: string
}

function formatMetric(value: number): string {
  if (value >= 100000000) return `${(value / 100000000).toFixed(1)}亿`
  if (value >= 10000) return `${(value / 10000).toFixed(1)}万`
  return value.toLocaleString('zh-CN')
}

function VideoCover({ video }: { video: TikTokVideo }) {
  const [failed, setFailed] = useState(false)
  if (!video.cover_url || failed) return <div className="flex aspect-video items-center justify-center bg-gradient-to-br from-brand/10 to-violet-100 text-xs font-medium text-brand">TikTok</div>
  return <img src={video.cover_url} alt={`${video.title || 'TikTok 视频'}封面`} loading="lazy" onError={() => setFailed(true)} className="aspect-video w-full object-cover" />
}

export function VideoDiscoveryList({ videos, loading, error = false, title, description, emptyText = '暂无可展示的视频，请先完成一次抓取。' }: VideoDiscoveryListProps) {
  const [selectedVideo, setSelectedVideo] = useState<TikTokVideo | null>(null)

  return (
    <section className="min-w-0 space-y-3" aria-labelledby={`${title}-heading`}>
      <div>
        <h3 id={`${title}-heading`} className="text-base font-semibold text-gray-900">{title}</h3>
        <p className="mt-1 text-xs text-gray-500">{description}</p>
      </div>
      {error ? (
        <div role="alert" className="rounded-2xl border border-red-200 bg-red-50 px-4 py-8 text-center text-sm text-red-700">视频列表加载失败，请稍后重试。</div>
      ) : loading ? (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          {Array.from({ length: 4 }).map((_, index) => <div key={index} className="h-44 animate-pulse rounded-2xl border border-gray-100 bg-white/70" />)}
        </div>
      ) : videos.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-gray-200 bg-white/60 px-4 py-10 text-center text-sm text-gray-400">{emptyText}</div>
      ) : (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {videos.map((video) => (
            <article key={video.id} className="min-w-0 overflow-visible rounded-2xl border border-gray-100 bg-white/85 p-3 shadow-sm">
              <div className="grid grid-cols-[96px_minmax(0,1fr)] gap-3">
                <button
                  type="button"
                  onClick={() => setSelectedVideo(video)}
                  aria-haspopup="dialog"
                  aria-label={`查看${video.title || video.description || '视频'}详情`}
                  className="group overflow-hidden rounded-xl bg-gray-100 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand focus-visible:ring-offset-2"
                >
                  <VideoCover video={video} />
                  <span className="sr-only">查看视频详情</span>
                </button>
                <div className="min-w-0">
                  <div className="flex items-start justify-between gap-2">
                    <button type="button" onClick={() => setSelectedVideo(video)} className="min-w-0 truncate text-left text-sm font-medium text-gray-800 hover:text-brand focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand" title={video.title || video.description}>
                      {video.title || video.description || '未命名视频'}
                    </button>
                    {video.video_url && <a href={video.video_url} target="_blank" rel="noreferrer" aria-label="打开 TikTok 视频" className="shrink-0 text-gray-400 hover:text-brand focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand"><ExternalLink className="size-3.5" aria-hidden="true" /></a>}
                  </div>
                  <p className="mt-1 truncate text-xs text-gray-400">@{video.author_username || video.author_name || '未知创作者'}</p>
                  <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-gray-500">
                    <span>播放 {formatMetric(Number(video.play_count || 0))}</span>
                    <span>点赞 {formatMetric(Number(video.like_count || 0))}</span>
                  </div>
                </div>
              </div>
              <div className="mt-3 flex items-end justify-between gap-3 border-t border-gray-100 pt-2.5">
                <span className="min-w-0 truncate text-[11px] text-gray-400">{video.category || '未分类'} · {video.region || '未标注地区'}</span>
                <WatchlistSaveButton videoId={video.id} />
              </div>
            </article>
          ))}
        </div>
      )}
      {selectedVideo && <VideoDetailModal video={selectedVideo} onClose={() => setSelectedVideo(null)} />}
    </section>
  )
}
