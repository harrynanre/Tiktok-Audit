import React, { useState, useEffect } from 'react'
import {
  Card,
  Form,
  Input,
  Button,
  Space,
  message,
  Alert,
  Divider,
  Typography,
  Row,
  Col,
  InputNumber,
  Select,
  Spin,
  Tag,
  Modal,
  Tooltip
} from 'antd'
import {
  SaveOutlined,
  GoogleOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
  ReloadOutlined,
  KeyOutlined,
  LinkOutlined,
  DeleteOutlined,
  ApiOutlined,
  InfoCircleOutlined
} from '@ant-design/icons'
import { api } from '../api/client'

const { Title, Text, Paragraph } = Typography
const { Option } = Select
const { TextArea } = Input

interface OAuthSettings {
  google_client_id: string
  google_client_secret: string
  redirect_uri: string
}

const Settings: React.FC = () => {
  const [oauthForm] = Form.useForm()
  const [generalForm] = Form.useForm()
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [testing, setTesting] = useState(false)
  const [gmailConnected, setGmailConnected] = useState(false)
  const [oauthConfigured, setOauthConfigured] = useState(false)

  // Load current settings
  const fetchSettings = async () => {
    setLoading(true)
    try {
      const response = await api.get('/settings')
      const { settings, oauth_env, gmail_connected } = response.data
      
      setGmailConnected(gmail_connected)
      setOauthConfigured(oauth_env.configured)
      
      // Set OAuth form values
      if (settings.oauth) {
        oauthForm.setFieldsValue({
          google_client_id: settings.oauth.google_client_id,
          google_client_secret: settings.oauth.google_client_secret,
          redirect_uri: settings.oauth.redirect_uri || 'http://localhost:5055/oauth/google/callback'
        })
      } else if (oauth_env.client_id) {
        oauthForm.setFieldsValue({
          google_client_id: oauth_env.client_id,
          redirect_uri: 'http://localhost:5055/oauth/google/callback'
        })
      }
      
      // Set general settings
      generalForm.setFieldsValue({
        roi_threshold: (settings.current_config?.roi_threshold || 0.15) * 100,
        ads_allocation_mode: settings.current_config?.ads_allocation_mode || 'revenue_share',
        tracking_allocation_mode: settings.current_config?.tracking_allocation_mode || 'flat'
      })
    } catch (error) {
      message.error('Failed to load settings')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchSettings()
  }, [])

  // Save OAuth settings
  const handleSaveOAuth = async () => {
    try {
      const values = await oauthForm.validateFields()
      setSaving(true)
      
      const response = await api.post('/settings/oauth', {
        google_client_id: values.google_client_id.trim(),
        google_client_secret: values.google_client_secret.trim(),
        redirect_uri: values.redirect_uri || 'http://localhost:5055/oauth/google/callback'
      })
      
      message.success('OAuth settings saved! API will restart with new credentials.')
      
      // Wait for API to restart
      setTimeout(() => {
        fetchSettings()
      }, 3000)
      
    } catch (error: any) {
      if (error.errorFields) {
        message.error('Please fill in all required fields')
      } else {
        message.error(error.response?.data?.detail || 'Failed to save OAuth settings')
      }
    } finally {
      setSaving(false)
    }
  }

  // Test OAuth connection
  const testOAuthConnection = async () => {
    setTesting(true)
    try {
      const values = oauthForm.getFieldsValue()
      const response = await api.post('/settings/oauth/test', {
        google_client_id: values.google_client_id,
        google_client_secret: values.google_client_secret,
        redirect_uri: values.redirect_uri || 'http://localhost:5055/oauth/google/callback'
      })
      
      if (response.data.valid) {
        message.success(response.data.message)
      } else {
        message.warning(response.data.message)
      }
    } catch (error) {
      message.error('Failed to test OAuth credentials')
    } finally {
      setTesting(false)
    }
  }

  // Clear OAuth settings
  const handleClearOAuth = () => {
    Modal.confirm({
      title: 'Clear OAuth Settings?',
      content: 'This will remove your OAuth credentials and disconnect Gmail. Continue?',
      okText: 'Yes, Clear',
      okType: 'danger',
      onOk: async () => {
        try {
          await api.delete('/settings/oauth')
          message.success('OAuth settings cleared')
          oauthForm.resetFields()
          fetchSettings()
        } catch (error) {
          message.error('Failed to clear OAuth settings')
        }
      }
    })
  }

  // Save general settings
  const handleSaveGeneral = async () => {
    try {
      const values = await generalForm.validateFields()
      await api.post('/settings/general', {
        roi_threshold: values.roi_threshold / 100,
        ads_allocation_mode: values.ads_allocation_mode,
        tracking_allocation_mode: values.tracking_allocation_mode
      })
      message.success('General settings saved')
    } catch (error) {
      message.error('Failed to save general settings')
    }
  }

  // Start OAuth flow
  const handleConnectGmail = () => {
    window.location.href = '/oauth/google/start'
  }

  if (loading) {
    return (
      <div style={{ textAlign: 'center', padding: '50px' }}>
        <Spin size="large" />
      </div>
    )
  }

  return (
    <div style={{ maxWidth: 1200, margin: '0 auto' }}>
      <Title level={2}>Settings</Title>
      
      {/* OAuth Settings Card */}
      <Card
        title={
          <Space>
            <GoogleOutlined />
            <span>Google OAuth Configuration</span>
            {gmailConnected && <Tag color="success">Connected</Tag>}
            {!gmailConnected && oauthConfigured && <Tag color="warning">Not Connected</Tag>}
            {!oauthConfigured && <Tag color="default">Not Configured</Tag>}
          </Space>
        }
        extra={
          <Space>
            <Button
              size="small"
              icon={<LinkOutlined />}
              onClick={() => window.open('https://console.cloud.google.com/apis/credentials', '_blank')}
            >
              Google Console
            </Button>
            {oauthConfigured && (
              <Button size="small" danger icon={<DeleteOutlined />} onClick={handleClearOAuth}>
                Clear
              </Button>
            )}
          </Space>
        }
        style={{ marginBottom: 24 }}
      >
        <Alert
          message="Setup Instructions"
          description={
            <ol style={{ marginBottom: 0, paddingLeft: 20 }}>
              <li>Open Google Cloud Console (button above)</li>
              <li>Create/select project → Enable Gmail API</li>
              <li>Create OAuth 2.0 Client ID (Web app)</li>
              <li>Add this redirect URI: <code>http://localhost:5055/oauth/google/callback</code></li>
              <li>Copy Client ID and Secret here</li>
            </ol>
          }
          type="info"
          showIcon
          icon={<InfoCircleOutlined />}
          style={{ marginBottom: 20 }}
        />

        <Form
          form={oauthForm}
          layout="vertical"
          onFinish={handleSaveOAuth}
        >
          <Form.Item
            label="Google Client ID"
            name="google_client_id"
            rules={[
              { required: true, message: 'Required' },
              { pattern: /\.apps\.googleusercontent\.com$/, message: 'Invalid format' }
            ]}
            extra="Example: 123456789-abc.apps.googleusercontent.com"
          >
            <Input
              prefix={<KeyOutlined />}
              placeholder="Your OAuth Client ID"
              size="large"
            />
          </Form.Item>

          <Form.Item
            label="Google Client Secret"
            name="google_client_secret"
            rules={[{ required: true, message: 'Required' }]}
            extra="Example: GOCSPX-xxxxx"
          >
            <Input.Password
              prefix={<KeyOutlined />}
              placeholder="Your OAuth Client Secret"
              size="large"
            />
          </Form.Item>

          <Form.Item
            label="Redirect URI"
            name="redirect_uri"
            initialValue="http://localhost:5055/oauth/google/callback"
            extra="Must match exactly in Google Console"
          >
            <Input
              prefix={<LinkOutlined />}
              size="large"
              disabled
            />
          </Form.Item>

          <Space>
            <Button
              type="primary"
              icon={<SaveOutlined />}
              onClick={handleSaveOAuth}
              loading={saving}
              size="large"
            >
              Save Credentials
            </Button>
            
            <Button
              icon={<ApiOutlined />}
              onClick={testOAuthConnection}
              loading={testing}
              size="large"
            >
              Test
            </Button>

            {oauthConfigured && !gmailConnected && (
              <Button
                type="primary"
                ghost
                icon={<GoogleOutlined />}
                onClick={handleConnectGmail}
                size="large"
              >
                Connect Gmail
              </Button>
            )}
          </Space>
        </Form>
      </Card>

      {/* General Settings */}
      <Card title="General Settings" style={{ marginBottom: 24 }}>
        <Form
          form={generalForm}
          layout="vertical"
          onFinish={handleSaveGeneral}
        >
          <Row gutter={16}>
            <Col xs={24} md={8}>
              <Form.Item
                label="ROI Threshold (%)"
                name="roi_threshold"
                rules={[{ required: true }]}
              >
                <InputNumber
                  min={0}
                  max={100}
                  step={1}
                  style={{ width: '100%' }}
                  formatter={value => `${value}%`}
                  parser={value => Number(value?.replace('%', ''))}
                />
              </Form.Item>
            </Col>

            <Col xs={24} md={8}>
              <Form.Item
                label="Ads Allocation"
                name="ads_allocation_mode"
              >
                <Select>
                  <Option value="revenue_share">Revenue Share</Option>
                  <Option value="flat">Flat Rate</Option>
                </Select>
              </Form.Item>
            </Col>

            <Col xs={24} md={8}>
              <Form.Item
                label="Tracking Allocation"
                name="tracking_allocation_mode"
              >
                <Select>
                  <Option value="flat">Flat Rate</Option>
                  <Option value="per_label">Per Label</Option>
                </Select>
              </Form.Item>
            </Col>
          </Row>

          <Button type="primary" icon={<SaveOutlined />} htmlType="submit">
            Save General Settings
          </Button>
        </Form>
      </Card>

      {/* Status Card */}
      <Card title="Connection Status">
        <Space direction="vertical">
          <div>
            <GoogleOutlined /> Gmail: {gmailConnected ? 
              <Tag color="success">Connected</Tag> : 
              <Tag>Not Connected</Tag>
            }
          </div>
          <div>
            <ApiOutlined /> OAuth: {oauthConfigured ? 
              <Tag color="success">Configured</Tag> : 
              <Tag>Not Configured</Tag>
            }
          </div>
          <Button icon={<ReloadOutlined />} onClick={fetchSettings}>
            Refresh
          </Button>
        </Space>
      </Card>
    </div>
  )
}

export default Settings