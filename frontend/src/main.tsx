import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import ThemeToggle from './ThemeToggle.tsx'
import AppErrorBoundary from './AppErrorBoundary.tsx'
import './dark-theme.css'
import './design-system.css'
import './visual-refresh.css'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <AppErrorBoundary>
      <App />
      <ThemeToggle />
    </AppErrorBoundary>
  </StrictMode>,
)
