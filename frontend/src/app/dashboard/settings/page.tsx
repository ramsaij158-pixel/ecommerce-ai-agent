'use client'

import { useState } from 'react'
import { CheckCircle2, XCircle, LogOut, KeyRound } from 'lucide-react'
import { apiClient } from '@/lib/api'
import { useAuth } from '@/context/AuthContext'
import Button from '@/components/ui/Button'

export default function SettingsPage() {
  const { user, logout } = useAuth()
  const [isChecking, setIsChecking] = useState(false)
  const [status, setStatus] = useState<'idle' | 'ok' | 'error'> ('idle')
  const [info, setInfo] = useState<{ name: string; version: string; description: string } | null>(null)
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [passwordStatus, setPasswordStatus] = useState<'idle' | 'saving' | 'success' | 'error'>('idle')
  const [passwordMessage, setPasswordMessage] = useState('')

  const apiBaseUrl = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8001'
  const appName = process.env.NEXT_PUBLIC_APP_NAME || 'E-commerce AI Operations'
  const appVersion = process.env.NEXT_PUBLIC_APP_VERSION || '1.0.0'

  const testConnection = async () => {
    setIsChecking(true)
    setStatus('idle')
    try {
      await apiClient.getHealth()
      const infoData = await apiClient.getInfo()
      setInfo(infoData)
      setStatus('ok')
    } catch {
      setStatus('error')
      setInfo(null)
    } finally {
      setIsChecking(false)
    }
  }

  const submitPasswordChange = async (event: React.FormEvent) => {
    event.preventDefault()
    setPasswordMessage('')
    if (newPassword.length < 12) {
      setPasswordStatus('error')
      setPasswordMessage('New password must contain at least 12 characters.')
      return
    }
    if (newPassword !== confirmPassword) {
      setPasswordStatus('error')
      setPasswordMessage('New password and confirmation do not match.')
      return
    }

    setPasswordStatus('saving')
    try {
      await apiClient.changePassword(currentPassword, newPassword)
      setCurrentPassword('')
      setNewPassword('')
      setConfirmPassword('')
      setPasswordStatus('success')
      setPasswordMessage('Password changed successfully. Use it for both dashboards.')
    } catch (error: any) {
      setPasswordStatus('error')
      setPasswordMessage(error.response?.data?.detail || 'Unable to change password.')
    }
  }

  return (
    <div className="max-w-2xl">
      <div className="header-main">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Settings</h1>
          <p className="text-slate-500 text-sm mt-1">Account and connection details</p>
        </div>
      </div>

      <div className="card p-6 mb-6">
        <h2 className="font-semibold text-slate-900 mb-4">Account</h2>
        <div className="space-y-3 text-sm">
          <div className="flex justify-between">
            <span className="text-slate-500">Email</span>
            <span className="font-medium text-slate-900">{user?.email}</span>
          </div>
        </div>
        <div className="mt-6">
          <Button variant="secondary" onClick={logout}>
            <LogOut className="w-4 h-4" />
            Log out
          </Button>
        </div>
      </div>

      <div className="card p-6 mb-6">
        <div className="flex items-center gap-2 mb-4">
          <KeyRound className="w-5 h-5 text-primary-500" />
          <h2 className="font-semibold text-slate-900">Change password</h2>
        </div>
        <form onSubmit={submitPasswordChange} className="space-y-4">
          <div>
            <label htmlFor="current-password" className="block text-sm font-medium text-slate-700 mb-1.5">Current password</label>
            <input id="current-password" className="input-field" type="password" autoComplete="current-password" value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} required />
          </div>
          <div>
            <label htmlFor="new-password" className="block text-sm font-medium text-slate-700 mb-1.5">New password</label>
            <input id="new-password" className="input-field" type="password" autoComplete="new-password" minLength={12} value={newPassword} onChange={(event) => setNewPassword(event.target.value)} required />
            <p className="text-xs text-slate-500 mt-1">Use at least 12 characters and store it in a password manager.</p>
          </div>
          <div>
            <label htmlFor="confirm-password" className="block text-sm font-medium text-slate-700 mb-1.5">Confirm new password</label>
            <input id="confirm-password" className="input-field" type="password" autoComplete="new-password" minLength={12} value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} required />
          </div>
          {passwordMessage && (
            <div className={`rounded-lg border p-3 text-sm ${passwordStatus === 'success' ? 'border-green-200 bg-green-50 text-green-700' : 'border-red-200 bg-red-50 text-red-700'}`}>
              {passwordMessage}
            </div>
          )}
          <Button type="submit" isLoading={passwordStatus === 'saving'}>
            Change password
          </Button>
        </form>
      </div>

      <div className="card p-6">
        <h2 className="font-semibold text-slate-900 mb-4">Application</h2>
        <div className="space-y-3 text-sm mb-6">
          <div className="flex justify-between">
            <span className="text-slate-500">App Name</span>
            <span className="font-medium text-slate-900">{appName}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-500">Frontend Version</span>
            <span className="font-medium text-slate-900">{appVersion}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-500">API Base URL</span>
            <span className="font-medium text-slate-900">{apiBaseUrl}</span>
          </div>
          {info && (
            <>
              <div className="flex justify-between">
                <span className="text-slate-500">Backend Service</span>
                <span className="font-medium text-slate-900">{info.name}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Backend Version</span>
                <span className="font-medium text-slate-900">{info.version}</span>
              </div>
            </>
          )}
        </div>

        <div className="flex items-center gap-4">
          <Button variant="secondary" onClick={testConnection} isLoading={isChecking}>
            Test Connection
          </Button>
          {status === 'ok' && (
            <span className="flex items-center gap-1.5 text-sm text-green-600 font-medium">
              <CheckCircle2 className="w-4 h-4" />
              Connected
            </span>
          )}
          {status === 'error' && (
            <span className="flex items-center gap-1.5 text-sm text-red-600 font-medium">
              <XCircle className="w-4 h-4" />
              Unable to reach backend
            </span>
          )}
        </div>
      </div>
    </div>
  )
}
