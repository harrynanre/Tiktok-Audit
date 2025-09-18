import React, { useState, useEffect } from 'react'
import { Card, Upload, Button, message, Space, Spin, Alert, Progress, Badge } from 'antd'
import { UploadOutlined, CloudSyncOutlined, GoogleOutlined, CheckCircleOutlined, WarningOutlined } from '@ant-design/icons'
import { uploadFile, api } from '../api/client'

const UploadHub: React.FC = () => {
  const [tiktokLoading, setTiktokLoading] = useState(false)
  const [vaLoading, setVaLoading] = useState(false)
  const [syncLoading, setSyncLoading] = useState(false)
  const [uploadProgress, setUploadProgress] = useState<{[key: string]: number}>({})
  const [gmailStatus, setGmailStatus] = useState<any>(null)

  useEffect(() => {
    checkGmailStatus()
  }, [])

  const checkGmailStatus = async () => {
    try {
      // OAuth endpoints are now proxied through Vite config
      const response = await api.get('/oauth/google/status')
      setGmailStatus(response.data)
    } catch (error) {
      console.error('Failed to check Gmail status:', error)
    }
  }

  const handleTikTokUpload = async (file: File) => {
    setTiktokLoading(true)
    try {
      const response = await uploadFile('/import/tiktok', file)
      message.success(`TikTok data imported: ${response.data.row_count} rows`)
      setUploadProgress({ tiktok: 100 })
    } catch (error: any) {
      message.error(`Upload failed: ${error.response?.data?.detail || error.message}`)
    } finally {
      setTiktokLoading(false)
    }
    return false
  }

  const handleVAUpload = async (file: File) => {
    setVaLoading(true)
    try {
      const response = await uploadFile('/import/va', file)
      message.success(`VA sheet imported: ${response.data.row_count} rows`)
      setUploadProgress({ va: 100 })
    } catch (error: any) {
      message.error(`Upload failed: ${error.response?.data?.detail || error.message}`)
    } finally {
      setVaLoading(false)
    }
    return false
  }

  const handleAmazonSync = async () => {
    setSyncLoading(true)
    try {
      const response = await api.post('/import/amazon/sync')
      message.success('Amazon email sync initiated')
    } catch (error: any) {
      message.error(`Sync failed: ${error.response?.data?.detail || error.message}`)
    } finally {
      setSyncLoading(false)
    }
  }

  const runAudit = async () => {
    try {
      const response = await api.post('/audit/run', {
        roi_threshold: 0.15
      })
      message.success('Audit process started')
    } catch (error: any) {
      message.error(`Audit failed: ${error.response?.data?.detail || error.message}`)
    }
  }

  return (
    <div>
      <h1>Upload Hub</h1>
      
      <Space direction="vertical" size="large" style={{ width: '100%' }}>
        <Card title="TikTok Order Export" className="upload-card">
          <Upload
            accept=".csv,.xlsx"
            beforeUpload={handleTikTokUpload}
            showUploadList={false}
          >
            <Button 
              icon={<UploadOutlined />} 
              loading={tiktokLoading}
              size="large"
            >
              Upload TikTok CSV/Excel
            </Button>
          </Upload>
          {uploadProgress.tiktok && (
            <Progress percent={uploadProgress.tiktok} status="success" style={{ marginTop: 16 }} />
          )}
          <Alert
            message="Expected columns"
            description="order_id, shipping_name, city, state, qty, sale_price, tiktok_fee, order_date, shipping_information"
            type="info"
            style={{ marginTop: 16 }}
          />
        </Card>

        <Card title="VA Master Sheet" className="upload-card">
          <Upload
            accept=".xlsx"
            beforeUpload={handleVAUpload}
            showUploadList={false}
          >
            <Button 
              icon={<UploadOutlined />} 
              loading={vaLoading}
              size="large"
            >
              Upload VA Excel
            </Button>
          </Upload>
          {uploadProgress.va && (
            <Progress percent={uploadProgress.va} status="success" style={{ marginTop: 16 }} />
          )}
          <Alert
            message="Multi-tab Excel supported"
            description="Each tab represents a month. Includes order_id, sourcing_price, selling_price, amazon_order_ids, tracking, ads/tracking costs"
            type="info"
            style={{ marginTop: 16 }}
          />
        </Card>

        <Card title="Amazon Email Sync" className="upload-card">
          {gmailStatus?.connected ? (
            <Space direction="vertical" style={{ width: '100%' }}>
              <Badge 
                status="success" 
                text={
                  <span>
                    <CheckCircleOutlined style={{ color: '#52c41a' }} /> Gmail Connected
                  </span>
                }
              />
              <Button 
                icon={<CloudSyncOutlined />}
                onClick={handleAmazonSync}
                loading={syncLoading}
                size="large"
                type="primary"
              >
                Sync Amazon Emails from Gmail
              </Button>
            </Space>
          ) : (
            <Space direction="vertical" style={{ width: '100%' }}>
              <Badge 
                status="warning" 
                text={
                  <span>
                    <WarningOutlined style={{ color: '#faad14' }} /> Gmail Not Connected
                  </span>
                }
              />
              <Button 
                icon={<GoogleOutlined />}
                onClick={() => window.location.href = '/oauth/google/start'}
                size="large"
                type="primary"
              >
                Connect Gmail Account
              </Button>
            </Space>
          )}
          <Alert
            message="Gmail labels required"
            description="Reads emails with labels: AMZ-ORDERS, AMZ-SHIPPED, AMZ-DELIVERED, AMZ-CANCELLED"
            type="info"
            style={{ marginTop: 16 }}
          />
        </Card>

        <Card>
          <Button type="primary" size="large" onClick={runAudit}>
            Run Audit Process
          </Button>
        </Card>
      </Space>
    </div>
  )
}

export default UploadHub