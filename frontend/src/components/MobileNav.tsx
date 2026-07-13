import { NavLink } from 'react-router-dom'
import { X } from 'lucide-react'
import { cn } from '@/lib/utils'

const links = [
  { label: '工作台', to: '/app/workspace' },
  { label: '动态', to: '/app/discover/overview/pulse' },
  { label: '机会', to: '/app/discover/overview/opportunities' },
  { label: '市场', to: '/app/discover/overview/markets' },
  { label: '选品清单', to: '/app/discover/watchlist' },
  { label: '抓取任务', to: '/app/tasks' },
]

export function MobileNav({ open, onClose }: { open: boolean; onClose: () => void }) {
  if (!open) return null
  return <div className="fixed inset-0 z-[60] md:hidden" role="dialog" aria-modal="true" aria-label="移动端导航"><button type="button" aria-label="关闭导航" onClick={onClose} className="absolute inset-0 bg-gray-900/20" /><aside className="relative h-full w-[min(82vw,300px)] bg-white px-4 py-4 shadow-xl"><div className="flex items-center justify-between border-b border-gray-100 pb-4"><div><p className="text-xs font-semibold uppercase tracking-[0.14em] text-brand">TikTok Pulse</p><p className="mt-1 text-sm text-gray-500">数据工作台</p></div><button type="button" onClick={onClose} aria-label="关闭导航" className="flex size-9 items-center justify-center rounded-lg text-gray-500 hover:bg-gray-50"><X className="size-5" aria-hidden="true" /></button></div><nav className="space-y-1 pt-5">{links.map((link) => <NavLink key={link.to} to={link.to} onClick={onClose} className={({ isActive }) => cn('flex h-10 items-center rounded-lg px-3 text-sm', isActive ? 'bg-brand/10 font-medium text-brand' : 'text-gray-600 hover:bg-gray-50')}>{link.label}</NavLink>)}</nav><a href="/login" className="absolute bottom-6 left-4 right-4 rounded-lg border border-gray-200 px-3 py-2 text-center text-sm font-medium text-gray-700">登录 / 注册</a></aside></div>
}
