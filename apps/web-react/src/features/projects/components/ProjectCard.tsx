import { Card, Button, Tag, Space, Dropdown, App } from 'antd';
import {
  RightOutlined,
  EditOutlined,
  MoreOutlined,
} from '@ant-design/icons';
import { StatusTag } from '@/components/StatusTag';
import type { ProjectOverview } from '../schemas';

interface ProjectCardProps {
  project: ProjectOverview;
  isSelected: boolean;
  onEnter: (project: ProjectOverview) => void;
  onEdit: (project: ProjectOverview) => void;
}

export function ProjectCard({ project, isSelected, onEnter, onEdit }: ProjectCardProps) {
  const { message } = App.useApp();

  const handleEnter = () => {
    if (!isSelected) {
      onEnter(project);
      message.success(`已进入「${project.name}」`);
    }
  };

  const handleEdit = () => {
    onEdit(project);
  };

  const desc = project.description ?? project.goal ?? '';
  const truncated = desc.length > 100 ? desc.slice(0, 100) + '…' : desc;
  const tags = project.tags ?? [];
  const visibleTags = tags.slice(0, 3);
  const extraCount = tags.length - 3;
  const updatedDate = project.updated_at
    ? project.updated_at.slice(0, 10)
    : '';

  return (
    <Card
      hoverable
      size="small"
      style={{
        height: '100%',
        borderColor: isSelected ? 'var(--rp-brand)' : 'var(--rp-normal-border)',
        backgroundColor: isSelected ? 'var(--rp-secondary-purple-bg)' : '#FFFFFF',
        boxShadow: isSelected
          ? '0 4px 12px rgba(127, 86, 217, 0.12)'
          : 'var(--rp-shadow-card)',
      }}
      styles={{ body: { padding: '16px', display: 'flex', flexDirection: 'column', gap: 10 } }}
    >
      {/* Header: name + status + more */}
      <div
        style={{
          display: 'flex',
          alignItems: 'flex-start',
          justifyContent: 'space-between',
          gap: 8,
        }}
      >
        <div style={{ flex: 1, minWidth: 0 }}>
          <Space size={6} wrap>
            <span
              style={{
                fontWeight: 600,
                fontSize: 15,
                color: 'var(--rp-title)',
              }}
            >
              {project.name}
            </span>
            {isSelected && (
              <Tag
                style={{
                  backgroundColor: 'var(--rp-brand)',
                  color: '#FFFFFF',
                  border: 'none',
                  fontSize: 11,
                  fontWeight: 500,
                  margin: 0,
                }}
              >
                当前项目
              </Tag>
            )}
          </Space>
          <div style={{ marginTop: 6 }}>
            <StatusTag status={project.status} />
          </div>
        </div>

        <Dropdown
          menu={{
            items: [
              {
                key: 'edit',
                label: '编辑',
                icon: <EditOutlined />,
                onClick: handleEdit,
              },
            ],
          }}
          trigger={['click']}
        >
          <Button
            type="text"
            size="small"
            icon={<MoreOutlined />}
            style={{ flexShrink: 0 }}
          />
        </Dropdown>
      </div>

      {/* Description */}
      <p
        style={{
          color: 'var(--rp-secondary)',
          fontSize: 13,
          lineHeight: 1.5,
          margin: 0,
          minHeight: '2.8em',
          display: '-webkit-box',
          WebkitLineClamp: 2,
          WebkitBoxOrient: 'vertical',
          overflow: 'hidden',
        }}
      >
        {truncated || ' '}
      </p>

      {/* Tags */}
      <div style={{ minHeight: 24 }}>
        {tags.length > 0 ? (
          <Space size={4} wrap>
            {visibleTags.map((t) => (
              <Tag
                key={t}
                style={{
                  backgroundColor: 'var(--rp-secondary-purple-bg)',
                  color: 'var(--rp-brand)',
                  border: 'none',
                  fontSize: 11,
                  margin: 0,
                }}
              >
                {t}
              </Tag>
            ))}
            {extraCount > 0 && (
              <span style={{ color: 'var(--rp-secondary)', fontSize: 11 }}>
                +{extraCount}
              </span>
            )}
          </Space>
        ) : (
          <span style={{ color: 'transparent' }}>&nbsp;</span>
        )}
      </div>

      {/* Stats + updated */}
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          fontSize: 12,
          color: 'var(--rp-secondary)',
        }}
      >
        <Space size={12}>
          <span>📄 {project.document_count}</span>
          <span>📋 {project.requirement_count}</span>
          <span>⏳ {project.pending_review_count}</span>
        </Space>
        <span>更新于 {updatedDate}</span>
      </div>

      {/* Actions */}
      <div style={{ display: 'flex', gap: 8, marginTop: 4 }}>
        {isSelected ? (
          <Button disabled block>
            已进入
          </Button>
        ) : (
          <Button
            type="primary"
            icon={<RightOutlined />}
            onClick={handleEnter}
            block
          >
            进入
          </Button>
        )}
        <Button onClick={handleEdit}>编辑</Button>
      </div>
    </Card>
  );
}
