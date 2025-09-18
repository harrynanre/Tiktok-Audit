import React, { useState, useEffect } from 'react'
import { Table, Tag, Input, Select, Space, Button, Drawer } from 'antd'
import { SearchOutlined, EyeOutlined } from '@ant-design/icons'
import { api } from '../api/client'
import { useNavigate } from 'react-router-dom'

const { Search } = Input
const { Option } = Select

interface Discrepancy {
  id: number
  order_id: string
  flag_type: string
  severity: string
  details: any
  created_at: string
}

const AuditQueue: React.FC = () => {
  const [discrepancies, setDiscrepancies] = useState<Discrepancy[]>([])
  const [loading, setLoading] = useState(false)
  const [filters, setFilters] = useState({
    severity: '',
    flag_type: '',
    search: ''
  })
  const navigate = useNavigate()

  const fetchDiscrepancies = async () => {
    setLoading(true)
    try {
      const params = new URLSearchParams()
      if (filters.severity) params.append('severity', filters.severity)
      if (filters.flag_type) params.append('flag_type', filters.flag_type)
      
      const response = await api.get(`/audit/discrepancies?${params}`)
      // The new audit_routes returns a different structure with 'discrepancies' array
      setDiscrepancies(response.data.discrepancies || response.data)
    } catch (error) {
      console.error('Failed to fetch discrepancies:', error)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchDiscrepancies()
  }, [filters])

  const getSeverityColor = (severity: string) => {
    switch (severity) {
      case 'high':
        return 'red'
      case 'medium':
        return 'orange'
      case 'low':
        return 'blue'
      default:
        return 'default'
    }
  }

  const getFlagTypeLabel = (flag: string) => {
    const labels: {[key: string]: string} = {
      'PRICE_MISMATCH_SALE': 'Sale Price Mismatch',
      'PRICE_MISMATCH_BUY': 'Buy Price Mismatch',
      'QTY_MISMATCH': 'Quantity Mismatch',
      'ADDRESS_MISMATCH': 'Address Mismatch',
      'SPLIT_SHIP_OPEN': 'Split Shipment Incomplete',
      'LOW_MARGIN': 'Low Margin',
      'NEGATIVE_PROFIT': 'Negative Profit',
      'MISSING_TRACKING': 'Missing Tracking',
      'MISSING_AMAZON_ID': 'Missing Amazon ID',
      'REFUND_OR_RETURN': 'Refund/Return',
      'DATA_GAP': 'Data Gap'
    }
    return labels[flag] || flag
  }

  const columns = [
    {
      title: 'Order ID',
      dataIndex: ['order', 'tiktok_order_id'],
      key: 'order_id',
      render: (orderId: string, record: any) => {
        const displayOrderId = orderId || record.order?.tiktok_order_id
        return (
          <Button 
            type="link" 
            onClick={() => navigate(`/order/${displayOrderId}`)}
            icon={<EyeOutlined />}
          >
            {displayOrderId}
          </Button>
        )
      }
    },
    {
      title: 'Flag Type',
      dataIndex: 'flag_type',
      key: 'flag_type',
      render: (flag: string) => (
        <Tag>{getFlagTypeLabel(flag)}</Tag>
      )
    },
    {
      title: 'Severity',
      dataIndex: 'severity',
      key: 'severity',
      render: (severity: string) => (
        <Tag color={getSeverityColor(severity)}>
          {severity.toUpperCase()}
        </Tag>
      )
    },
    {
      title: 'Details',
      dataIndex: 'description',
      key: 'details',
      render: (description: string, record: any) => (
        <span>{description || record.details?.message || JSON.stringify(record.details || {}).substring(0, 50)}...</span>
      )
    },
    {
      title: 'Date',
      dataIndex: 'created_at',
      key: 'created_at',
      render: (date: string) => new Date(date).toLocaleDateString()
    }
  ]

  return (
    <div>
      <h1>Audit Queue</h1>
      
      <Space style={{ marginBottom: 16 }}>
        <Search
          placeholder="Search order ID"
          onSearch={(value) => setFilters({ ...filters, search: value })}
          style={{ width: 200 }}
        />
        <Select
          placeholder="Severity"
          style={{ width: 150 }}
          allowClear
          onChange={(value) => setFilters({ ...filters, severity: value || '' })}
        >
          <Option value="high">High</Option>
          <Option value="medium">Medium</Option>
          <Option value="low">Low</Option>
        </Select>
        <Select
          placeholder="Flag Type"
          style={{ width: 200 }}
          allowClear
          onChange={(value) => setFilters({ ...filters, flag_type: value || '' })}
        >
          <Option value="PRICE_MISMATCH_SALE">Sale Price Mismatch</Option>
          <Option value="PRICE_MISMATCH_BUY">Buy Price Mismatch</Option>
          <Option value="QTY_MISMATCH">Quantity Mismatch</Option>
          <Option value="ADDRESS_MISMATCH">Address Mismatch</Option>
          <Option value="SPLIT_SHIP_OPEN">Split Shipment</Option>
          <Option value="LOW_MARGIN">Low Margin</Option>
          <Option value="NEGATIVE_PROFIT">Negative Profit</Option>
          <Option value="MISSING_TRACKING">Missing Tracking</Option>
          <Option value="MISSING_AMAZON_ID">Missing Amazon ID</Option>
          <Option value="REFUND_OR_RETURN">Refund/Return</Option>
          <Option value="DATA_GAP">Data Gap</Option>
        </Select>
        <Button onClick={fetchDiscrepancies}>Refresh</Button>
      </Space>

      <Table
        columns={columns}
        dataSource={discrepancies}
        loading={loading}
        rowKey="id"
        pagination={{ pageSize: 20 }}
      />
    </div>
  )
}

export default AuditQueue