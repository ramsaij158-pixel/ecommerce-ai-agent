'use client'

import { useEffect, useState } from 'react'
import { Download, FileBarChart, RefreshCw } from 'lucide-react'
import { apiClient } from '@/lib/api'
import { formatCurrency } from '@/lib/format'
import { CustomerAnalytics, ProductAnalytics, RevenueAnalytics } from '@/types'
import Button from '@/components/ui/Button'
import EmptyState from '@/components/ui/EmptyState'
import Spinner from '@/components/ui/Spinner'

function downloadCsv<T extends object>(rows: T[], filename: string) {
  if (!rows.length) return
  const headers = Object.keys(rows[0]) as Array<keyof T>
  const escape = (value: unknown) => `"${String(value).replaceAll('"', '""')}"`
  const content = [headers.join(','), ...rows.map((row) => headers.map((header) => escape(row[header])).join(','))].join('\n')
  const url = URL.createObjectURL(new Blob([content], { type: 'text/csv;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}

export default function ReportsPage() {
  const [revenue, setRevenue] = useState<RevenueAnalytics | null>(null)
  const [products, setProducts] = useState<ProductAnalytics[]>([])
  const [customers, setCustomers] = useState<CustomerAnalytics | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState('')

  const loadReport = async () => {
    setIsLoading(true)
    setError('')
    try {
      const [revenueData, productData, customerData] = await Promise.all([
        apiClient.getRevenueAnalytics(30), apiClient.getProductAnalytics(100), apiClient.getCustomerAnalytics(),
      ])
      setRevenue(revenueData)
      setProducts(productData)
      setCustomers(customerData)
    } catch {
      setError('Failed to generate the report from current operational data.')
    } finally {
      setIsLoading(false)
    }
  }

  useEffect(() => { loadReport() }, [])

  return (
    <div>
      <div className="header-main">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Reports</h1>
          <p className="text-slate-500 text-sm mt-1">Export a clean snapshot of your current operations.</p>
        </div>
        <Button variant="secondary" onClick={loadReport} isLoading={isLoading}>
          <RefreshCw className="w-4 h-4" />
          Refresh
        </Button>
      </div>

      {error && <div className="mb-6 p-3 bg-red-50 border border-red-200 rounded-lg text-red-700 text-sm">{error}</div>}
      {isLoading ? <div className="flex justify-center py-20"><Spinner size="lg" /></div> : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="card p-6">
            <FileBarChart className="w-8 h-8 text-cyan-600 mb-4" />
            <h2 className="font-semibold text-slate-900">Sales summary</h2>
            <p className="text-2xl font-bold mt-2">{formatCurrency(revenue?.total_revenue ?? 0)}</p>
            <p className="text-sm text-slate-500 mt-1">{revenue?.order_count ?? 0} orders in the last 30 days</p>
            <Button className="mt-5 w-full" variant="secondary" onClick={() => downloadCsv([
              { period_days: revenue?.period_days ?? 30, total_revenue: revenue?.total_revenue ?? 0, order_count: revenue?.order_count ?? 0, average_order_value: revenue?.average_order_value ?? 0 },
            ], 'sales-summary.csv')}>
              <Download className="w-4 h-4" /> Download CSV
            </Button>
          </div>
          <div className="card p-6">
            <FileBarChart className="w-8 h-8 text-violet-600 mb-4" />
            <h2 className="font-semibold text-slate-900">Product performance</h2>
            <p className="text-2xl font-bold mt-2">{products.length}</p>
            <p className="text-sm text-slate-500 mt-1">Products with recorded sales</p>
            <Button className="mt-5 w-full" variant="secondary" disabled={!products.length} onClick={() => downloadCsv(products, 'product-performance.csv')}>
              <Download className="w-4 h-4" /> Download CSV
            </Button>
          </div>
          <div className="card p-6">
            <FileBarChart className="w-8 h-8 text-emerald-600 mb-4" />
            <h2 className="font-semibold text-slate-900">Customer segments</h2>
            <p className="text-2xl font-bold mt-2">{customers?.total_customers ?? 0}</p>
            <p className="text-sm text-slate-500 mt-1">Customers across {customers?.segments.length ?? 0} segments</p>
            <Button className="mt-5 w-full" variant="secondary" disabled={!customers?.segments.length} onClick={() => downloadCsv(customers?.segments ?? [], 'customer-segments.csv')}>
              <Download className="w-4 h-4" /> Download CSV
            </Button>
          </div>
        </div>
      )}

      {!isLoading && !error && products.length === 0 && <div className="card mt-6"><EmptyState title="No product sales to report yet" description="Seed demo data or create orders to generate reports." /></div>}
    </div>
  )
}
