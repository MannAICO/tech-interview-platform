import { useEffect, useRef, useState } from 'react'

// Live room connection with automatic reconnect. `auth` is "token=<jwt>" or "invite=<token>".
export function useRoom(interviewId: string | undefined, auth: string | null, onMessage: (m: any) => void) {
  const [connected, setConnected] = useState(false)
  const ws = useRef<WebSocket | null>(null)
  const handler = useRef(onMessage)
  handler.current = onMessage

  useEffect(() => {
    if (!interviewId || !auth) return
    let stop = false, retry = 0, timer: number | undefined
    const connect = () => {
      const proto = location.protocol === 'https:' ? 'wss' : 'ws'
      const sock = new WebSocket(`${proto}://${location.host}/ws/interviews/${interviewId}?${auth}`)
      ws.current = sock
      sock.onopen = () => { setConnected(true); retry = 0 }
      sock.onmessage = e => { try { handler.current(JSON.parse(e.data)) } catch { /* ignore */ } }
      sock.onclose = ev => {
        setConnected(false)
        if (stop || ev.code >= 4000) return              // 4xxx = refused (ended, bad link): don't retry
        timer = window.setTimeout(connect, Math.min(8000, 500 * 2 ** retry++))
      }
    }
    connect()
    const ping = window.setInterval(() => ws.current?.readyState === 1 && ws.current.send('{"type":"ping"}'), 25000)
    return () => { stop = true; clearTimeout(timer); clearInterval(ping); ws.current?.close() }
  }, [interviewId, auth])

  const send = (msg: unknown) => { if (ws.current?.readyState === 1) ws.current.send(JSON.stringify(msg)) }
  return { connected, send }
}
