import { NavLink } from 'react-router-dom'
import { cn } from '@/lib/utils'
import {
  LayoutDashboard, ListTodo, Search, UserCircle,
} from 'lucide-react'

const modules = [
  { key: 'workspace', label: '工作台', icon: LayoutDashboard, to: '/app/workspace', color: null },
  { key: 'discover', label: '选品', icon: Search, to: '/app/discover', color: 'brand' },
  { key: 'tasks', label: '任务', icon: ListTodo, to: '/app/tasks', color: null },
]

export function IconBar() {
  return (
    <div className="hidden md:flex fixed left-0 z-50 top-0 h-screen flex-col items-center w-[68px] pt-3 pb-3 bg-white border-r border-gray-100/60">
      <nav className="flex flex-col gap-3.5 flex-1 w-full items-center px-[10px]">
        {modules.map((mod, i) => (
          <div key={mod.key}>
            {i === 1 && <div className="my-2.5 h-px w-7 bg-gray-200" />}
            <NavLink
              title={mod.label}
              to={mod.to}
              className="relative group flex flex-col items-center w-full"
            >
              {({ isActive }) => {
                const isBrand = mod.color === 'brand'
                const isOrange = mod.color === 'orange'
                const active = isActive
                return (
                  <>
                    <div className={cn(
                      "relative flex items-center justify-center size-9 rounded-[9px] transition-all duration-150",
                      active && isBrand && "bg-brand/10 text-brand",
                      active && isOrange && "bg-orange-50 text-orange-500",
                      active && !isBrand && !isOrange && "bg-gray-100 text-gray-900",
                      !active && isOrange && "text-gray-500 group-hover:bg-orange-50/60 group-hover:text-orange-500",
                      !active && !isOrange && !isBrand && "text-gray-500 group-hover:bg-gray-50 group-hover:text-gray-700",
                    )}>
                      {mod.icon && <mod.icon className="size-[18px]" strokeWidth={1.8} />}
                    </div>
                    <span className={cn(
                      "text-[10px] leading-tight whitespace-nowrap",
                      active ? "font-semibold text-brand" : "font-medium text-gray-600"
                    )}>
                      {mod.label}
                    </span>
                    {active && <div className="absolute left-[-10px] top-1/2 -translate-y-1/2 w-[3px] h-5 rounded-r-full bg-brand" />}
                  </>
                )
              }}
            </NavLink>
          </div>
        ))}
      </nav>
      <div className="mb-3">
        <a href="/login" title="登录" aria-label="登录" className="flex size-8 items-center justify-center rounded-full border border-brand/20 text-brand transition-colors hover:border-brand/40 hover:bg-brand/5">
          <UserCircle className="size-4" aria-hidden="true" />
        </a>
      </div>
    </div>
  )
}
