import { useEffect, useMemo, useState } from 'react'
import { getOpportunities } from '@/api'
import type { Opportunity } from '@/api'

function formatNum(value: number): string {
  if (value >= 100000000) return `${(value / 100000000).toFixed(1)}亿`
  if (value >= 10000) return `${(value / 10000).toFixed(1)}万`
  if (value >= 1000) return value.toLocaleString('zh-CN')
  return String(value)
}

function SectionHeader({ title }: { title: string }) {
  return <div className="mb-3 flex items-center gap-2"><div className="size-[22px] rounded-full bg-sky-100 ring-2 ring-sky-200/60" /><h3 className="font-serif text-base italic text-gray-800">{title}</h3></div>
}

function OpportunityCard({ data, maxValue }: { data: Opportunity; maxValue: number }) {
  const progress = maxValue > 0 ? Math.max(8, Math.round((data.total_plays / maxValue) * 100)) : 0
  return (
    <article className="overflow-hidden rounded-2xl border border-gray-100 bg-white/90 shadow-sm">
      <div className="px-5 pb-3 pt-4">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0 flex-1">
            <span className="mb-2 inline-block rounded-md bg-brand/10 px-2 py-0.5 text-[11px] font-medium text-brand">真实数据</span>
            <h4 className="truncate text-sm font-semibold text-gray-900">{data.title}</h4>
            <p className="mt-0.5 text-xs text-gray-500">基于当前采集视频的表现汇总</p>
          </div>
          <div className="shrink-0 text-right"><p className="text-lg font-bold text-gray-900">{formatNum(data.total_plays)}</p><p className="text-[10px] text-gray-400">累计播放</p></div>
        </div>
        <div className="mt-3 h-1.5 rounded-full bg-gray-100"><div className="h-full rounded-full bg-brand" style={{ width: `${progress}%` }} /></div>
      </div>
      <div className="flex items-center gap-5 border-t border-gray-50 px-5 py-3">
        <div><p className="text-xs text-gray-400">视频数</p><p className="text-sm font-semibold text-gray-700">{formatNum(data.video_count)}</p></div>
        <div className="h-8 w-px bg-gray-100" />
        <div><p className="text-xs text-gray-400">平均播放</p><p className="text-sm font-semibold text-gray-700">{formatNum(data.avg_plays)}</p></div>
      </div>
    </article>
  )
}

export function OpportunitiesPage() {
  const [items, setItems] = useState<Opportunity[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(false)

  useEffect(() => {
    getOpportunities().then((response) => setItems(response.data.items)).catch(() => setError(true)).finally(() => setLoading(false))
  }, [])

  const maxValue = useMemo(() => Math.max(...items.map((item) => item.total_plays), 0), [items])
  return (
    <section className="space-y-10 pb-12">
      <div><SectionHeader title="品类机会" />
        {loading ? <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">{Array.from({ length: 3 }).map((_, index) => <div key={index} className="h-52 animate-pulse rounded-2xl bg-white/70" />)}</div> : error ? <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-6 text-sm text-red-700">机会数据加载失败，请稍后重试。</div> : items.length === 0 ? <div className="rounded-2xl border border-gray-100 bg-white/80 px-5 py-12 text-center text-sm text-gray-400">暂无足够数据生成机会分析</div> : <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">{items.map((item) => <OpportunityCard key={`${item.type}-${item.title}`} data={item} maxValue={maxValue} />)}</div>}
      </div>
    </section>
  )
}
