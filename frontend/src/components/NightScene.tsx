// Decorative night landscape behind the auth pages: moon, stars and two ridged mountains.

const STARS = [[394, 35], [690, 32], [1137, 32], [330, 142], [142, 180], [1088, 266], [1086, 316], [520, 90], [60, 70], [1210, 150]]
const RIDGES = Array.from({ length: 30 }, (_, i) => i)

function Mountain() {
  return (
    <>
      <path d="M240 366 0 482V612H240Z" fill="#060606" />
      <path d="M240 366 670 612H240Z" fill="url(#rock)" />
      {/* ridges fan out from the summit to the foot of the lit face */}
      <g fill="none" stroke="#a89f90">
        {RIDGES.map((i) => {
          const foot = 250 + 420 * (i / RIDGES.length)
          return (
            <path
              key={i}
              d={`M240 366Q${240 + (foot - 240) * 0.42} ${500 - (i % 5) * 5} ${foot} 612`}
              strokeOpacity={0.08 + (i % 3) * 0.08}
              strokeWidth={i % 4 === 0 ? 2 : 0.8}
            />
          )
        })}
      </g>
      <path d="M240 366 670 612" stroke="#c9c0b0" strokeOpacity="0.35" />
    </>
  )
}

export default function NightScene({ className }: { className?: string }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 1280 720" preserveAspectRatio="xMidYMid slice" className={className}>
      <defs>
        <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#050505" />
          <stop offset="0.4" stopColor="#111110" />
          <stop offset="0.65" stopColor="#2b2822" />
          <stop offset="0.85" stopColor="#0a0a0a" />
        </linearGradient>
        <radialGradient id="halo">
          <stop offset="0" stopColor="#fff" stopOpacity="0.14" />
          <stop offset="1" stopColor="#fff" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="moon" x1="1" y1="0.4" x2="0" y2="0.6">
          <stop offset="0" stopColor="#77756f" />
          <stop offset="0.5" stopColor="#3b3a38" />
          <stop offset="1" stopColor="#161616" />
        </linearGradient>
        <linearGradient id="rock" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#2c2a26" />
          <stop offset="1" stopColor="#080808" />
        </linearGradient>
      </defs>
      <rect width="1280" height="720" fill="url(#sky)" />
      {STARS.map(([x, y]) => <circle key={`${x}-${y}`} cx={x} cy={y} r="1" fill="#fff" opacity="0.7" />)}
      <circle cx="893" cy="178" r="260" fill="url(#halo)" />
      <circle cx="893" cy="178" r="68" fill="url(#moon)" />
      <g fill="#000" opacity="0.09">
        <circle cx="915" cy="150" r="13" />
        <circle cx="932" cy="185" r="9" />
        <circle cx="900" cy="205" r="16" />
        <circle cx="880" cy="160" r="8" />
      </g>
      <path d="M0 455 30 445 60 452 80 442 110 470 400 440 460 418 520 450 645 360 770 450 850 410 890 425 942 397 975 417 1040 390 1110 440 1210 412 1280 388V612H0Z" fill="#12110f" />
      <Mountain />
      <g transform="translate(1350 0) scale(-1 1)"><Mountain /></g>
      <rect y="611" width="1280" height="17" fill="#3a3834" />
      <rect y="628" width="1280" height="92" fill="#000" />
    </svg>
  )
}
