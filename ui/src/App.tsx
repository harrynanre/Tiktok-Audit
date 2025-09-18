import React from 'react'
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom'
import { ConfigProvider, Layout } from 'antd'
import Sidebar from './components/Sidebar'
import Dashboard from './pages/Dashboard'
import UploadHub from './pages/UploadHub'
import AuditQueue from './pages/AuditQueue'
import Reports from './pages/Reports'
import Settings from './pages/Settings'
import OrderDetails from './pages/OrderDetails'
import VisualScraper from './pages/VisualScraper'
import './App.css'

const { Content } = Layout

const App: React.FC = () => {
  return (
    <ConfigProvider
      theme={{
        token: {
          colorPrimary: '#1890ff',
        },
      }}
    >
      <Router>
        <Layout style={{ minHeight: '100vh' }}>
          <Sidebar />
          <Layout>
            <Content style={{ margin: '24px 16px', background: '#fff', padding: 24 }}>
              <Routes>
                <Route path="/" element={<Navigate to="/dashboard" replace />} />
                <Route path="/dashboard" element={<Dashboard />} />
                <Route path="/upload" element={<UploadHub />} />
                <Route path="/audit" element={<AuditQueue />} />
                <Route path="/reports" element={<Reports />} />
                <Route path="/settings" element={<Settings />} />
                <Route path="/scraper" element={<VisualScraper />} />
                <Route path="/order/:orderId" element={<OrderDetails />} />
              </Routes>
            </Content>
          </Layout>
        </Layout>
      </Router>
    </ConfigProvider>
  )
}

export default App