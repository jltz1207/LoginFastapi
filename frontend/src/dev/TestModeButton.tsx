import { testModeOn, toggleTestMode } from './testMode'

export default function TestModeButton() {
  return (
    <>
      {/* On narrow screens, room to scroll the page content clear of the button. */}
      <div className="h-16 lg:hidden" />
      <button
        type="button"
        aria-pressed={testModeOn}
        title={testModeOn ? 'Using fake data. Click to use the real backend.' : 'Use fake data, no backend needed'}
        onClick={toggleTestMode}
        className={`fixed right-4 bottom-4 z-50 rounded-full px-4 py-2 text-sm font-medium shadow-lg ${
          testModeOn
            ? 'bg-amber-400 text-slate-900 hover:bg-amber-300'
            : 'border border-line bg-raised text-ink hover:bg-line'
        }`}
      >
        {testModeOn ? 'Exit test mode' : 'Test mode'}
      </button>
    </>
  )
}
