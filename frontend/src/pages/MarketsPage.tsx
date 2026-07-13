import { useEffect, useMemo, useState } from 'react'
import { CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { cn } from '@/lib/utils'
import { getCreators, getMarketBreakdown, getMarketTrends, getStats, getTrending } from '@/api'
import type { Creator, DashboardStats, MarketBreakdownItem, MarketTrendPoint, TikTokVideo } from '@/api'
import { VideoDiscoveryList } from '@/components/VideoDiscoveryList'

const COLORS = ['#4C53F5', '#52c41a', '#faad14', '#ff4d4f', '#722ed1', '#13c2c2', '#eb2f96', '#2f54eb']
const categories = ['全部', '美妆', '电子', '服饰', '家居', '宠物', '健康', '生活']

function formatNum(value: number): string {
  if (value >= 100000000) return `${(value / 100000000).toFixed(1)}亿`
  if (value >= 10000) return `${(value / 10000).toFixed(1)}万`
  if (value >= 1000) return value.toLocaleString('zh-CN')
  return String(value)
}

function MarketFilters({
  category,
  setCategory,
  granularity,
  setGranularity,
}: {
  category: string
  setCategory: (value: string) => void
  granularity: 'day' | 'week' | 'month'
  setGranularity: (value: 'day' | 'week' | 'month') => void
}) {
  const options: Array<{ label: string; value: 'day' | 'week' | 'month' }> = [
    { label: '日', value: 'day' },
    { label: '周', value: 'week' },
    { label: '月', value: 'month' },
  ]

  return (
    <div className="flex flex-col gap-3 rounded-2xl border border-gray-200/60 bg-[#f6f5fc]/85 px-4 py-3 backdrop-blur-md sm:flex-row sm:items-center sm:justify-between">
      <div className="scrollbar-hide flex min-w-0 gap-1.5 overflow-x-auto pb-0.5">
        {categories.map((item) => (
          <button
            key={item}
            type="button"
            aria-pressed={category === item}
            onClick={() => setCategory(item)}
            className={cn(
              'h-7 shrink-0 rounded-full px-3 text-xs font-medium transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand',
              category === item ? 'bg-brand text-white' : 'border border-gray-200 bg-white/80 text-gray-600 hover:bg-brand/5 hover:text-brand',
            )}
          >
            {item}
          </button>
        ))}
      </div>
      <div className="inline-flex h-8 shrink-0 self-start overflow-hidden rounded-lg border border-gray-200 bg-white sm:self-auto">
        {options.map((option) => (
          <button
            key={option.value}
            type="button"
            aria-pressed={granularity === option.value}
            onClick={() => setGranularity(option.value)}
            className={cn('px-3 py-1 text-xs font-medium transition-all', granularity === option.value ? 'bg-brand text-white' : 'text-gray-500 hover:bg-gray-50 hover:text-gray-700')}
          >
            {option.label}
          </button>
        ))}
      </div>
    </div>
  )
}

function MarketKpiCards({ stats, points }: { stats: DashboardStats | null; points: MarketTrendPoint[] }) {
  const plays = points.reduce((sum, item) => sum + Number(item.plays || 0), 0)
  const likes = points.reduce((sum, item) => sum + Number(item.likes || 0), 0)
  const kpis = [
    { label: '监控视频数', value: stats ? formatNum(stats.total_videos) : '--' },
    { label: '累计播放量', value: stats ? formatNum(stats.total_plays) : '--' },
    { label: '平均播放量', value: stats ? formatNum(Math.round(stats.avg_plays)) : '--' },
    { label: '趋势窗口播放', value: points.length ? formatNum(plays) : '--' },
    { label: '趋势窗口点赞', value: points.length ? formatNum(likes) : '--' },
  ]

  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
      {kpis.map((kpi) => (
        <div key={kpi.label} className="rounded-2xl border border-gray-100 bg-gray-50 px-3 py-3">
          <p className="text-[11px] text-gray-400">{kpi.label}</p>
          <p className="mt-0.5 text-base font-semibold text-gray-800">{kpi.value}</p>
        </div>
      ))}
    </div>
  )
}

function MarketTrendChart({ points, loading }: { points: MarketTrendPoint[]; loading: boolean }) {
  return (
    <div className="overflow-hidden rounded-2xl border border-gray-100 bg-white/80 shadow-sm">
      <div className="px-4 pb-3 pt-4">
        <h4 className="text-sm font-semibold text-gray-800">热门趋势变化</h4>
        <p className="mt-1 text-xs text-gray-500">按当前筛选查看播放量与点赞量变化</p>
      </div>
      {loading ? (
        <div className="h-[320px] animate-pulse bg-gray-50/60" />
      ) : points.length === 0 ? (
        <div className="flex h-[320px] items-center justify-center px-4 text-sm text-gray-400">暂无趋势数据，请先完成一次抓取</div>
      ) : (
        <div className="h-[320px] px-2 pb-4">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={points} margin={{ left: 4, right: 12, top: 8, bottom: 4 }}>
              <CartesianGrid stroke="#f0f0f0" strokeDasharray="3 3" />
              <XAxis dataKey="date" fontSize={12} tick={{ fill: '#999' }} />
              <YAxis tickFormatter={(value) => value >= 1e6 ? `${(value / 1e6).toFixed(1)}M` : `${(value / 1e3).toFixed(0)}K`} fontSize={11} tick={{ fill: '#999' }} />
              <Tooltip formatter={(value: unknown) => typeof value === 'number' ? formatNum(value) : String(value)} />
              <Legend wrapperStyle={{ fontSize: 12 }} />
              <Line type="monotone" dataKey="plays" stroke="#4C53F5" strokeWidth={2} dot={false} name="播放量" />
              <Line type="monotone" dataKey="likes" stroke="#52c41a" strokeWidth={2} dot={false} name="点赞量" />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  )
}

function Breakdown({ view, setView, items, loading }: { view: 'category' | 'creator'; setView: (value: 'category' | 'creator') => void; items: MarketBreakdownItem[]; loading: boolean }) {
  return (
    <div className="overflow-hidden rounded-2xl border border-gray-100 bg-white/80 shadow-sm">
      <div className="px-4 pb-3 pt-4">
        <h4 className="text-sm font-semibold text-gray-800">市场结构占比</h4>
        <p className="mt-1 text-xs text-gray-500">切换维度查看当前采集数据分布</p>
      </div>
      <div className="flex gap-2 overflow-x-auto border-t border-gray-100 px-4 py-2.5">
        <Tabs value={view} onValueChange={(value) => { if (value === 'category' || value === 'creator') setView(value) }}>
          <TabsList className="bg-transparent p-0">
            <TabsTrigger value="category" className="h-8 rounded-md text-xs data-[state=active]:bg-gray-800 data-[state=active]:text-white">品类</TabsTrigger>
            <TabsTrigger value="creator" className="h-8 rounded-md text-xs data-[state=active]:bg-gray-800 data-[state=active]:text-white">达人</TabsTrigger>
          </TabsList>
        </Tabs>
      </div>
      {loading ? (
        <div className="h-[280px] animate-pulse bg-gray-50/60" />
      ) : items.length === 0 ? (
        <div className="flex h-[280px] items-center justify-center px-4 text-sm text-gray-400">当前维度暂无数据</div>
      ) : (
        <div className="grid grid-cols-1 items-center gap-4 px-4 pb-5 pt-2 sm:grid-cols-[minmax(0,1fr)_220px]">
          <div className="h-[260px] min-w-0">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={items} cx="50%" cy="50%" outerRadius={90} dataKey="value" nameKey="name">
                  {items.map((item, index) => <Cell key={item.name} fill={COLORS[index % COLORS.length]} />)}
                </Pie>
                <Tooltip formatter={(value: unknown) => typeof value === 'number' ? formatNum(value) : String(value)} />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="space-y-2">
            {items.map((item, index) => (
              <div key={item.name} className="flex items-center justify-between gap-3 text-xs">
                <span className="flex min-w-0 items-center gap-2"><span className="size-2 shrink-0 rounded-full" style={{ backgroundColor: COLORS[index % COLORS.length] }} /><span className="truncate text-gray-600">{item.name}</span></span>
                <span className="shrink-0 font-medium text-gray-800">{formatNum(item.value)}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

function CreatorTable({ creators, loading }: { creators: Creator[]; loading: boolean }) {
  return (
    <div className="overflow-hidden rounded-2xl border border-gray-100 bg-white/80 shadow-sm">
      <div className="px-4 pb-3 pt-4">
        <h4 className="text-sm font-semibold text-gray-800">达人榜单</h4>
        <p className="mt-1 text-xs text-gray-500">头部创作者排名及核心指标</p>
      </div>
      {loading ? (
        <div className="h-56 animate-pulse bg-gray-50/60" />
      ) : creators.length === 0 ? (
        <div className="px-4 py-12 text-center text-sm text-gray-400">暂无创作者数据</div>
      ) : (
        <div className="overflow-x-auto">
          <div className="min-w-[620px] divide-y divide-gray-50">
            <div className="flex items-center gap-4 bg-gray-50/50 px-4 py-2 text-xs font-medium text-gray-500"><span className="w-6 text-center">#</span><span className="flex-1">达人</span><span className="w-20 text-right">视频数</span><span className="w-24 text-right">平均播放</span><span className="w-20 text-right">分类</span></div>
            {creators.map((creator) => (
              <div key={creator.name} className="flex items-center gap-4 px-4 py-2.5 transition-colors hover:bg-gray-50/50">
                <span className={cn('w-6 text-center text-xs font-semibold', creator.rank <= 3 ? 'text-brand' : 'text-gray-400')}>{creator.rank}</span>
                <div className="flex min-w-0 flex-1 items-center gap-2.5"><div className="flex size-7 shrink-0 items-center justify-center rounded-full bg-gray-100 text-[10px] text-gray-500">{creator.name.charAt(0).toUpperCase()}</div><span className="truncate text-sm font-medium text-gray-800">@{creator.name.replace(/^@/, '')}</span></div>
                <span className="w-20 text-right text-xs text-gray-600">{creator.videos}</span>
                <span className="w-24 text-right text-xs text-gray-600">{formatNum(creator.avg_plays)}</span>
                <span className="w-20 truncate text-right text-[10px] text-gray-600">{creator.category || '未分类'}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

export function MarketsPage() {
  const [category, setCategory] = useState('全部')
  const [granularity, setGranularity] = useState<'day' | 'week' | 'month'>('day')
  const [view, setView] = useState<'category' | 'creator'>('category')
  const [stats, setStats] = useState<DashboardStats | null>(null)
  const [points, setPoints] = useState<MarketTrendPoint[]>([])
  const [videos, setVideos] = useState<TikTokVideo[]>([])
  const [videosLoading, setVideosLoading] = useState(true)
  const [videosError, setVideosError] = useState(false)
  const [breakdown, setBreakdown] = useState<MarketBreakdownItem[]>([])
  const [creators, setCreators] = useState<Creator[]>([])
  const [loading, setLoading] = useState(true)
  const [breakdownLoading, setBreakdownLoading] = useState(true)
  const [error, setError] = useState(false)

  useEffect(() => { getStats().then((response) => setStats(response.data)).catch(() => setError(true)) }, [])
  useEffect(() => {
    getTrending('', 30)
      .then((response) => setVideos(response.data.videos))
      .catch(() => setVideosError(true))
      .finally(() => setVideosLoading(false))
  }, [])
  useEffect(() => {
    setLoading(true)
    getMarketTrends(category === '全部' ? '' : category, granularity)
      .then((response) => setPoints(response.data.points))
      .catch(() => { setPoints([]); setError(true) })
      .finally(() => setLoading(false))
  }, [category, granularity])
  useEffect(() => {
    setBreakdownLoading(true)
    Promise.all([getMarketBreakdown(view), getCreators()])
      .then(([breakdownResponse, creatorsResponse]) => { setBreakdown(breakdownResponse.data.items); setCreators(creatorsResponse.data.items) })
      .catch(() => setError(true))
      .finally(() => setBreakdownLoading(false))
  }, [view])

  const pageError = useMemo(() => error && !stats && !loading, [error, loading, stats])
  const visibleVideos = useMemo(
    () => category === '全部' ? videos : videos.filter((video) => video.category === category),
    [category, videos],
  )
  return (
    <section className="space-y-6 pb-24">
      {pageError && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">市场数据加载失败，请检查后端服务。</div>}
      <MarketFilters category={category} setCategory={setCategory} granularity={granularity} setGranularity={setGranularity} />
      <MarketKpiCards stats={stats} points={points} />
      <MarketTrendChart points={points} loading={loading} />
      <VideoDiscoveryList
        videos={visibleVideos}
        loading={videosLoading}
        error={videosError}
        title="当前市场视频"
        description={category === '全部' ? '展示最新 TikTok 热门视频样本，可直接加入选品清单。' : `展示「${category}」分类下已采集的视频样本。`}
        emptyText={category === '全部' ? undefined : `当前抓取结果中暂无「${category}」分类视频。`}
      />
      <Breakdown view={view} setView={setView} items={breakdown} loading={breakdownLoading} />
      <CreatorTable creators={creators} loading={breakdownLoading} />
    </section>
  )
}
