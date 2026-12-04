import { AnimatePresence, motion } from 'framer-motion'
import { CheckCircle2, Info, X, XCircle } from 'lucide-react'
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react'

type ToastTone = 'success' | 'info' | 'error'
interface ToastItem { id: number; message: string; tone: ToastTone }
interface ToastContextValue { notify: (message: string, tone?: ToastTone) => void }
const ToastContext = createContext<ToastContextValue | null>(null)
const icons = { success: CheckCircle2, info: Info, error: XCircle }

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([])
  const dismiss = useCallback((id: number) => setItems((current) => current.filter((item) => item.id !== id)), [])
  const notify = useCallback((message: string, tone: ToastTone = 'success') => {
    const id = Date.now() + Math.floor(Math.random() * 1000)
    setItems((current) => [...current, { id, message, tone }])
    window.setTimeout(() => dismiss(id), 3800)
  }, [dismiss])
  const value = useMemo(() => ({ notify }), [notify])
  return <ToastContext.Provider value={value}>{children}<div className="toast-stack" aria-live="polite" aria-relevant="additions">
    <AnimatePresence>{items.map((item) => { const Icon = icons[item.tone]; return <motion.div key={item.id} className={`toast toast--${item.tone}`} role="status" initial={{ opacity: 0, x: 24 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 16 }}><Icon size={18} /><span>{item.message}</span><button className="toast__close" aria-label="Dismiss notification" onClick={() => dismiss(item.id)}><X size={15} /></button></motion.div> })}</AnimatePresence>
  </div></ToastContext.Provider>
}

export function useToast() {
  const context = useContext(ToastContext)
  if (!context) throw new Error('useToast must be used inside ToastProvider')
  return context
}

export function Toast({ message, tone = 'success' }: { message: string; tone?: ToastTone }) {
  const Icon = icons[tone]
  return <div className={`toast toast--${tone}`} role="status"><Icon size={18} /><span>{message}</span></div>
}
