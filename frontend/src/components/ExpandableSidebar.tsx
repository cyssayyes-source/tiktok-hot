import { NavLink, useLocation } from 'react-router-dom'
import { cn } from '@/lib/utils'
import { Accordion, AccordionItem, AccordionTrigger, AccordionContent } from '@/components/ui/accordion'

export function ExpandableSidebar() {
  const location = useLocation()

  return (
    <div className="hidden md:flex fixed left-[68px] z-40 top-0 h-screen w-[220px] flex-col bg-white/70 backdrop-blur-xl border-r border-stone-200/30 pt-3">
      <nav className="flex-1 overflow-y-auto px-2.5 pb-6 scrollbar-hide">
        <div className="mb-2 mt-1 px-3 text-[10px] font-semibold uppercase tracking-wider text-gray-400">
          浏览
        </div>

        <Accordion type="single" defaultValue="overview" collapsible>
          <AccordionItem value="overview">
            <AccordionTrigger>概览</AccordionTrigger>
            <AccordionContent>
              {[
                { key: 'pulse', label: '动态', to: '/app/discover/overview/pulse' },
                { key: 'opportunities', label: '机会', to: '/app/discover/overview/opportunities' },
                { key: 'markets', label: '市场', to: '/app/discover/overview/markets' },
              ].map((item) => {
                const isActive = location.pathname === item.to
                return (
                  <NavLink
                    key={item.key}
                    to={item.to}
                    className={cn(
                      "h-8 justify-start gap-2 rounded-md pl-[36px] pr-2 text-sm cursor-pointer flex items-center transition-colors",
                      isActive
                        ? "bg-brand/10 text-brand font-medium"
                        : "text-stone-600 hover:bg-brand/5 hover:text-stone-600 font-normal"
                    )}
                  >
                    {item.label}
                  </NavLink>
                )
              })}
            </AccordionContent>
          </AccordionItem>
        </Accordion>

        <div className="mb-2 mt-4 px-3 text-[10px] font-semibold uppercase tracking-wider text-gray-400">
          我的
        </div>
        <NavLink
          to="/app/discover/watchlist"
          className={cn(
            "h-8 flex items-center gap-2 rounded-md pl-3 pr-2 text-sm cursor-pointer transition-colors",
            location.pathname === '/app/discover/watchlist'
              ? "bg-brand/10 text-brand font-medium"
              : "text-stone-600 hover:bg-brand/5 hover:text-stone-600 font-normal"
          )}
        >
          选品清单
        </NavLink>

        <NavLink
          to="/app/tasks"
          className={cn(
            "mt-1 flex h-8 items-center gap-2 rounded-md px-3 pr-2 text-sm transition-colors",
            location.pathname === '/app/tasks'
              ? "bg-brand/10 font-medium text-brand"
              : "text-stone-600 hover:bg-brand/5 hover:text-stone-700 font-normal"
          )}
        >
          抓取任务
        </NavLink>

      </nav>
    </div>
  )
}
