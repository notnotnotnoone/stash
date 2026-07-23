import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import './styles/tokens.css'
import App from './App.tsx'
import { UploadPage } from './pages/UploadPage.tsx'
import { DevPage } from './pages/DevPage.tsx'
import { TunePage } from './pages/TunePage.tsx'

// No client-side router exists in this app (single-page today) and this
// doesn't warrant adding one -- these dev/ops-convenience pages are
// selected by query string instead. See
// docs/superpowers/specs/2026-07-21-ingest-upload-and-demo-loader-design.md.
// `?tune=1` is a temporary addition for calibrating MIN_ORB_DISTANCE against
// real data — not part of that spec.
const params = new URLSearchParams(window.location.search)

function RootView() {
  if (params.has('upload')) return <UploadPage />
  if (params.has('dev')) return <DevPage />
  if (params.has('tune')) return <TunePage />
  return <App />
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <RootView />
  </StrictMode>,
)
