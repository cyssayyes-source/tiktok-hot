import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { Play, RefreshCw, RotateCcw, X } from 'lucide-react'
import {
  cancelScrapeJob,
  getApiErrorMessage,
  getScrapeJobs,
  isUnauthorizedError,
  retryScrapeJob,
  triggerScrape,
} from '@/api'
import type { ScrapeJob } from '@/api'

const REGIONS = ['US', 'JP', 'KR', 'GB', 'ID', 'DE', 'BR', 'FR', 'CA']

function statusLabel(state: ScrapeJob['state']) {
  return state === 'completed' ? '已完成' : state === 'failed' ? '失败' : state === 'paused' ? '已暂停' : state === 'canceled' ? '已取消' : state === 'running' ? '运行中' : '排队中'
}

function statusClass(state: ScrapeJob['state']) {
  return state === 'completed' ? 'bg-emerald-50 text-emerald-700' : state === 'failed' ? 'bg-red-50 text-red-700' : state === 'paused' ? 'bg-orange-50 text-orange-700' : state === 'canceled' ? 'bg-gray-100 text-gray-500' : 'bg-amber-50 text-amber-700'
}

function formatDate(value: string) {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('zh-CN', { dateStyle: 'short', timeStyle: 'short' })
}

export function TasksPage() {
  const [jobs, setJobs] = useState<ScrapeJob[]>([])
  const [mode, setMode] = useState<ScrapeJob['mode']>('trending')
  const [region, setRegion] = useState('US')
  const [keyword, setKeyword] = useState('')
  const [count, setCount] = useState('30')
  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [retryingJobId, setRetryingJobId] = useState('')
  const [cancellingJobId, setCancellingJobId] = useState('')
  const [authRequired, setAuthRequired] = useState(false)
  const [error, setError] = useState('')
  const [formError, setFormError] = useState('')

  const loadJobs = useCallback(async (showLoading = true) => {
    if (showLoading) setLoading(true)
    try {
      const response = await getScrapeJobs()
      setJobs(response.data.jobs)
      setAuthRequired(false)
      setError('')
    } catch (loadError) {
      if (isUnauthorizedError(loadError)) setAuthRequired(true)
      setError(getApiErrorMessage(loadError, '任务列表加载失败'))
    } finally {
      if (showLoading) setLoading(false)
    }
  }, [])

  useEffect(() => { void loadJobs() }, [loadJobs])

  const hasActiveJobs = jobs.some((job) => job.state === 'queued' || job.state === 'running')
  useEffect(() => {
    if (!hasActiveJobs) return
    const timer = window.setInterval(() => { void loadJobs(false) }, 4000)
    return () => window.clearInterval(timer)
  }, [hasActiveJobs, loadJobs])

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const parsedCount = Number(count)
    if (!Number.isInteger(parsedCount) || parsedCount < 1 || parsedCount > 100) {
      setFormError('数量需为 1 到 100 之间的整数')
      return
    }
    if (mode === 'search' && !keyword.trim()) {
      setFormError('搜索抓取需要填写关键词')
      return
    }
    setSubmitting(true)
    setFormError('')
    setError('')
    try {
      await triggerScrape(mode, region, mode === 'search' ? keyword.trim() : '', parsedCount)
      await loadJobs(false)
    } catch (submitError) {
      if (isUnauthorizedError(submitError)) setAuthRequired(true)
      setFormError(getApiErrorMessage(submitError, '任务提交失败'))
    } finally {
      setSubmitting(false)
    }
  }

  const retry = async (job: ScrapeJob) => {
    setRetryingJobId(job.id)
    setError('')
    try {
      await retryScrapeJob(job)
      await loadJobs(false)
    } catch (retryError) {
      if (isUnauthorizedError(retryError)) setAuthRequired(true)
      setError(getApiErrorMessage(retryError, '重试任务失败'))
    } finally {
      setRetryingJobId('')
    }
  }

  const cancel = async (jobId: string) => {
    setCancellingJobId(jobId)
    setError('')
    try {
      await cancelScrapeJob(jobId)
      await loadJobs(false)
    } catch (cancelError) {
      if (isUnauthorizedError(cancelError)) setAuthRequired(true)
      setError(getApiErrorMessage(cancelError, '取消任务失败'))
    } finally {
      setCancellingJobId('')
    }
  }

  return (
    <section className="min-w-0 space-y-6 pb-12">
      <div>
        <h1 className="text-xl font-bold text-gray-900">抓取任务</h1>
        <p className="mt-1 text-sm text-gray-500">支持 TikTok 热门趋势和关键词搜索抓取，运行中的任务会自动更新状态。</p>
      </div>

      {authRequired && <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800" role="alert">请先<Link className="mx-1 font-semibold underline" to="/login?next=/app/tasks">登录</Link>后管理抓取任务。</div>}
      {error && !authRequired && <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700" role="alert">{error}</div>}

      <form onSubmit={submit} className="min-w-0 space-y-4 rounded-2xl border border-gray-100 bg-white/80 p-4 shadow-sm">
        <fieldset>
          <legend className="text-xs font-medium text-gray-600">抓取模式</legend>
          <div className="mt-2 flex max-w-full gap-2 overflow-x-auto" role="group" aria-label="抓取模式">
            {([['trending', '热门趋势'], ['search', '关键词搜索']] as const).map(([value, label]) => (
              <button key={value} type="button" aria-pressed={mode === value} onClick={() => { setMode(value); setFormError('') }} className={`shrink-0 rounded-lg px-3 py-2 text-sm font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand ${mode === value ? 'bg-brand text-white' : 'border border-gray-200 bg-white text-gray-600 hover:bg-gray-50'}`}>{label}</button>
            ))}
          </div>
        </fieldset>

        <div className="grid min-w-0 grid-cols-1 gap-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto] sm:items-end">
          {mode === 'search' ? (
            <label className="min-w-0 text-xs font-medium text-gray-600">关键词
              <input type="search" value={keyword} onChange={(event) => setKeyword(event.target.value)} placeholder="例如：home decor" autoComplete="off" className="mt-1 block h-9 w-full min-w-0 rounded-lg border border-gray-200 bg-white px-3 text-sm text-gray-800 outline-none focus:border-brand focus:ring-2 focus:ring-brand/20" />
            </label>
          ) : <div className="hidden sm:block" aria-hidden="true" />}
          <div className="grid grid-cols-2 gap-3">
            <label className="min-w-0 text-xs font-medium text-gray-600">地区
              <select value={region} onChange={(event) => setRegion(event.target.value)} className="mt-1 block h-9 w-full min-w-0 rounded-lg border border-gray-200 bg-white px-3 text-sm text-gray-800 outline-none focus:border-brand focus:ring-2 focus:ring-brand/20">{REGIONS.map((item) => <option key={item}>{item}</option>)}</select>
            </label>
            <label className="min-w-0 text-xs font-medium text-gray-600">数量
              <input type="number" min="1" max="100" value={count} onChange={(event) => setCount(event.target.value)} className="mt-1 block h-9 w-full min-w-0 rounded-lg border border-gray-200 px-3 text-sm text-gray-800 outline-none focus:border-brand focus:ring-2 focus:ring-brand/20" />
            </label>
          </div>
          <button disabled={submitting || authRequired} type="submit" className="inline-flex h-9 items-center justify-center gap-2 rounded-lg bg-brand px-4 text-sm font-medium text-white hover:bg-brand/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand disabled:cursor-not-allowed disabled:opacity-50">
            <Play className="size-4" aria-hidden="true" />{submitting ? '提交中' : mode === 'search' ? '开始搜索' : '开始抓取'}
          </button>
        </div>
        {formError && <p role="alert" className="text-xs text-red-600">{formError}</p>}
      </form>

      <div className="overflow-hidden rounded-2xl border border-gray-100 bg-white/80 shadow-sm">
        <div className="flex items-center justify-between gap-3 border-b border-gray-100 px-5 py-3">
          <h2 className="text-sm font-semibold text-gray-800">任务记录</h2>
          <button type="button" onClick={() => void loadJobs()} aria-label="刷新任务列表" className="inline-flex size-8 items-center justify-center rounded-lg text-gray-500 hover:bg-gray-50 hover:text-brand focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand"><RefreshCw className="size-4" aria-hidden="true" /></button>
        </div>
        {loading ? <div className="h-40 animate-pulse bg-gray-50/60" aria-label="加载任务记录" aria-busy="true" /> : jobs.length === 0 ? <div className="px-5 py-12 text-center text-sm text-gray-400">暂无抓取任务</div> : <div className="divide-y divide-gray-50">
          {jobs.map((job) => {
            const active = job.state === 'queued' || job.state === 'running'
            return (
              <div key={job.id} className="flex min-w-0 flex-col gap-3 px-5 py-4 sm:flex-row sm:items-start sm:justify-between">
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-gray-800">{job.mode === 'search' ? `搜索：${job.keyword}` : `${job.region || '全部地区'} 热门视频`}</p>
                  <p className="mt-1 text-xs text-gray-400">{formatDate(job.created_at)} · {job.result_count} 条结果 · 请求 {job.count} 条</p>
                  {job.error && <p className={`mt-2 break-words text-xs ${job.state === 'paused' ? 'text-orange-700' : 'text-red-600'}`}>{job.error}{job.resume_at && <span className="ml-1 text-gray-500">（预计 {formatDate(job.resume_at)} 后可重试）</span>}</p>}
                </div>
                <div className="flex shrink-0 flex-wrap items-center gap-2">
                  <span className={`w-fit rounded-full px-2 py-1 text-[11px] font-medium ${statusClass(job.state)}`} role="status">{statusLabel(job.state)}</span>
                  {(job.state === 'failed' || job.state === 'paused') && <button type="button" onClick={() => void retry(job)} disabled={retryingJobId === job.id} aria-label={`重试 ${job.mode === 'search' ? job.keyword : `${job.region} 热门视频`}`} className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-gray-200 px-2.5 text-xs font-medium text-gray-600 hover:border-brand/30 hover:text-brand focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand disabled:opacity-50"><RotateCcw className="size-3.5" aria-hidden="true" />{retryingJobId === job.id ? '重试中' : '重试'}</button>}
                  {active && <button type="button" onClick={() => void cancel(job.id)} disabled={cancellingJobId === job.id} aria-label={`取消任务 ${job.id}`} className="inline-flex size-8 items-center justify-center rounded-lg text-gray-400 hover:bg-red-50 hover:text-red-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand disabled:opacity-50"><X className="size-4" aria-hidden="true" /></button>}
                </div>
              </div>
            )
          })}
        </div>}
      </div>
    </section>
  )
}
