import { useEffect, useRef, useState } from 'react'
import { streamChat } from './api.js'

let seq = 0
const nid = () => `m${++seq}`

const QUICK_PROMPTS = [
  '今日巡检，出一份运维日报',
  '逆变器都正常吗？',
  '电池仓温度有没有问题？',
  '今天天气对发电有什么影响？',
]

export default function App() {
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [sessionId] = useState(() => `s-${Date.now()}`)
  const abortRef = useRef(null)
  const bottomRef = useRef(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  function push(msg) {
    setMessages((m) => [...m, msg])
  }
  function patch(id, fn) {
    setMessages((m) => m.map((x) => (x.id === id ? fn(x) : x)))
  }

  async function send(text) {
    const content = (text ?? input).trim()
    if (!content || busy) return
    setInput('')
    setBusy(true)
    push({ id: nid(), role: 'user', content })
    const aid = nid()
    push({ id: aid, role: 'assistant', content: '', status: '' })

    const ctrl = new AbortController()
    abortRef.current = ctrl
    try {
      await streamChat({
        sessionId,
        message: content,
        signal: ctrl.signal,
        onEvent(event, data) {
          if (event === 'status') {
            patch(aid, (x) => ({ ...x, status: data.text }))
          } else if (event === 'token') {
            patch(aid, (x) => ({
              ...x,
              content: x.content + data.text,
              status: '',
            }))
          } else if (event === 'error') {
            patch(aid, (x) => ({
              ...x,
              content: x.content || '',
              status: '',
              error: data.text,
            }))
          } else if (event === 'done') {
            patch(aid, (x) => ({ ...x, status: '' }))
          }
        },
      })
    } catch (e) {
      if (e.name !== 'AbortError') {
        patch(aid, (x) => ({ ...x, error: String(e.message || e) }))
      }
    } finally {
      setBusy(false)
      abortRef.current = null
    }
  }

  function stop() {
    abortRef.current?.abort()
  }

  return (
    <div className="app">
      <header className="header">
        <div className="logo">⚡</div>
        <div>
          <h1>电站运维 Agent</h1>
          <p>CrewAI · 4 角色协作 · 沙箱 · Skills</p>
        </div>
        <a className="header-link" href="/api/tickets" target="_blank" rel="noreferrer">
          工单
        </a>
        <a className="header-link" href="/api/skills" target="_blank" rel="noreferrer">
          技能
        </a>
      </header>

      <main className="chat">
        {messages.length === 0 && (
          <div className="welcome">
            <h2>你好，我是电站运维助手 👷</h2>
            <p>
              说「今日巡检」我会调度 监控值班员 → 故障诊断师 → 工单专员 → 报告官
              四个角色完成全链路运维。也可以随便问点别的。
            </p>
            <div className="quick">
              {QUICK_PROMPTS.map((q) => (
                <button key={q} onClick={() => send(q)}>
                  {q}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((m) => (
          <div key={m.id} className={`msg ${m.role}`}>
            <div className="bubble">
              {m.status && <div className="status">⏳ {m.status}</div>}
              {m.content ? (
                <pre className="content">{m.content}</pre>
              ) : (
                !m.status && <div className="status">思考中…</div>
              )}
              {m.error && <div className="error">⚠️ {m.error}</div>}
            </div>
          </div>
        ))}
        <div ref={bottomRef} />
      </main>

      <footer className="composer">
        <textarea
          value={input}
          placeholder="输入消息，Enter 发送，Shift+Enter 换行"
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault()
              send()
            }
          }}
          rows={2}
        />
        {busy ? (
          <button className="stop" onClick={stop}>
            停止
          </button>
        ) : (
          <button className="send" onClick={() => send()} disabled={!input.trim()}>
            发送
          </button>
        )}
      </footer>
    </div>
  )
}
