import { lazy, Suspense } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { LayoutShell } from '@/components/LayoutShell'

const AuthPage = lazy(() => import('@/pages/AuthPage').then((module) => ({ default: module.AuthPage })))
const WorkspacePage = lazy(() => import('@/pages/WorkspacePage').then((module) => ({ default: module.WorkspacePage })))
const PulsePage = lazy(() => import('@/pages/PulsePage').then((module) => ({ default: module.PulsePage })))
const OpportunitiesPage = lazy(() => import('@/pages/OpportunitiesPage').then((module) => ({ default: module.OpportunitiesPage })))
const MarketsPage = lazy(() => import('@/pages/MarketsPage').then((module) => ({ default: module.MarketsPage })))
const WatchlistPage = lazy(() => import('@/pages/WatchlistPage').then((module) => ({ default: module.WatchlistPage })))
const TasksPage = lazy(() => import('@/pages/TasksPage').then((module) => ({ default: module.TasksPage })))
const CreatePage = lazy(() => import('@/pages/PlaceholderPages').then((module) => ({ default: module.CreatePage })))
const SocialPage = lazy(() => import('@/pages/PlaceholderPages').then((module) => ({ default: module.SocialPage })))
const AssetsPage = lazy(() => import('@/pages/PlaceholderPages').then((module) => ({ default: module.AssetsPage })))
const ChatPage = lazy(() => import('@/pages/PlaceholderPages').then((module) => ({ default: module.ChatPage })))

function PageLoader() {
  return <div className="flex min-h-64 items-center justify-center text-sm text-gray-400">加载中…</div>
}

function AppShell() {
  return <LayoutShell><Suspense fallback={<PageLoader />}><Routes><Route path="/" element={<Navigate to="/app/workspace" replace />} /><Route path="/app/workspace" element={<WorkspacePage />} /><Route path="/app/discover" element={<Navigate to="/app/discover/overview/pulse" replace />} /><Route path="/app/discover/overview/pulse" element={<PulsePage />} /><Route path="/app/discover/overview/opportunities" element={<OpportunitiesPage />} /><Route path="/app/discover/overview/markets" element={<MarketsPage />} /><Route path="/app/discover/watchlist" element={<WatchlistPage />} /><Route path="/app/tasks" element={<TasksPage />} /><Route path="/app/create" element={<CreatePage />} /><Route path="/app/social" element={<SocialPage />} /><Route path="/app/assets" element={<AssetsPage />} /><Route path="/app/chat" element={<ChatPage />} /><Route path="*" element={<Navigate to="/app/workspace" replace />} /></Routes></Suspense></LayoutShell>
}

export default function App() {
  return <BrowserRouter><Suspense fallback={<PageLoader />}><Routes><Route path="/login" element={<AuthPage />}><Route index element={null} /></Route><Route path="*" element={<AppShell />} /></Routes></Suspense></BrowserRouter>
}
