import { Menu } from 'lucide-react'
import { useState } from 'react'
import { ExpandableSidebar } from './ExpandableSidebar'
import { IconBar } from './IconBar'
import { MobileNav } from './MobileNav'

export function LayoutShell({ children }: { children: React.ReactNode }) {
  const [mobileNavOpen, setMobileNavOpen] = useState(false)
  return <div className="min-h-screen min-w-0 overflow-x-hidden bg-gradient-to-r from-[#f5f6fc] to-[#f7f5fc]"><IconBar /><ExpandableSidebar /><main className="min-w-0 md:ml-[288px]"><header className="flex h-14 items-center border-b border-gray-200/60 bg-white/75 px-4 backdrop-blur-md md:hidden"><button type="button" aria-label="打开导航" onClick={() => setMobileNavOpen(true)} className="flex size-9 items-center justify-center rounded-lg text-gray-600 hover:bg-gray-100"><Menu className="size-5" aria-hidden="true" /></button><span className="ml-3 text-sm font-semibold text-gray-800">TikTok Pulse</span></header><div className="h-[calc(100vh-3.5rem)] overflow-y-auto md:h-screen"><div className="mx-auto max-w-7xl px-4 pb-6 pt-4 sm:px-6 md:px-8 md:pt-5">{children}</div></div></main><MobileNav open={mobileNavOpen} onClose={() => setMobileNavOpen(false)} /></div>
}
