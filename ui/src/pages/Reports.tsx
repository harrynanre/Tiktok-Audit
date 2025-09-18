import React, { useState, useEffect } from 'react'
import { Card, Button, Space, Statistic, Row, Col, Table, DatePicker } from 'antd'
import { DownloadOutlined, DollarOutlined, PercentageOutlined } from '@ant-design/icons'
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts'
import { api, downloadFile } from '../api/client'
import dayjs from 'dayjs'

const { RangePicker } = DatePicker

interface ProfitData {
  total_revenue: number
  total_cost: number
  total_profit: number
  average_roi: number
  order_count: number
  profitable_count: number
  negative_count: number
  orders: any[]
}

const Reports: React.FC = () => {
  const [profitData, setProfitData] = useState<ProfitData | null>(null)
  const [loading, setLoading] = useState(false)
  const [dateRange, setDateRange] = useState<[dayjs.Dayjs | null, dayjs.Dayjs | null]>([null, null])

  const fetchProfitData = async () => {
    setLoading(true)
    try {
      const params = new URLSearchParams()
      if (dateRange[0]) params.append('date_from', dateRange[0].format('YYYY-MM-DD'))
      if (dateRange[1]) params.append('date_to', dateRange[1].format('YYYY-MM-DD'))
      
      const response = await api.get(`/audit/profit?${params}`)
      // Transform the new audit_routes response to match expected structure
      const data = response.data
      const transformedData = {
        total_revenue: data.summary?.total_revenue || 0,
        total_cost: data.summary?.total_cost || 0,
        total_profit: data.summary?.total_profit || 0,
        average_roi: (data.summary?.average_roi || 0) / 100, // Convert percentage back to decimal
        order_count: data.summary?.total_orders || 0,
        profitable_count: data.top_profitable?.length || 0,
        negative_count: data.top_losses?.length || 0,
        orders: [...(data.top_profitable || []), ...(data.top_losses || [])].map(order => ({
          order_id: order.order_id,
          sale_price: order.sale_price || 0,
          net_cost: order.net_cost || 0,
          net_profit: order.profit || order.loss || 0,
          roi: order.roi || 0
        }))
      }
      setProfitData(transformedData)
    } catch (error) {
      console.error('Failed to fetch profit data:', error)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchProfitData()
  }, [])

  const handleExportDiscrepancies = () => {
    downloadFile('/export/discrepancies.csv', 'discrepancies.csv')
  }

  const handleExportProfit = () => {
    const params = new URLSearchParams()
    if (dateRange[0]) params.append('date_from', dateRange[0].format('YYYY-MM-DD'))
    if (dateRange[1]) params.append('date_to', dateRange[1].format('YYYY-MM-DD'))
    downloadFile(`/export/profit.csv?${params}`, 'profit.csv')
  }

  const chartData = profitData?.orders.slice(0, 20).map((order, idx) => ({
    name: `Order ${idx + 1}`,
    profit: order.net_profit,
    roi: order.roi * 100
  })) || []

  const orderColumns = [
    {
      title: 'Order ID',
      dataIndex: 'order_id',
      key: 'order_id'
    },
    {
      title: 'Sale Price',
      dataIndex: 'sale_price',
      key: 'sale_price',
      render: (value: number) => `$${value?.toFixed(2)}`
    },
    {
      title: 'Net Cost',
      dataIndex: 'net_cost',
      key: 'net_cost',
      render: (value: number) => `$${value?.toFixed(2)}`
    },
    {
      title: 'Net Profit',
      dataIndex: 'net_profit',
      key: 'net_profit',
      render: (value: number) => (
        <span style={{ color: value > 0 ? 'green' : 'red' }}>
          ${value?.toFixed(2)}
        </span>
      )
    },
    {
      title: 'ROI %',
      dataIndex: 'roi',
      key: 'roi',
      render: (value: number) => `${(value * 100).toFixed(2)}%`
    }
  ]

  return (
    <div>
      <h1>Reports</h1>
      
      <Space direction="vertical" size="large" style={{ width: '100%' }}>
        <Card>
          <Space>
            <RangePicker 
              onChange={(dates) => setDateRange(dates as [dayjs.Dayjs | null, dayjs.Dayjs | null])}
            />
            <Button onClick={fetchProfitData} loading={loading}>
              Update Report
            </Button>
          </Space>
        </Card>

        {profitData && (
          <>
            <Row gutter={16}>
              <Col span={6}>
                <Card>
                  <Statistic
                    title="Total Revenue"
                    value={profitData.total_revenue}
                    prefix={<DollarOutlined />}
                    precision={2}
                  />
                </Card>
              </Col>
              <Col span={6}>
                <Card>
                  <Statistic
                    title="Total Profit"
                    value={profitData.total_profit}
                    prefix={<DollarOutlined />}
                    precision={2}
                    valueStyle={{ color: profitData.total_profit > 0 ? '#3f8600' : '#cf1322' }}
                  />
                </Card>
              </Col>
              <Col span={6}>
                <Card>
                  <Statistic
                    title="Average ROI"
                    value={profitData.average_roi * 100}
                    prefix={<PercentageOutlined />}
                    precision={2}
                    suffix="%"
                  />
                </Card>
              </Col>
              <Col span={6}>
                <Card>
                  <Statistic
                    title="Total Orders"
                    value={profitData.order_count}
                  />
                </Card>
              </Col>
            </Row>

            <Row gutter={16}>
              <Col span={8}>
                <Card>
                  <Statistic
                    title="Profitable Orders"
                    value={profitData.profitable_count}
                    valueStyle={{ color: '#3f8600' }}
                  />
                </Card>
              </Col>
              <Col span={8}>
                <Card>
                  <Statistic
                    title="Loss Orders"
                    value={profitData.negative_count}
                    valueStyle={{ color: '#cf1322' }}
                  />
                </Card>
              </Col>
              <Col span={8}>
                <Card>
                  <Statistic
                    title="Success Rate"
                    value={(profitData.profitable_count / profitData.order_count) * 100}
                    precision={1}
                    suffix="%"
                  />
                </Card>
              </Col>
            </Row>

            <Card title="Profit/ROI Chart">
              <ResponsiveContainer width="100%" height={300}>
                <BarChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="name" />
                  <YAxis yAxisId="left" />
                  <YAxis yAxisId="right" orientation="right" />
                  <Tooltip />
                  <Legend />
                  <Bar yAxisId="left" dataKey="profit" fill="#8884d8" name="Profit ($)" />
                  <Bar yAxisId="right" dataKey="roi" fill="#82ca9d" name="ROI (%)" />
                </BarChart>
              </ResponsiveContainer>
            </Card>

            <Card title="Order Details">
              <Table
                columns={orderColumns}
                dataSource={profitData.orders}
                pagination={{ pageSize: 10 }}
                rowKey="order_id"
              />
            </Card>
          </>
        )}

        <Card title="Export Reports">
          <Space>
            <Button 
              icon={<DownloadOutlined />} 
              onClick={handleExportDiscrepancies}
              type="primary"
            >
              Export Discrepancies CSV
            </Button>
            <Button 
              icon={<DownloadOutlined />} 
              onClick={handleExportProfit}
            >
              Export Profit/Loss CSV
            </Button>
          </Space>
        </Card>
      </Space>
    </div>
  )
}

export default Reports