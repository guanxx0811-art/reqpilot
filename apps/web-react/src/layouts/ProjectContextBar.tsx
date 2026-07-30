import { useNavigate } from 'react-router-dom';
import { Button, Select, Tag, Space, App } from 'antd';
import { SwapOutlined, SettingOutlined } from '@ant-design/icons';
import { useProjectContext } from '@/features/projects/context';
import { useProjectOverviews } from '@/features/projects/hooks';
import { getStatusStyle } from '@/lib/statusStyles';

export function ProjectContextBar() {
  const navigate = useNavigate();
  const { message } = App.useApp();
  const { currentProject, selectProject, clearProject } = useProjectContext();
  const { data: overviews, isLoading } = useProjectOverviews();

  const handleSwitch = (projectId: string) => {
    if (!overviews) return;
    const project = overviews.find((p) => p.id === projectId);
    if (project) {
      selectProject(project);
      message.success(`已切换到「${project.name}」`);
    }
  };

  const handleManage = () => {
    navigate('/projects');
  };

  if (!currentProject) {
    return (
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          padding: '0 24px',
          height: 48,
          borderBottom: '1px solid var(--rp-normal-border)',
          backgroundColor: '#FFFFFF',
        }}
      >
        <span style={{ color: 'var(--rp-secondary)', fontSize: 13 }}>
          尚未选择项目 — 请前往项目中心选择
        </span>
        <Button type="primary" size="small" onClick={handleManage}>
          选择项目
        </Button>
      </div>
    );
  }

  const statusStyle = getStatusStyle(currentProject.status);
  const options = (overviews ?? []).map((p) => ({
    value: p.id,
    label: p.name,
  }));

  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        padding: '0 24px',
        height: 48,
        borderBottom: '1px solid var(--rp-normal-border)',
        backgroundColor: '#FFFFFF',
        gap: 12,
      }}
    >
      {/* Left: project info */}
      <Space size={10}>
        <span style={{ fontSize: 12, color: 'var(--rp-secondary)', fontWeight: 500 }}>
          当前项目：
        </span>
        <span style={{ fontWeight: 600, color: 'var(--rp-title)', fontSize: 14 }}>
          {currentProject.name}
        </span>
        <Tag
          style={{
            backgroundColor: statusStyle.bg,
            color: statusStyle.color,
            border: 'none',
            fontWeight: 500,
          }}
        >
          {statusStyle.label}
        </Tag>
      </Space>

      {/* Right: actions */}
      <Space size={8}>
        <Select
          size="small"
          placeholder="切换项目"
          loading={isLoading}
          value={currentProject.id}
          onChange={handleSwitch}
          options={options}
          style={{ minWidth: 180 }}
          suffixIcon={<SwapOutlined />}
          showSearch
          filterOption={(input, option) =>
            (option?.label as string)?.toLowerCase().includes(input.toLowerCase())
          }
        />
        <Button
          size="small"
          icon={<SettingOutlined />}
          onClick={handleManage}
        >
          管理项目
        </Button>
        <Button size="small" type="text" onClick={clearProject}>
          取消选择
        </Button>
      </Space>
    </div>
  );
}
