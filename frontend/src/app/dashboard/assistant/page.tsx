'use client'

import { FormEvent, useState } from 'react'
import { Bot, Send, Sparkles } from 'lucide-react'
import { apiClient } from '@/lib/api'
import Button from '@/components/ui/Button'

const SUGGESTIONS = [
  'What needs attention today?',
  'Summarize sales performance',
  'Which inventory should I reorder?',
]

export default function AssistantPage() {
  const [question, setQuestion] = useState(SUGGESTIONS[0])
  const [answer, setAnswer] = useState('Ask a question about live sales, inventory, or customer operations.')
  const [source, setSource] = useState<'groq' | 'local' | null>(null)
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState('')

  const ask = async (event?: FormEvent, suggested?: string) => {
    event?.preventDefault()
    const prompt = suggested || question
    if (!prompt.trim()) return
    setQuestion(prompt)
    setIsLoading(true)
    setError('')
    try {
      const response = await apiClient.askAssistant(prompt)
      setAnswer(response.answer)
      setSource(response.source)
    } catch {
      setError('The assistant could not analyze the current operations data.')
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <div className="max-w-4xl">
      <div className="header-main">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">AI Operations Assistant</h1>
          <p className="text-slate-500 text-sm mt-1">Ask focused questions about the live operational data.</p>
        </div>
      </div>

      <div className="card p-6 mb-6 bg-gradient-to-br from-slate-900 to-slate-800 text-white border-0">
        <div className="flex items-start gap-4">
          <div className="w-11 h-11 rounded-xl bg-cyan-500/20 text-cyan-300 flex items-center justify-center shrink-0">
            <Bot className="w-6 h-6" />
          </div>
          <div>
            <p className="font-semibold">Operational intelligence, grounded in your data</p>
            <p className="text-sm text-slate-300 mt-1">The assistant uses Groq when configured and falls back to local live metrics otherwise.</p>
          </div>
        </div>
      </div>

      <div className="flex flex-wrap gap-2 mb-6">
        {SUGGESTIONS.map((suggestion) => (
          <button key={suggestion} type="button" onClick={() => ask(undefined, suggestion)} className="btn btn-secondary text-sm">
            <Sparkles className="w-3.5 h-3.5 text-cyan-600" />
            {suggestion}
          </button>
        ))}
      </div>

      <div className="card p-6">
        <form onSubmit={(event) => ask(event)} className="flex gap-3 mb-6">
          <input className="input-field" value={question} onChange={(event) => setQuestion(event.target.value)} maxLength={1000} />
          <Button type="submit" isLoading={isLoading} disabled={!question.trim()}>
            <Send className="w-4 h-4" />
            Ask
          </Button>
        </form>
        {error && <p className="text-sm text-red-600 mb-4">{error}</p>}
        <div className="bg-slate-50 border border-slate-100 rounded-xl p-5 min-h-32">
          <div className="flex items-center gap-2 mb-3">
            <Bot className="w-4 h-4 text-cyan-600" />
            <span className="font-medium text-sm text-slate-800">AI response</span>
            {source && <span className="text-xs bg-white border border-slate-200 rounded-full px-2 py-0.5 text-slate-500">{source === 'groq' ? 'Groq' : 'Local insight'}</span>}
          </div>
          <p className="text-slate-700 leading-relaxed">{answer}</p>
        </div>
      </div>
    </div>
  )
}
