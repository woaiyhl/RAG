import React, { lazy, Suspense } from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter, Link, Route, Routes } from 'react-router-dom'
import LandingPage from './components/LandingPage'
import { RuntimeProvider, useRuntimeConfig } from './context/RuntimeConfig'
import './index.css'

const ChatApp = lazy(() => import('./App'))

function ChatRoute() {
  const { config, error, refresh } = useRuntimeConfig()
  if (error) return <main className="connection-state"><h1>暂时无法连接问答服务</h1><p>{error}</p><button className="primary-link" onClick={refresh}>重新连接</button><Link to="/">返回项目首页</Link></main>
  if (!config) return <main className="connection-state" role="status">正在准备工作台…</main>
  return <Suspense fallback={<main className="connection-state" role="status">正在加载工作台…</main>}><ChatApp /></Suspense>
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <BrowserRouter><RuntimeProvider><Routes>
      <Route path="/" element={<LandingPage />} />
      <Route path="/chat" element={<ChatRoute />} />
      <Route path="*" element={<main className="connection-state"><h1>页面不存在</h1><Link to="/">返回项目首页</Link></main>} />
    </Routes></RuntimeProvider></BrowserRouter>
  </React.StrictMode>,
)
