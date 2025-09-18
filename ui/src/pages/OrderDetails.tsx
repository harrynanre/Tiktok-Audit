import React, { useState, useEffect } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { Card, Descriptions, Tag, Space, Button, Spin, Alert, Row, Col, Divider } from 'antd'
import { ArrowLeftOutlined } from '@ant-design/icons'
import { api } from '../api/client'

interface OrderData {
  tiktok_order_id: string
  customer_name: string
  city: string
  state: string
  qty: number
  sale_price: number
  tiktok_fee: number
  order_date: string
  va_data: any
  amazon_data: any[]
  net_profit: number
  roi: number
  discrepancies: any[]
}

const OrderDetails: React.FC = () => {
  const { orderId } = useParams()
  const navigate = useNavigate()
  const [order, setOrder] = useState<OrderData | null>(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    fetchOrder()
  }, [orderId])

  const fetchOrder = async () => {
    setLoading(true)
    try {
      const response = await api.get(`/orders/${orderId}`)
      setOrder(response.data)
    } catch (error) {
      console.error('Failed to fetch order:', error)
    } finally {
      setLoading(false)
    }
  }

  const getSeverityColor = (severity: string) => {
    switch (severity) {
      case 'high': return 'red'
      case 'medium': return 'orange'
      case 'low': return 'blue'
      default: return 'default'
    }
  }

  if (loading) {
    return <Spin size="large" style={{ display: 'block', margin: '100px auto' }} />
  }

  if (!order) {
    return <Alert message="Order not found" type="error" />
  }

  return (
    <div>
      <Space style={{ marginBottom: 16 }}>
        <Button 
          icon={<ArrowLeftOutlined />} 
          onClick={() => navigate(-1)}
        >
          Back
        </Button>
        <h1 style={{ margin: 0 }}>Order {orderId}</h1>
      </Space>

      <Row gutter={16}>
        <Col span={8}>
          <Card title="TikTok Data" style={{ marginBottom: 16 }}>
            <Descriptions column={1} size="small">
              <Descriptions.Item label="Order ID">
                {order.tiktok_order_id}
              </Descriptions.Item>
              <Descriptions.Item label="Customer">
                {order.customer_name}
              </Descriptions.Item>
              <Descriptions.Item label="Location">
                {order.city}, {order.state}
              </Descriptions.Item>
              <Descriptions.Item label="Quantity">
                {order.qty}
              </Descriptions.Item>
              <Descriptions.Item label="Sale Price">
                ${order.sale_price?.toFixed(2)}
              </Descriptions.Item>
              <Descriptions.Item label="TikTok Fee">
                ${order.tiktok_fee?.toFixed(2)}
              </Descriptions.Item>
              <Descriptions.Item label="Order Date">
                {order.order_date ? new Date(order.order_date).toLocaleDateString() : 'N/A'}
              </Descriptions.Item>
            </Descriptions>
          </Card>
        </Col>

        <Col span={8}>
          <Card title="VA Sheet Data" style={{ marginBottom: 16 }}>
            {order.va_data ? (
              <Descriptions column={1} size="small">
                <Descriptions.Item label="Order ID">
                  {order.va_data.order_id}
                </Descriptions.Item>
                <Descriptions.Item label="Product">
                  {order.va_data.product}
                </Descriptions.Item>
                <Descriptions.Item label="Quantity">
                  {order.va_data.qty}
                </Descriptions.Item>
                <Descriptions.Item label="Sourcing Price">
                  ${order.va_data.sourcing_price?.toFixed(2)}
                </Descriptions.Item>
                <Descriptions.Item label="Selling Price">
                  ${order.va_data.selling_price?.toFixed(2)}
                </Descriptions.Item>
                <Descriptions.Item label="Net Profit">
                  ${order.va_data.net_profit?.toFixed(2)}
                </Descriptions.Item>
                <Descriptions.Item label="Amazon IDs">
                  {order.va_data.amazon_order_ids?.join(', ') || 'None'}
                </Descriptions.Item>
                <Descriptions.Item label="Tracking">
                  {order.va_data.tracking_no || 'None'}
                </Descriptions.Item>
              </Descriptions>
            ) : (
              <Alert message="No VA data found" type="warning" />
            )}
          </Card>
        </Col>

        <Col span={8}>
          <Card title="Amazon Data" style={{ marginBottom: 16 }}>
            {order.amazon_data && order.amazon_data.length > 0 ? (
              order.amazon_data.map((amazon: any, idx: number) => (
                <div key={idx}>
                  {idx > 0 && <Divider />}
                  <Descriptions column={1} size="small">
                    <Descriptions.Item label="Order ID">
                      {amazon.amazon_order_id}
                    </Descriptions.Item>
                    <Descriptions.Item label="Product">
                      {amazon.product}
                    </Descriptions.Item>
                    <Descriptions.Item label="Quantity">
                      {amazon.qty}
                    </Descriptions.Item>
                    <Descriptions.Item label="Price">
                      ${amazon.price?.toFixed(2)}
                    </Descriptions.Item>
                    <Descriptions.Item label="Location">
                      {amazon.city}, {amazon.state}
                    </Descriptions.Item>
                    <Descriptions.Item label="Status">
                      <Tag>{amazon.ship_status}</Tag>
                    </Descriptions.Item>
                  </Descriptions>
                </div>
              ))
            ) : (
              <Alert message="No Amazon data found" type="warning" />
            )}
          </Card>
        </Col>
      </Row>

      <Card title="Profit Analysis">
        <Row gutter={16}>
          <Col span={12}>
            <Descriptions column={2}>
              <Descriptions.Item label="Net Profit">
                <span style={{ 
                  color: (order.net_profit || 0) > 0 ? 'green' : 'red',
                  fontWeight: 'bold',
                  fontSize: '16px'
                }}>
                  ${order.net_profit?.toFixed(2)}
                </span>
              </Descriptions.Item>
              <Descriptions.Item label="ROI">
                <span style={{ 
                  color: (order.roi || 0) > 0.15 ? 'green' : 'orange',
                  fontWeight: 'bold',
                  fontSize: '16px'
                }}>
                  {((order.roi || 0) * 100).toFixed(2)}%
                </span>
              </Descriptions.Item>
            </Descriptions>
          </Col>
        </Row>
      </Card>

      <Card title="Discrepancy Flags" style={{ marginTop: 16 }}>
        {order.discrepancies && order.discrepancies.length > 0 ? (
          <Space direction="vertical" style={{ width: '100%' }}>
            {order.discrepancies.map((disc: any, idx: number) => (
              <Alert
                key={idx}
                message={
                  <Space>
                    <Tag color={getSeverityColor(disc.severity)}>
                      {disc.severity.toUpperCase()}
                    </Tag>
                    <strong>{disc.flag_type}</strong>
                  </Space>
                }
                description={JSON.stringify(disc.details, null, 2)}
                type={disc.severity === 'high' ? 'error' : disc.severity === 'medium' ? 'warning' : 'info'}
              />
            ))}
          </Space>
        ) : (
          <Alert message="No discrepancies found" type="success" />
        )}
      </Card>
    </div>
  )
}

export default OrderDetails