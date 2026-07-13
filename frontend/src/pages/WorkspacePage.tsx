import { useEffect, useState } from 'react'
import { ArrowUpRight, Database, ListChecks, Radar } from 'lucide-react'
import { Link } from 'react-router-dom'
import { getStats } from '@/api'
import type { DashboardStats } from '@/api'

export function WorkspacePage() {
  const [stats, setStats] = useState<DashboardStats | null>(null)
  useEffect(() => { getStats().then((response) => setStats(response.data)).catch(() => setStats(null)) }, [])
  const cards = [{ label: '监控数据', value: stats ? String(stats.total_videos) : '--', icon: Database, to: '/app/discover/overview/pulse' }, { label: '覆盖创作者', value: stats ? String(stats.unique_authors) : '--', icon: Radar, to: '/app/discover/overview/opportunities' }, { label: '选品清单', value: '查看', icon: ListChecks, to: '/app/discover/watchlist' }]
  return <section className="space-y-7 pb-12"><div><p className="mb-2 text-xs font-semibold uppercase tracking-[0.14em] text-brand">Workspace</p><h1 className="text-2xl font-bold text-gray-900">工作台</h1><p className="mt-1 text-sm text-gray-500">从数据发现到选品动作，集中处理今天最重要的判断。</p></div><div className="grid grid-cols-1 gap-4 sm:grid-cols-3">{cards.map(({ label, value, icon: Icon, to }) => <Link key={label} to={to} className="group rounded-2xl border border-gray-100 bg-white/80 p-5 shadow-sm transition-shadow hover:shadow-md"><div className="mb-6 flex items-center justify-between"><span className="flex size-9 items-center justify-center rounded-lg bg-brand/10 text-brand"><Icon className="size-4" aria-hidden="true" /></span><ArrowUpRight className="size-4 text-gray-300 transition-colors group-hover:text-brand" aria-hidden="true" /></div><p className="text-xs text-gray-400">{label}</p><p className="mt-1 text-xl font-semibold text-gray-900">{value}</p></Link>)}</div><div className="rounded-2xl border border-gray-100 bg-white/80 px-5 py-6 shadow-sm"><h2 className="text-sm font-semibold text-gray-900">当前数据状态</h2><p className="mt-2 text-sm text-gray-500">{stats ? `已接入 ${stats.total_videos} 条视频，覆盖 ${stats.regions} 个地区，最近一次抓取时间为 ${stats.latest_crawled_at || '暂无记录'}。` : '正在读取数据状态…'}</p></div></section>
}
