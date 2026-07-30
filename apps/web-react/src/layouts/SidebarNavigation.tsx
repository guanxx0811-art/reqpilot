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

const migratedKeys = new Set(['/projects']);

function tagMigrating(label: string, key: string): string {
  return migratedKeys.has(key) ? label : `${label}（迁移中）`;
}

const menuItems: MenuItem[] = [
  {
    key: 'workspace',
    label: '工作台',
    type: 'group',
    children: [
      {
        key: '/ai-assistant',
        label: tagMigrating('AI 需求助手', '/ai-assistant'),
        icon: <RobotOutlined />,
        disabled: !migratedKeys.has('/ai-assistant'),
      },
      {
        key: '/projects',
        label: tagMigrating('项目中心', '/projects'),
        icon: <AppstoreOutlined />,
        disabled: !migratedKeys.has('/projects'),
      },
    ],
  },
  {
    key: 'requirements',
    label: '需求处理',
    type: 'group',
    children: [
      {
        key: '/work-orders',
        label: tagMigrating('需求工作单', '/work-orders'),
        icon: <FileSearchOutlined />,
        disabled: !migratedKeys.has('/work-orders'),
      },
      {
        key: '/documents',
        label: tagMigrating('文档管理', '/documents'),
        icon: <FileTextOutlined />,
        disabled: !migratedKeys.has('/documents'),
      },
      {
        key: '/ai-reviews',
        label: tagMigrating('AI 评审记录', '/ai-reviews'),
        icon: <AuditOutlined />,
        disabled: !migratedKeys.has('/ai-reviews'),
      },
      {
        key: '/human-reviews',
        label: tagMigrating('人工审核任务', '/human-reviews'),
        icon: <UserSwitchOutlined />,
        disabled: !migratedKeys.has('/human-reviews'),
      },
      {
        key: '/requirements',
        label: tagMigrating('需求登记表', '/requirements'),
        icon: <UnorderedListOutlined />,
        disabled: !migratedKeys.has('/requirements'),
      },
    ],
  },
  {
    key: 'quality',
    label: '质量评估',
    type: 'group',
    children: [
      {
        key: '/evaluation',
        label: tagMigrating('评估看板', '/evaluation'),
        icon: <DashboardOutlined />,
        disabled: !migratedKeys.has('/evaluation'),
      },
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
