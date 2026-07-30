import { useLocation, useNavigate } from 'react-router-dom';
import { Menu } from 'antd';
import {
  RobotOutlined,
  AppstoreOutlined,
  FileTextOutlined,
  AuditOutlined,
  UserSwitchOutlined,
  UnorderedListOutlined,
  DashboardOutlined,
  FileSearchOutlined,
} from '@ant-design/icons';
import type { MenuProps } from 'antd';

type MenuItem = Required<MenuProps>['items'][number];

const menuItems: MenuItem[] = [
  {
    key: 'workspace',
    label: '工作台',
    type: 'group',
    children: [
      { key: '/ai-assistant', label: 'AI 需求助手', icon: <RobotOutlined /> },
      { key: '/projects', label: '项目中心', icon: <AppstoreOutlined /> },
    ],
  },
  {
    key: 'requirements',
    label: '需求处理',
    type: 'group',
    children: [
      { key: '/work-orders', label: '需求工作单', icon: <FileSearchOutlined /> },
      { key: '/documents', label: '文档管理', icon: <FileTextOutlined /> },
      { key: '/ai-reviews', label: 'AI 评审记录', icon: <AuditOutlined /> },
      { key: '/human-reviews', label: '人工审核任务', icon: <UserSwitchOutlined /> },
      { key: '/requirements', label: '需求登记表', icon: <UnorderedListOutlined /> },
    ],
  },
  {
    key: 'quality',
    label: '质量评估',
    type: 'group',
    children: [
      { key: '/evaluation', label: '评估看板', icon: <DashboardOutlined /> },
    ],
  },
];

export function SidebarNavigation() {
  const location = useLocation();
  const navigate = useNavigate();

  const handleClick: MenuProps['onClick'] = ({ key }) => {
    navigate(key);
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
      {/* Brand */}
      <div
        style={{
          padding: '20px 20px 16px',
          borderBottom: '1px solid var(--rp-normal-border)',
        }}
      >
        <div
          style={{
            fontSize: 20,
            fontWeight: 700,
            color: 'var(--rp-title)',
            lineHeight: 1.2,
          }}
        >
          ReqPilot
        </div>
        <div
          style={{
            fontSize: 12,
            color: 'var(--rp-secondary)',
            marginTop: 2,
          }}
        >
          AI 需求分析与评审 Copilot
        </div>
      </div>

      {/* Navigation */}
      <Menu
        mode="inline"
        selectedKeys={[location.pathname]}
        items={menuItems}
        onClick={handleClick}
        style={{
          borderInlineEnd: 'none',
          padding: '8px 8px',
          flex: 1,
        }}
      />
    </div>
  );
}
