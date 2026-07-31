import { useNavigate } from 'react-router-dom';
import { Button, Tag, Space, App, Dropdown } from 'antd';
import { SwapOutlined } from '@ant-design/icons';
import { useProjectContext } from '@/features/projects/context';
import { useProjectOverviews } from '@/features/projects/hooks';
import { getStatusStyle } from '@/lib/statusStyles';

export function ProjectContextBar() {
  const navigate = useNavigate();
  const { message } = App.useApp();
  const { currentProject, selectProject, clearProject } = useProjectContext();
  const { data: overviews } = useProjectOverviews();

  const handleSwitch = (projectId: string) => {
    if (!overviews) return;
    const project = overviews.find((p) => p.id === projectId);
    if (project) {
      selectProject(project);
      message.success(`已切换到「${project.name}」`);
    }
  };

  // ── No project selected ──
  if (!currentProject) {
    return (
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          padding: '0 28px',
          height: 60,
          backgroundColor: '#FFFFFF',
          borderBottom: '1px solid var(--rp-normal-border)',
          boxShadow: '0 1px 2px rgba(16, 24, 40, 0.03)',
        }}
      >
        <div>
          <span style={{ color: 'var(--rp-secondary)', fontSize: 13, fontWeight: 500 }}>
            尚未选择项目
          </span>
          <span style={{ color: 'var(--rp-hint)', fontSize: 12, marginLeft: 10 }}>
            请前往项目中心选择一个项目开始使用
          </span>
        </div>
        <Button type="primary" onClick={() => navigate('/projects')}>
          选择项目
        </Button>
      </div>
    );
  }

  const statusStyle = getStatusStyle(currentProject.status);
  const desc = currentProject.description ?? currentProject.goal ?? '';
  const shortDesc = desc.length > 60 ? desc.slice(0, 60) + '…' : desc;

  const switchMenuItems = (overviews ?? [])
    .filter((p) => p.id !== currentProject.id)
    .slice(0, 10)
    .map((p) => ({
      key: p.id,
      label: p.name,
      onClick: () => handleSwitch(p.id),
    }));

  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        padding: '0 28px',
        height: 60,
        backgroundColor: '#FFFFFF',
        borderBottom: '1px solid var(--rp-normal-border)',
        boxShadow: '0 1px 2px rgba(16, 24, 40, 0.03)',
        gap: 16,
      }}
    >
      {/* Left: project info */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, minWidth: 0 }}>
        <div style={{ display: 'flex', flexDirection: 'column', minWidth: 0 }}>
          <span
            style={{
              fontSize: 11,
              color: 'var(--rp-secondary)',
              fontWeight: 500,
              textTransform: 'uppercase',
              letterSpacing: '0.5px',
            }}
          >
            当前项目
          </span>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <span
              style={{
                fontWeight: 700,
                color: 'var(--rp-title)',
                fontSize: 16,
                whiteSpace: 'nowrap',
                overflow: 'hidden',
                textOverflow: 'ellipsis',
                maxWidth: 280,
              }}
            >
              {currentProject.name}
            </span>
            <Tag
              style={{
                backgroundColor: statusStyle.bg,
                color: statusStyle.color,
                border: 'none',
                fontWeight: 500,
                fontSize: 11,
                padding: '1px 8px',
                borderRadius: 10,
                margin: 0,
                flexShrink: 0,
              }}
            >
              {statusStyle.label}
            </Tag>
          </div>
          {shortDesc && (
            <span
              style={{
                fontSize: 12,
                color: 'var(--rp-secondary)',
                whiteSpace: 'nowrap',
                overflow: 'hidden',
                textOverflow: 'ellipsis',
                maxWidth: 420,
              }}
            >
              {shortDesc}
            </span>
          )}
        </div>
      </div>

      {/* Right: actions */}
      <Space size={8} style={{ flexShrink: 0 }}>
        {(overviews?.length ?? 0) > 1 && switchMenuItems.length > 0 ? (
          <Dropdown menu={{ items: switchMenuItems }} trigger={['click']}>
            <Button icon={<SwapOutlined />}>
              切换项目
            </Button>
          </Dropdown>
        ) : (
          <Button
            icon={<SwapOutlined />}
            disabled
          >
            切换项目
          </Button>
        )}
        <Button type="text" onClick={() => navigate('/projects')}>
          管理项目
        </Button>
        <Button type="text" onClick={clearProject}>
          取消选择
        </Button>
      </Space>
    </div>
  );
}
