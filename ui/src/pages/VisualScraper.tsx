import React, { useState } from 'react'
import { Card, Input, Button, Space, Alert, Tabs, Form, Select, Image, Spin, message, Table } from 'antd'
import { CameraOutlined, FileSearchOutlined, TableOutlined, FormOutlined } from '@ant-design/icons'
import { api } from '../api/client'

const { TextArea } = Input
const { Option } = Select
const { TabPane } = Tabs

const VisualScraper: React.FC = () => {
  const [loading, setLoading] = useState(false)
  const [screenshot, setScreenshot] = useState<string | null>(null)
  const [scrapedData, setScrapedData] = useState<any>(null)
  const [form] = Form.useForm()

  const handleScreenshot = async () => {
    const url = form.getFieldValue('screenshotUrl')
    if (!url) {
      message.error('Please enter a URL')
      return
    }

    setLoading(true)
    try {
      const response = await api.post('/scrape/screenshot', {
        url,
        full_page: form.getFieldValue('fullPage') || true
      }, {
        responseType: 'blob'
      })
      
      const imageUrl = URL.createObjectURL(response.data)
      setScreenshot(imageUrl)
      message.success('Screenshot captured successfully')
    } catch (error: any) {
      message.error('Failed to capture screenshot')
    } finally {
      setLoading(false)
    }
  }

  const handleScrape = async () => {
    const values = form.getFieldsValue()
    if (!values.scrapeUrl) {
      message.error('Please enter a URL')
      return
    }

    setLoading(true)
    try {
      const response = await api.post('/scrape/page', {
        url: values.scrapeUrl,
        scrape_type: values.scrapeType || 'auto',
        take_screenshot: true,
        full_page: true
      })
      
      setScrapedData(response.data)
      if (response.data.screenshot) {
        setScreenshot(`data:image/png;base64,${response.data.screenshot}`)
      }
      message.success('Page scraped successfully')
    } catch (error: any) {
      message.error('Failed to scrape page')
    } finally {
      setLoading(false)
    }
  }

  const handleCustomExtract = async () => {
    const values = form.getFieldsValue()
    if (!values.customUrl || !values.selectors) {
      message.error('Please enter URL and selectors')
      return
    }

    let selectors = {}
    try {
      selectors = JSON.parse(values.selectors)
    } catch {
      message.error('Invalid JSON for selectors')
      return
    }

    setLoading(true)
    try {
      const response = await api.post('/scrape/monitor', {
        url: values.customUrl,
        selectors,
        timeout: 30000
      })
      
      setScrapedData(response.data)
      if (response.data.screenshot) {
        setScreenshot(`data:image/png;base64,${response.data.screenshot}`)
      }
      message.success('Data extracted successfully')
    } catch (error: any) {
      message.error('Failed to extract data')
    } finally {
      setLoading(false)
    }
  }

  const handleTableExtract = async () => {
    const values = form.getFieldsValue()
    if (!values.tableUrl) {
      message.error('Please enter a URL')
      return
    }

    setLoading(true)
    try {
      const response = await api.post(`/scrape/table?url=${encodeURIComponent(values.tableUrl)}&table_selector=${values.tableSelector || 'table'}`)
      setScrapedData(response.data)
      message.success(`Extracted ${response.data.row_count} rows from table`)
    } catch (error: any) {
      message.error('Failed to extract table data')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div>
      <h1>Visual Web Scraper</h1>
      <Alert
        message="Powered by Playwright"
        description="This tool can capture screenshots, extract data, and interact with web pages including JavaScript-rendered content."
        type="info"
        style={{ marginBottom: 20 }}
      />

      <Tabs defaultActiveKey="screenshot">
        <TabPane tab={<span><CameraOutlined /> Screenshot</span>} key="screenshot">
          <Card>
            <Form form={form} layout="vertical">
              <Form.Item name="screenshotUrl" label="URL">
                <Input placeholder="https://example.com" />
              </Form.Item>
              <Form.Item name="fullPage" valuePropName="checked">
                <Select defaultValue={true}>
                  <Option value={true}>Full Page</Option>
                  <Option value={false}>Viewport Only</Option>
                </Select>
              </Form.Item>
              <Button 
                type="primary" 
                onClick={handleScreenshot}
                loading={loading}
                icon={<CameraOutlined />}
              >
                Capture Screenshot
              </Button>
            </Form>
          </Card>
        </TabPane>

        <TabPane tab={<span><FileSearchOutlined /> Smart Scrape</span>} key="scrape">
          <Card>
            <Form form={form} layout="vertical">
              <Form.Item name="scrapeUrl" label="URL">
                <Input placeholder="https://amazon.com/order/..." />
              </Form.Item>
              <Form.Item name="scrapeType" label="Page Type">
                <Select defaultValue="auto">
                  <Option value="auto">Auto Detect</Option>
                  <Option value="amazon">Amazon Order</Option>
                  <Option value="tiktok">TikTok Order</Option>
                  <Option value="custom">Custom</Option>
                </Select>
              </Form.Item>
              <Button 
                type="primary" 
                onClick={handleScrape}
                loading={loading}
                icon={<FileSearchOutlined />}
              >
                Scrape Page
              </Button>
            </Form>
          </Card>
        </TabPane>

        <TabPane tab={<span><FormOutlined /> Custom Extract</span>} key="custom">
          <Card>
            <Form form={form} layout="vertical">
              <Form.Item name="customUrl" label="URL">
                <Input placeholder="https://example.com" />
              </Form.Item>
              <Form.Item 
                name="selectors" 
                label="CSS Selectors (JSON)"
                help='Example: {"price": ".price-class", "title": "h1"}'
              >
                <TextArea 
                  rows={4}
                  placeholder='{
  "order_id": ".order-number",
  "price": ".total-price",
  "status": ".shipment-status"
}'
                />
              </Form.Item>
              <Button 
                type="primary" 
                onClick={handleCustomExtract}
                loading={loading}
                icon={<FormOutlined />}
              >
                Extract Data
              </Button>
            </Form>
          </Card>
        </TabPane>

        <TabPane tab={<span><TableOutlined /> Table Extract</span>} key="table">
          <Card>
            <Form form={form} layout="vertical">
              <Form.Item name="tableUrl" label="URL with Table">
                <Input placeholder="https://example.com/data" />
              </Form.Item>
              <Form.Item name="tableSelector" label="Table CSS Selector">
                <Input placeholder="table" defaultValue="table" />
              </Form.Item>
              <Button 
                type="primary" 
                onClick={handleTableExtract}
                loading={loading}
                icon={<TableOutlined />}
              >
                Extract Table
              </Button>
            </Form>
          </Card>
        </TabPane>
      </Tabs>

      {loading && (
        <Card style={{ marginTop: 20, textAlign: 'center' }}>
          <Spin size="large" />
          <p>Processing page with Playwright browser...</p>
        </Card>
      )}

      {screenshot && (
        <Card title="Screenshot" style={{ marginTop: 20 }}>
          <Image
            src={screenshot}
            alt="Screenshot"
            style={{ maxWidth: '100%' }}
          />
        </Card>
      )}

      {scrapedData && (
        <Card title="Extracted Data" style={{ marginTop: 20 }}>
          {scrapedData.table_data ? (
            <Table
              dataSource={scrapedData.table_data}
              columns={
                scrapedData.table_data.length > 0
                  ? Object.keys(scrapedData.table_data[0]).map(key => ({
                      title: key,
                      dataIndex: key,
                      key: key
                    }))
                  : []
              }
              pagination={{ pageSize: 10 }}
            />
          ) : (
            <pre style={{ 
              background: '#f5f5f5', 
              padding: 16, 
              borderRadius: 4,
              overflow: 'auto',
              maxHeight: 400
            }}>
              {JSON.stringify(scrapedData, null, 2)}
            </pre>
          )}
        </Card>
      )}
    </div>
  )
}

export default VisualScraper