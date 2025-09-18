import React from 'react'
import { Layout, Menu } from 'antd'
import { useNavigate, useLocation } from 'react-router-dom'
import {
  DashboardOutlined,
  UploadOutlined,
  AuditOutlined,
  FileTextOutlined,
  SettingOutlined,
  CameraOutlined
} from '@ant-design/icons'

const { Sider } = Layout

const Sidebar: React.FC = () => {
  const navigate = useNavigate()
  const location = useLocation()

  const menuItems = [
    {
      key: '/dashboard',
      icon: <DashboardOutlined />,
      label: 'Dashboard'
    },
    {
      key: '/upload',
      icon: <UploadOutlined />,
      label: 'Upload Hub'
    },
    {
      key: '/audit',
      icon: <AuditOutlined />,
      label: 'Audit Queue'
    },
    {
      key: '/reports',
      icon: <FileTextOutlined />,
      label: 'Reports'
    },
    {
      key: '/scraper',
      icon: <CameraOutlined />,
      label: 'Visual Scraper'
    },
    {
      key: '/settings',
      icon: <SettingOutlined />,
      label: 'Settings'
    }
  ]

  return (
    <Sider width={200} style={{ background: '#001529' }}>
      <div style={{ padding: '16px', color: 'white', fontSize: '18px', textAlign: 'center' }}>
        TikTok Audit
      </div>
      <Menu
        theme="dark"
        mode="inline"
        selectedKeys={[location.pathname]}
        items={menuItems}
        onClick={({ key }) => navigate(key)}
      />
    </Sider>
  )
}

export default Sidebar