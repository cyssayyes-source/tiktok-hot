import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { ArrowRight, LockKeyhole, Mail } from 'lucide-react'
import { getApiErrorMessage, login, register } from '@/api'

export function AuthPage() {
  const navigate = useNavigate()
  const location = useLocation()
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setLoading(true)
    setError('')
    try {
      if (mode === 'login') await login(email, password)
      else await register(email, password, displayName)
      const next = new URLSearchParams(location.search).get('next') || '/app/workspace'
      navigate(next)
    } catch (err: unknown) {
      setError(getApiErrorMessage(err, '操作失败，请检查输入后重试'))
    } finally {
      setLoading(false)
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-[#f7f6fc] px-5 py-12">
      <div className="w-full max-w-md rounded-2xl border border-gray-100 bg-white p-7 shadow-sm">
        <div className="mb-7">
          <p className="mb-2 text-xs font-semibold uppercase tracking-[0.16em] text-brand">TikTok Pulse</p>
          <h1 className="text-2xl font-bold text-gray-900">{mode === 'login' ? '登录你的工作区' : '创建你的工作区'}</h1>
          <p className="mt-2 text-sm text-gray-500">把热门数据、机会和选品动作放在同一个工作台里。</p>
        </div>
        <form className="space-y-4" onSubmit={submit}>
          {mode === 'register' && (
            <label className="block text-sm font-medium text-gray-700">
              显示名称
              <input
                autoComplete="name"
                value={displayName}
                onChange={(event) => setDisplayName(event.target.value)}
                className="mt-1.5 h-10 w-full rounded-lg border border-gray-200 px-3 outline-none focus:border-brand focus:ring-2 focus:ring-brand/15"
                placeholder="你的名字"
                maxLength={80}
              />
            </label>
          )}
          <label className="block text-sm font-medium text-gray-700">
            <span className="flex items-center gap-1.5"><Mail className="size-3.5" aria-hidden="true" />邮箱</span>
            <input
              autoComplete="email"
              required
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              className="mt-1.5 h-10 w-full rounded-lg border border-gray-200 px-3 outline-none focus:border-brand focus:ring-2 focus:ring-brand/15"
              placeholder="you@example.com"
            />
          </label>
          <label className="block text-sm font-medium text-gray-700">
            <span className="flex items-center gap-1.5"><LockKeyhole className="size-3.5" aria-hidden="true" />密码</span>
            <input
              autoComplete={mode === 'register' ? 'new-password' : 'current-password'}
              required
              type="password"
              minLength={mode === 'register' ? 10 : 1}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              className="mt-1.5 h-10 w-full rounded-lg border border-gray-200 px-3 outline-none focus:border-brand focus:ring-2 focus:ring-brand/15"
              placeholder={mode === 'register' ? '至少 10 位字符' : '请输入密码'}
            />
          </label>
          {error && <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}
          <button type="submit" disabled={loading} className="flex h-10 w-full items-center justify-center gap-2 rounded-lg bg-brand text-sm font-semibold text-white transition-colors hover:bg-brand/90 disabled:cursor-not-allowed disabled:opacity-60">
            {loading ? '处理中…' : mode === 'login' ? '登录' : '创建账号'}
            <ArrowRight className="size-4" aria-hidden="true" />
          </button>
        </form>
        <div className="mt-5 flex items-center justify-between text-sm">
          <button type="button" onClick={() => { setMode(mode === 'login' ? 'register' : 'login'); setError('') }} className="font-medium text-brand hover:underline">
            {mode === 'login' ? '创建新账号' : '已有账号，去登录'}
          </button>
          <Link to="/app/discover/overview/pulse" className="text-gray-400 hover:text-gray-700">返回浏览</Link>
        </div>
      </div>
    </main>
  )
}
