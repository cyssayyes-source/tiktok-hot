import { useEffect, useMemo, useState } from 'react'
import { Activity, ChevronLeft, ChevronRight } from 'lucide-react'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { getEvents, getStats, getTrending } from '@/api'
import type { DashboardStats, EventItem, TikTokVideo } from '@/api'
import { VideoDiscoveryList } from '@/components/VideoDiscoveryList'

const BANNERS = [
  { title: 'TikTok 热门趋势', subtitle: '围绕地区、品类和创作者追踪公开热门视频', gradient: 'from-brand/80 to-violet-600/80' },
  { title: '数据发现与选品', subtitle: '从最新抓取结果筛选值得复盘的视频', gradient: 'from-amber-500/80 to-orange-600/80' },
  { title: '当前服务边界', subtitle: '当前聚焦 TikTok 数据发现，其他平台暂未接入', gradient: 'from-emerald-500/80 to-teal-600/80' },
]

function BannerCarousel() {
  const [current, setCurrent] = useState(0)
  const [paused, setPaused] = useState(false)
  const [reducedMotion, setReducedMotion] = useState(false)

  useEffect(() => {
    const media = window.matchMedia('(prefers-reduced-motion: reduce)')
    const update = () => setReducedMotion(media.matches)
    update()
    media.addEventListener('change', update)
    return () => media.removeEventListener('change', update)
  }, [])

  useEffect(() => {
    if (paused || reducedMotion) return
    const timer = window.setInterval(() => setCurrent((value) => (value + 1) % BANNERS.length), 5000)
    return () => window.clearInterval(timer)
  }, [paused, reducedMotion])

  return (
    <div
      className="relative mb-10 w-full overflow-hidden rounded-2xl"
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
    >
      <div className="flex transition-transform duration-500 ease-in-out motion-reduce:transition-none" style={{ transform: `translateX(-${current * 100}%)` }}>
        {BANNERS.map((banner) => (
          <div key={banner.title} className={`relative flex h-48 w-full shrink-0 items-center justify-center bg-gradient-to-r ${banner.gradient}`}>
            <div className="text-center text-white">
              <h2 className="mb-2 text-2xl font-bold">{banner.title}</h2>
              <p className="text-sm opacity-90">{banner.subtitle}</p>
            </div>
          </div>
        ))}
      </div>
      <div className="absolute bottom-3 left-1/2 flex -translate-x-1/2 gap-1.5" role="tablist" aria-label="首页宣传轮播">
        {BANNERS.map((banner, index) => (
          <button
            key={banner.title}
            type="button"
            aria-label={`查看第 ${index + 1} 张宣传内容`}
            aria-selected={index === current}
            onClick={() => setCurrent(index)}
            className={`h-1.5 rounded-full transition-all motion-reduce:transition-none ${index === current ? 'w-4 bg-white' : 'w-1.5 bg-white/50'}`}
          />
        ))}
      </div>
      <button
        type="button"
        aria-label="上一张宣传内容"
        onClick={() => setCurrent((value) => (value - 1 + BANNERS.length) % BANNERS.length)}
        className="absolute left-2 top-1/2 flex size-8 -translate-y-1/2 items-center justify-center rounded-full bg-white/20 text-white hover:bg-white/30 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white"
      >
        <ChevronLeft className="size-4" aria-hidden="true" />
      </button>
      <button
        type="button"
        aria-label="下一张宣传内容"
        onClick={() => setCurrent((value) => (value + 1) % BANNERS.length)}
        className="absolute right-2 top-1/2 flex size-8 -translate-y-1/2 items-center justify-center rounded-full bg-white/20 text-white hover:bg-white/30 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white"
      >
        <ChevronRight className="size-4" aria-hidden="true" />
      </button>
    </div>
  )
}

function formatNum(value: number): string {
  if (value >= 100000000) return `${(value / 100000000).toFixed(1)}亿`
  if (value >= 10000) return `${(value / 10000).toFixed(1)}万`
  if (value >= 1000) return value.toLocaleString('zh-CN')
  return String(value)
}

function MarketThisWeek({ stats }: { stats: DashboardStats | null }) {
  if (!stats) {
    return <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 sm:gap-5" aria-label="加载统计数据" aria-busy="true">
      {Array.from({ length: 4 }).map((_, index) => <div key={index} className="h-32 animate-pulse rounded-2xl border border-sky-200/60 bg-sky-50/60" />)}
    </div>
  }
  const cards = [
    ['热门视频总数', stats.total_videos, '累计爬取量'],
    ['总播放量', stats.total_plays, '全部视频播放之和'],
    ['平均播放量', Math.round(stats.avg_plays), '单视频平均表现'],
    ['覆盖创作者', stats.unique_authors, `覆盖 ${stats.regions} 个地区`],
  ] as const
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 sm:gap-5">
      {cards.map(([title, value, subtitle]) => (
        <div key={title} className="overflow-hidden rounded-2xl border border-sky-200/60 bg-sky-50/60 shadow-sm">
          <div className="px-4 pb-3 pt-3.5">
            <p className="mb-1 text-xs text-sky-600/70">{title}</p>
            <span className="text-2xl font-bold text-sky-700">{formatNum(value)}</span>
          </div>
          <div className="border-t border-sky-200/40 px-4 py-2.5 text-xs text-sky-600/60">{subtitle}</div>
        </div>
      ))}
    </div>
  )
}

function TodaysBrief({ stats }: { stats: DashboardStats | null }) {
  return (
    <div>
      <h3 className="mb-3 flex items-center gap-2">
        <span className="font-serif text-base italic text-gray-800">今日简报</span>
        <span className="inline-flex items-center gap-1 text-[10px] text-gray-400"><Activity className="size-3.5 text-violet-500" aria-hidden="true" />基于当前采集</span>
      </h3>
      <div className="overflow-hidden rounded-2xl border border-gray-100 bg-white/80 shadow-sm">
        {stats ? (
          <div className="flex items-start gap-3 px-5 py-4">
            <div className="mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-lg bg-violet-50"><Activity className="size-4 text-violet-500" aria-hidden="true" /></div>
            <p className="text-sm leading-relaxed text-gray-700">
              平台当前共监控 <strong>{stats.total_videos}</strong> 条热门视频，累计覆盖 <strong>{stats.unique_authors}</strong> 位创作者。
              视频平均播放量达到 <strong>{formatNum(Math.round(stats.avg_plays))}</strong>，平均点赞 <strong>{formatNum(Math.round(stats.avg_likes))}</strong>。
            </p>
          </div>
        ) : <div className="h-20 animate-pulse bg-gray-50/60" />}
        <div className="flex items-center gap-2 border-t border-gray-100 bg-amber-50/80 px-5 py-2 text-[11px] text-amber-700"><span className="size-3 shrink-0 rounded-full bg-amber-400" />数据基于最新爬取结果</div>
      </div>
    </div>
  )
}

function RecentEvents({ events, loading }: { events: EventItem[]; loading: boolean }) {
  const [filter, setFilter] = useState('all')
  const filtered = useMemo(() => filter === 'all' ? events : events.filter((event) => event.event_type === filter), [events, filter])
  return (
    <div>
      <h3 className="mb-3 font-serif text-base italic text-gray-800">近期事件</h3>
      <div className="overflow-hidden rounded-2xl border border-gray-100 bg-white/80 shadow-sm">
        <div className="border-b border-gray-50 px-4 py-2">
          <Tabs value={filter} onValueChange={setFilter}>
            <TabsList className="gap-1.5 bg-transparent p-0">
              <TabsTrigger value="all" className="h-7 rounded-full text-xs data-[state=active]:bg-gray-800 data-[state=active]:text-white">全部</TabsTrigger>
              <TabsTrigger value="policy" className="h-7 rounded-full text-xs data-[state=active]:bg-gray-800 data-[state=active]:text-white">政策</TabsTrigger>
              <TabsTrigger value="marketing" className="h-7 rounded-full text-xs data-[state=active]:bg-gray-800 data-[state=active]:text-white">营销</TabsTrigger>
            </TabsList>
          </Tabs>
        </div>
        {loading ? <div className="h-40 animate-pulse bg-gray-50/60" /> : filtered.length === 0 ? (
          <div className="px-5 py-10 text-center text-sm text-gray-400">暂无已配置的近期事件</div>
        ) : (
          <div className="space-y-3 px-4 py-3">
            {filtered.map((event) => (
              <div key={event.id} className="flex items-start gap-3 rounded-lg px-2 py-1.5">
                <time className="w-20 shrink-0 pt-0.5 text-xs text-gray-400">{event.starts_at.slice(0, 10)}</time>
                <div className="min-w-0 flex-1"><p className="text-sm text-gray-700">{event.title}</p><span className="text-[10px] text-gray-400">{event.event_type === 'policy' ? '政策变更' : '营销节点'}</span></div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}

export function PulsePage() {
  const [stats, setStats] = useState<DashboardStats | null>(null)
  const [statsError, setStatsError] = useState(false)
  const [videos, setVideos] = useState<TikTokVideo[]>([])
  const [videosLoading, setVideosLoading] = useState(true)
  const [videosError, setVideosError] = useState(false)
  const [events, setEvents] = useState<EventItem[]>([])
  const [eventsLoading, setEventsLoading] = useState(true)

  useEffect(() => {
    getStats().then((response) => setStats(response.data)).catch(() => setStatsError(true))
    getTrending('', 8).then((response) => setVideos(response.data.videos)).catch(() => setVideosError(true)).finally(() => setVideosLoading(false))
    getEvents().then((response) => setEvents(response.data.items)).catch(() => setEvents([])).finally(() => setEventsLoading(false))
  }, [])

  return (
    <section className="space-y-10 pb-12">
      <BannerCarousel />
      {statsError && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">数据加载失败，请检查后端服务后刷新页面。</div>}
      <MarketThisWeek stats={stats} />
      <TodaysBrief stats={stats} />
      <VideoDiscoveryList
        videos={videos}
        loading={videosLoading}
        error={videosError}
        title="最新 TikTok 视频"
        description="来自当前工作区最新抓取结果，可直接加入选品清单。"
      />
      <RecentEvents events={events} loading={eventsLoading} />
    </section>
  )
}
