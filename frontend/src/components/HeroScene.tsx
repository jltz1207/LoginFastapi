// Decorative dark workspace behind the "new knowledge base" banner: lamp light, books and a laptop.
export default function HeroScene({ className }: { className?: string }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 802 172" preserveAspectRatio="xMidYMid slice" className={className}>
      <defs>
        <linearGradient id="hero-wall" x1="0" y1="0" x2="1" y2="0.3">
          <stop offset="0" stopColor="#3a2417" />
          <stop offset="0.5" stopColor="#1b1715" />
          <stop offset="1" stopColor="#0f1518" />
        </linearGradient>
        <radialGradient id="hero-lamp">
          <stop offset="0" stopColor="#e09a55" stopOpacity="0.55" />
          <stop offset="1" stopColor="#e09a55" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="hero-screen" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#5d6a72" />
          <stop offset="1" stopColor="#232a2f" />
        </linearGradient>
      </defs>
      <rect width="802" height="172" fill="url(#hero-wall)" />
      <circle cx="105" cy="62" r="170" fill="url(#hero-lamp)" />
      <path d="M78 62 92 28h26l14 34Z" fill="#c98a4e" opacity="0.75" />
      <path d="M105 62v88M85 150h40" stroke="#120c08" strokeWidth="4" />
      <g opacity="0.8">
        <rect x="160" y="136" width="96" height="14" rx="2" fill="#4c3324" />
        <rect x="168" y="123" width="84" height="13" rx="2" fill="#2d3b40" />
        <rect x="163" y="111" width="80" height="12" rx="2" fill="#5a4030" />
      </g>
      <path d="M590 60h158l16 90H574Z" fill="url(#hero-screen)" opacity="0.8" />
      <rect y="150" width="802" height="22" fill="#0b0807" />
      <rect width="802" height="172" fill="#000" opacity="0.25" />
    </svg>
  )
}
