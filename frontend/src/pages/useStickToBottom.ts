import { useCallback, useRef, useState } from 'react'

const NEAR_PX = 80

/**
 * Keeps a scroll area at the bottom while its content grows, until the user scrolls up.
 * Scrolling back down near the bottom, or scrollToBottom(), follows the content again.
 */
export function useStickToBottom<T extends HTMLElement>() {
  const scrollerRef = useRef<T>(null)
  const followingRef = useRef(true)
  const lastTopRef = useRef(0)
  const [following, setFollowing] = useState(true)

  const follow = useCallback((value: boolean) => {
    followingRef.current = value
    setFollowing(value)
  }, [])

  /** Runs a change that can resize the scroll area, then restores the position. */
  const keepPosition = useCallback((change?: () => void) => {
    const el = scrollerRef.current
    const top = el?.scrollTop ?? 0
    change?.()
    if (!el) return
    el.scrollTop = followingRef.current ? el.scrollHeight : top
    lastTopRef.current = el.scrollTop
  }, [])

  const scrollToBottom = useCallback(() => {
    follow(true)
    keepPosition()
  }, [follow, keepPosition])

  const onScroll = useCallback(() => {
    const el = scrollerRef.current
    if (!el) return
    const distance = el.scrollHeight - el.scrollTop - el.clientHeight
    const movedUp = el.scrollTop < lastTopRef.current
    lastTopRef.current = el.scrollTop
    // Any move up stops following, even a small one: otherwise the next token would pull the user back.
    if (distance <= 2) follow(true)
    else if (movedUp) follow(false)
    else if (distance < NEAR_PX) follow(true)
  }, [follow])

  return { scrollerRef, following, onScroll, keepPosition, scrollToBottom }
}
