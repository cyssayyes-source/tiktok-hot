import { useEffect, useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import { ArrowUpRight, Database, ListChecks, MailPlus, Radar, ShieldCheck, Users } from 'lucide-react'
import { Link } from 'react-router-dom'
import {
  getApiErrorMessage,
  getAccessToken,
  getCurrentSession,
  getStats,
  getWorkspaceMembers,
  inviteWorkspaceMember,
  updateWorkspaceMemberRole,
} from '@/api'
import type { DashboardStats, WorkspaceMember } from '@/api'

type Workspace = { id: string; name: string; role: 'owner' | 'admin' | 'member' }

export function WorkspacePage() {
  const [stats, setStats] = useState<DashboardStats | null>(null)
  const [workspace, setWorkspace] = useState<Workspace | null>(null)
  const [members, setMembers] = useState<WorkspaceMember[]>([])
  const [membersLoading, setMembersLoading] = useState(true)
  const [memberError, setMemberError] = useState('')
  const [inviteEmail, setInviteEmail] = useState('')
  const [inviteRole, setInviteRole] = useState<'admin' | 'member'>('member')
  const [inviteLoading, setInviteLoading] = useState(false)
  const [inviteResult, setInviteResult] = useState('')

  const canManageMembers = workspace?.role === 'owner' || workspace?.role === 'admin'

  useEffect(() => {
    getStats().then((response) => setStats(response.data)).catch(() => setStats(null))
    if (!getAccessToken()) {
      setMembersLoading(false)
      return
    }
    getCurrentSession().then((response) => {
      const firstWorkspace = response.data.workspaces[0] as Workspace | undefined
      setWorkspace(firstWorkspace ?? null)
      if (!firstWorkspace) {
        setMembersLoading(false)
        return
      }
      return getWorkspaceMembers(firstWorkspace.id)
        .then((membersResponse) => setMembers(membersResponse.data.items))
        .catch((error) => setMemberError(getApiErrorMessage(error, '成员数据加载失败')))
        .finally(() => setMembersLoading(false))
    }).catch(() => setMembersLoading(false))
  }, [])

  const cards = [
    { label: '监控数据', value: stats ? String(stats.total_videos) : '--', icon: Database, to: '/app/discover/overview/pulse' },
    { label: '覆盖创作者', value: stats ? String(stats.unique_authors) : '--', icon: Radar, to: '/app/discover/overview/opportunities' },
    { label: '选品清单', value: '查看', icon: ListChecks, to: '/app/discover/watchlist' },
  ]

  const memberCountLabel = useMemo(() => `${members.length} 位成员`, [members.length])

  const invite = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!workspace || !inviteEmail.trim() || inviteLoading) return
    setInviteLoading(true)
    setInviteResult('')
    try {
      const response = await inviteWorkspaceMember(workspace.id, inviteEmail, inviteRole)
      const token = response.data.invite_token
      setInviteResult(token ? `邀请已创建，开发环境邀请令牌：${token}` : '邀请已创建，请通过已配置的邮件渠道发送。')
      setInviteEmail('')
    } catch (error) {
      setInviteResult(getApiErrorMessage(error, '邀请创建失败'))
    } finally {
      setInviteLoading(false)
    }
  }

  const changeRole = async (member: WorkspaceMember, role: 'admin' | 'member') => {
    if (!workspace || member.role === 'owner' || member.role === role) return
    try {
      const response = await updateWorkspaceMemberRole(workspace.id, member.user_id, role)
      setMembers((current) => current.map((item) => item.user_id === member.user_id ? { ...item, role: response.data.role } : item))
    } catch (error) {
      setMemberError(getApiErrorMessage(error, '角色更新失败'))
    }
  }

  return (
    <section className="min-w-0 space-y-7 pb-12">
      <div>
        <p className="mb-2 text-xs font-semibold uppercase tracking-[0.14em] text-brand">Workspace</p>
        <h1 className="text-2xl font-bold text-gray-900">工作台</h1>
        <p className="mt-1 text-sm text-gray-500">从 TikTok 数据发现到选品动作，集中处理今天最重要的判断。</p>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        {cards.map(({ label, value, icon: Icon, to }) => (
          <Link key={label} to={to} className="group rounded-2xl border border-gray-100 bg-white/80 p-5 shadow-sm transition-shadow hover:shadow-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand">
            <div className="mb-6 flex items-center justify-between"><span className="flex size-9 items-center justify-center rounded-lg bg-brand/10 text-brand"><Icon className="size-4" aria-hidden="true" /></span><ArrowUpRight className="size-4 text-gray-300 transition-colors group-hover:text-brand" aria-hidden="true" /></div>
            <p className="text-xs text-gray-400">{label}</p><p className="mt-1 text-xl font-semibold text-gray-900">{value}</p>
          </Link>
        ))}
      </div>

      <div className="rounded-2xl border border-gray-100 bg-white/80 px-5 py-6 shadow-sm">
        <h2 className="text-sm font-semibold text-gray-900">当前数据状态</h2>
        <p className="mt-2 text-sm text-gray-500">{stats ? `已接入 ${stats.total_videos} 条视频，覆盖 ${stats.regions} 个地区，最近一次抓取时间为 ${stats.latest_crawled_at || '暂无记录'}。` : '正在读取数据状态。'}</p>
      </div>

      {workspace && (
        <section className="rounded-2xl border border-gray-100 bg-white/80 p-5 shadow-sm" aria-labelledby="workspace-members-heading">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div><h2 id="workspace-members-heading" className="flex items-center gap-2 text-sm font-semibold text-gray-900"><Users className="size-4 text-brand" aria-hidden="true" />工作区成员</h2><p className="mt-1 text-xs text-gray-500">{workspace.name} · {workspace.role} · {memberCountLabel}</p></div>
            <ShieldCheck className="size-5 text-gray-300" aria-hidden="true" />
          </div>

          {memberError && <div role="alert" className="mt-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">{memberError}</div>}

          {canManageMembers && <form onSubmit={invite} className="mt-5 flex flex-col gap-2 rounded-xl border border-gray-100 bg-gray-50/70 p-3 sm:flex-row sm:items-end">
            <label className="min-w-0 flex-1 text-xs font-medium text-gray-600">成员邮箱<input type="email" required value={inviteEmail} onChange={(event) => setInviteEmail(event.target.value)} placeholder="name@example.com" autoComplete="email" className="mt-1 block h-9 w-full rounded-lg border border-gray-200 bg-white px-3 text-sm outline-none focus:border-brand focus:ring-2 focus:ring-brand/20" /></label>
            <label className="text-xs font-medium text-gray-600">角色<select value={inviteRole} onChange={(event) => setInviteRole(event.target.value as 'admin' | 'member')} className="mt-1 block h-9 rounded-lg border border-gray-200 bg-white px-3 text-sm outline-none focus:border-brand focus:ring-2 focus:ring-brand/20"><option value="member">成员</option><option value="admin">管理员</option></select></label>
            <button type="submit" disabled={inviteLoading} className="inline-flex h-9 items-center justify-center gap-2 rounded-lg bg-brand px-3 text-sm font-medium text-white hover:bg-brand/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand disabled:opacity-50"><MailPlus className="size-4" aria-hidden="true" />{inviteLoading ? '创建中' : '邀请成员'}</button>
          </form>}
          {inviteResult && <p role="status" aria-live="polite" className="mt-2 break-all text-xs text-emerald-700">{inviteResult}</p>}

          {membersLoading ? <div className="mt-4 h-24 animate-pulse rounded-xl bg-gray-50" aria-label="加载成员" aria-busy="true" /> : <div className="mt-4 divide-y divide-gray-100 rounded-xl border border-gray-100">{members.map((member) => <div key={member.user_id} className="flex flex-wrap items-center justify-between gap-3 px-3 py-3"><div className="min-w-0"><p className="truncate text-sm font-medium text-gray-800">{member.display_name || member.email}</p><p className="truncate text-xs text-gray-400">{member.email}</p></div><select aria-label={`${member.email} 的角色`} disabled={!canManageMembers || member.role === 'owner'} value={member.role === 'owner' ? 'owner' : member.role} onChange={(event) => void changeRole(member, event.target.value as 'admin' | 'member')} className="h-8 rounded-lg border border-gray-200 bg-white px-2 text-xs text-gray-700 disabled:bg-gray-50"><option value="owner">所有者</option><option value="admin">管理员</option><option value="member">成员</option></select></div>)}</div>}
        </section>
      )}
    </section>
  )
}
