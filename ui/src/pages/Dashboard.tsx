import React, { useState, useEffect, useRef } from 'react'
import { Card, Row, Col, Statistic, Button, Space, message, Spin, DatePicker, Badge, Progress, Switch, Tag } from 'antd'
import { 
  DownloadOutlined, 
  DollarCircleOutlined, 
  ShoppingCartOutlined,
  WarningOutlined,
  CheckCircleOutlined,
  SyncOutlined,
  CloudDownloadOutlined,
  FileTextOutlined,
  ApiOutlined
} from '@ant-design/icons'
import { api } from '../api/client'
import dayjs, { Dayjs } from 'dayjs'

const { RangePicker } = DatePicker

interface DashboardData {
  metrics: {
    total_orders: number
    total_revenue: number
    total_cost: number
    total_profit: number
    average_roi: number
    profitable_orders: number
    negative_orders: number
    total_discrepancies: number
    critical_discrepancies: number
    high_discrepancies: number
    medium_discrepancies: number
  }
  recent_imports: Array<{
    id: number
    source: string
    filename: string
    status: string
    row_count: number
    created_at: string
  }>
}

const Dashboard: React.FC = () => {
  const [loading, setLoading] = useState(false)
  const [dashboardData, setDashboardData] = useState<DashboardData | null>(null)
  const [dateRange, setDateRange] = useState<[Dayjs | null, Dayjs | null]>([null, null])
  const [lastRefresh, setLastRefresh] = useState<Date>(new Date())
  const [projectJsonUpdatedAt, setProjectJsonUpdatedAt] = useState<string | null>(null)
  const [projectJsonEtag, setProjectJsonEtag] = useState<string | null>(null)
  const [autoRefresh, setAutoRefresh] = useState(false)
  const eventSourceRef = useRef<EventSource | null>(null)

  const fetchDashboardData = async () => {
    setLoading(true)
    try {
      const params: any = {}
      if (dateRange[0]) params.date_from = dateRange[0].format('YYYY-MM-DD')
      if (dateRange[1]) params.date_to = dateRange[1].format('YYYY-MM-DD')
      
      const response = await api.get('/dashboard', { params })
      setDashboardData(response.data)
      setLastRefresh(new Date())
    } catch (error: any) {
      message.error('Failed to load dashboard data')
      console.error('Dashboard error:', error)
    } finally {
      setLoading(false)
    }
  }

  const fetchProjectJsonInfo = async () => {
    try {
      const response = await api.get('/export/project.json')
      const data = response.data
      if (data && data.project) {
        setProjectJsonUpdatedAt(data.project.updated_at)
        // Get ETag from response headers if available
        const etag = response.headers?.etag
        if (etag) {
          setProjectJsonEtag(etag.substring(0, 8))
        }
      }
    } catch (error) {
      console.error('Failed to fetch project JSON info:', error)
    }
  }

  const downloadProjectJson = async () => {
    try {
      const response = await api.get('/export/project.json', {
        params: { download: true },
        responseType: 'blob'
      })
      
      // Create blob and download
      const blob = new Blob([response.data], { type: 'application/json' })
      const url = window.URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      const timestamp = new Date().toISOString().replace(/[:.]/g, '-').slice(0, -5)
      link.download = `project_tiktok_audit.json`
      document.body.appendChild(link)
      link.click()
      document.body.removeChild(link)
      window.URL.revokeObjectURL(url)
      
      message.success('Project JSON downloaded successfully')
    } catch (error) {
      message.error('Failed to download project JSON')
      console.error('Download error:', error)
    }
  }

  const connectSSE = () => {
    if (eventSourceRef.current) {
      eventSourceRef.current.close()
    }

    const eventSource = new EventSource('/events')
    
    eventSource.addEventListener('project_json_updated', (event) => {
      const data = JSON.parse(event.data)
      setProjectJsonUpdatedAt(data.updated_at)
      if (data.etag) {
        setProjectJsonEtag(data.etag.substring(0, 8))
      }
      message.info('Project JSON updated')
    })

    eventSource.addEventListener('heartbeat', () => {
      // Keep connection alive
    })

    eventSource.onerror = () => {
      console.error('SSE connection error')
      setTimeout(() => {
        if (autoRefresh) {
          connectSSE()
        }
      }, 5000)
    }

    eventSourceRef.current = eventSource
  }

  useEffect(() => {
    fetchDashboardData()
    fetchProjectJsonInfo()
    // Auto-refresh every 30 seconds
    const interval = setInterval(fetchDashboardData, 30000)
    return () => clearInterval(interval)
  }, [dateRange])

  useEffect(() => {
    if (autoRefresh) {
      connectSSE()
    } else if (eventSourceRef.current) {
      eventSourceRef.current.close()
      eventSourceRef.current = null
    }
    
    return () => {
      if (eventSourceRef.current) {
        eventSourceRef.current.close()
      }
    }
  }, [autoRefresh])

  const downloadReport = async () => {
    try {
      const params: any = {}
      if (dateRange[0]) params.date_from = dateRange[0].format('YYYY-MM-DD')
      if (dateRange[1]) params.date_to = dateRange[1].format('YYYY-MM-DD')
      
      const response = await api.get('/export/dashboard-report.json', { params })
      
      // Create blob and download
      const blob = new Blob([JSON.stringify(response.data, null, 2)], { type: 'application/json' })
      const url = window.URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      const timestamp = new Date().toISOString().replace(/[:.]/g, '-').slice(0, -5)
      link.download = `dashboard-report-${timestamp}.json`
      document.body.appendChild(link)
      link.click()
      document.body.removeChild(link)
      window.URL.revokeObjectURL(url)
      
      message.success('Dashboard report downloaded successfully')
    } catch (error) {
      message.error('Failed to download dashboard report')
      console.error('Download error:', error)
    }
  }

  const formatCurrency = (value: number) => {
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: 'USD',
      minimumFractionDigits: 2
    }).format(value)
  }

  const formatPercent = (value: number) => {
    return `${(value * 100).toFixed(2)}%`
  }

  if (loading && !dashboardData) {
    return (
      <div style={{ textAlign: 'center', padding: '50px' }}>
        <Spin size="large" />
      </div>
    )
  }

  return (
    <div>
      <div style={{ marginBottom: 24, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <h1>Dashboard</h1>
        <Space>
          <RangePicker
            value={dateRange}
            onChange={(dates) => setDateRange(dates || [null, null])}
            format="YYYY-MM-DD"
          />
          <Button 
            icon={<SyncOutlined />} 
            onClick={fetchDashboardData}
            loading={loading}
          >
            Refresh
          </Button>
          <Button 
            type="primary" 
            icon={<CloudDownloadOutlined />}
            onClick={downloadReport}
          >
            Download Report
          </Button>
        </Space>
      </div>

      {dashboardData && (
        <>
          {/* Key Metrics */}
          <Row gutter={[16, 16]}>
            <Col xs={24} sm={12} md={6}>
              <Card>
                <Statistic
                  title="Total Orders"
                  value={dashboardData.metrics.total_orders}
                  prefix={<ShoppingCartOutlined />}
                  valueStyle={{ color: '#1890ff' }}
                />
              </Card>
            </Col>
            <Col xs={24} sm={12} md={6}>
              <Card>
                <Statistic
                  title="Total Revenue"
                  value={dashboardData.metrics.total_revenue}
                  prefix={<DollarCircleOutlined />}
                  formatter={(value) => formatCurrency(value as number)}
                  valueStyle={{ color: '#52c41a' }}
                />
              </Card>
            </Col>
            <Col xs={24} sm={12} md={6}>
              <Card>
                <Statistic
                  title="Net Profit"
                  value={dashboardData.metrics.total_profit}
                  prefix={<DollarCircleOutlined />}
                  formatter={(value) => formatCurrency(value as number)}
                  valueStyle={{ color: dashboardData.metrics.total_profit >= 0 ? '#52c41a' : '#f5222d' }}
                />
              </Card>
            </Col>
            <Col xs={24} sm={12} md={6}>
              <Card>
                <Statistic
                  title="Average ROI"
                  value={dashboardData.metrics.average_roi}
                  formatter={(value) => formatPercent(value as number)}
                  valueStyle={{ color: dashboardData.metrics.average_roi >= 0.15 ? '#52c41a' : '#faad14' }}
                />
              </Card>
            </Col>
          </Row>

          {/* Order Analysis */}
          <Row gutter={[16, 16]} style={{ marginTop: 24 }}>
            <Col xs={24} md={12}>
              <Card title="Order Analysis">
                <Row gutter={[16, 16]}>
                  <Col span={12}>
                    <Statistic
                      title="Profitable Orders"
                      value={dashboardData.metrics.profitable_orders}
                      prefix={<CheckCircleOutlined style={{ color: '#52c41a' }} />}
                      suffix={`/ ${dashboardData.metrics.total_orders}`}
                    />
                    <Progress
                      percent={(dashboardData.metrics.profitable_orders / Math.max(dashboardData.metrics.total_orders, 1)) * 100}
                      strokeColor="#52c41a"
                      showInfo={false}
                    />
                  </Col>
                  <Col span={12}>
                    <Statistic
                      title="Negative Orders"
                      value={dashboardData.metrics.negative_orders}
                      prefix={<WarningOutlined style={{ color: '#f5222d' }} />}
                      suffix={`/ ${dashboardData.metrics.total_orders}`}
                    />
                    <Progress
                      percent={(dashboardData.metrics.negative_orders / Math.max(dashboardData.metrics.total_orders, 1)) * 100}
                      strokeColor="#f5222d"
                      showInfo={false}
                    />
                  </Col>
                </Row>
              </Card>
            </Col>

            <Col xs={24} md={12}>
              <Card title="Discrepancies">
                <Space direction="vertical" style={{ width: '100%' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span>Critical</span>
                    <Badge 
                      count={dashboardData.metrics.critical_discrepancies} 
                      style={{ backgroundColor: '#f5222d' }}
                    />
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span>High</span>
                    <Badge 
                      count={dashboardData.metrics.high_discrepancies} 
                      style={{ backgroundColor: '#fa8c16' }}
                    />
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span>Medium</span>
                    <Badge 
                      count={dashboardData.metrics.medium_discrepancies} 
                      style={{ backgroundColor: '#faad14' }}
                    />
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 16 }}>
                    <strong>Total</strong>
                    <Badge 
                      count={dashboardData.metrics.total_discrepancies} 
                      style={{ backgroundColor: '#1890ff' }}
                    />
                  </div>
                </Space>
              </Card>
            </Col>
          </Row>

          {/* Project JSON Card */}
          <Card title="Project JSON" style={{ marginTop: 24 }}>
            <Row gutter={[16, 16]} align="middle">
              <Col flex="auto">
                <Space direction="vertical">
                  <div>
                    <strong>Updated at:</strong> {projectJsonUpdatedAt ? dayjs(projectJsonUpdatedAt).format('YYYY-MM-DD HH:mm:ss') : 'Loading...'}
                  </div>
                  {projectJsonEtag && (
                    <div>
                      <strong>ETag:</strong> <Tag color="blue">{projectJsonEtag}</Tag>
                    </div>
                  )}
                  <Space>
                    <span>Auto-refresh:</span>
                    <Switch
                      checked={autoRefresh}
                      onChange={setAutoRefresh}
                      checkedChildren="ON"
                      unCheckedChildren="OFF"
                    />
                    {autoRefresh && <Badge status="processing" text="Live updates" />}
                  </Space>
                </Space>
              </Col>
              <Col>
                <Button 
                  type="primary" 
                  icon={<FileTextOutlined />}
                  onClick={downloadProjectJson}
                  size="large"
                >
                  Download Project JSON
                </Button>
              </Col>
            </Row>
          </Card>

          {/* Recent Imports */}
          <Card title="Recent Imports" style={{ marginTop: 24 }}>
            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%' }}>
                <thead>
                  <tr>
                    <th style={{ textAlign: 'left', padding: '8px' }}>Source</th>
                    <th style={{ textAlign: 'left', padding: '8px' }}>File</th>
                    <th style={{ textAlign: 'left', padding: '8px' }}>Status</th>
                    <th style={{ textAlign: 'left', padding: '8px' }}>Rows</th>
                    <th style={{ textAlign: 'left', padding: '8px' }}>Date</th>
                  </tr>
                </thead>
                <tbody>
                  {dashboardData.recent_imports.map(imp => (
                    <tr key={imp.id}>
                      <td style={{ padding: '8px' }}>
                        <Badge 
                          status={(imp.source_type || imp.source) === 'tiktok' ? 'processing' : (imp.source_type || imp.source) === 'va' ? 'warning' : 'success'} 
                          text={(imp.source_type || imp.source || 'unknown').toUpperCase()} 
                        />
                      </td>
                      <td style={{ padding: '8px' }}>{imp.file_name || imp.filename || 'N/A'}</td>
                      <td style={{ padding: '8px' }}>
                        <Badge 
                          status={imp.status === 'completed' ? 'success' : imp.status === 'failed' ? 'error' : 'processing'} 
                          text={imp.status} 
                        />
                      </td>
                      <td style={{ padding: '8px' }}>{imp.records_processed || imp.row_count || '-'}</td>
                      <td style={{ padding: '8px' }}>{dayjs(imp.created_at).format('YYYY-MM-DD HH:mm')}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          {/* Last Refresh */}
          <div style={{ textAlign: 'center', marginTop: 24, color: '#999' }}>
            Last refreshed: {lastRefresh.toLocaleTimeString()} (Auto-refresh every 30s)
          </div>
        </>
      )}
    </div>
  )
}

export default Dashboard