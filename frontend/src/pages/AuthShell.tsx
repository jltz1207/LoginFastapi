import type { ReactNode } from 'react'
import NightScene from '../components/NightScene'

export default function AuthShell({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="relative isolate flex min-h-screen items-center justify-center bg-black px-4 py-8">
      <NightScene className="fixed inset-0 -z-10 size-full" />
      <div className="w-full max-w-[424px] rounded-xl border-2 border-white/30 bg-black/45 px-6 py-9 text-white shadow-[0_0_16px_rgb(255_255_255/0.25)] backdrop-blur-md sm:px-10">
        <h1 className="text-center text-4xl font-bold">AsistAI</h1>
        <p className="mt-2 mb-7 text-center text-sm text-white/75">{title}</p>
        {children}
      </div>
    </div>
  )
}
