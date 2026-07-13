function ComingSoonPage({ title }: { title: string }) {
  return <div className="flex min-h-64 items-center justify-center rounded-2xl border border-gray-100 bg-white/80 px-5 text-center shadow-sm"><div><p className="text-base font-semibold text-gray-800">{title}</p><p className="mt-1 text-sm text-gray-400">该模块将在接口和权限模型准备后开放。</p></div></div>
}

export function CreatePage() { return <ComingSoonPage title="创作" /> }
export function SocialPage() { return <ComingSoonPage title="社媒" /> }
export function AssetsPage() { return <ComingSoonPage title="资产" /> }
export function ChatPage() { return <ComingSoonPage title="对话" /> }
