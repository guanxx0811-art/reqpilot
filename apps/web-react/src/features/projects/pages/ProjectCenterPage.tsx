import { useState, useMemo } from 'react';
import { Button, Input, Select, Row, Col } from 'antd';
import { PlusOutlined, ClearOutlined, RobotOutlined } from '@ant-design/icons';
import { useNavigate } from 'react-router-dom';
import { useProjectOverviews } from '../hooks';
import { useProjectContext } from '../context';
import { PageHeader } from '@/components/PageHeader';
import { LoadingState } from '@/components/LoadingState';
import { EmptyState } from '@/components/EmptyState';
import { ErrorState } from '@/components/ErrorState';
import { ProjectCard } from '../components/ProjectCard';
import { CreateProjectDialog } from '../components/CreateProjectDialog';
import { EditProjectDialog } from '../components/EditProjectDialog';
import type { ProjectOverview } from '../schemas';

const STATUS_FILTER_OPTIONS = [
  { value: '', label: '全部状态' },
  { value: 'planning', label: '规划中' },
  { value: 'active', label: '进行中' },
  { value: 'completed', label: '已完成' },
  { value: 'archived', label: '已归档' },
];

export function ProjectCenterPage() {
  const { currentProject, selectProject } = useProjectContext();
  const navigate = useNavigate();
  const { data: overviews, isLoading, isError, error, refetch } = useProjectOverviews();

  const [searchText, setSearchText] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [createOpen, setCreateOpen] = useState(false);
  const [editTarget, setEditTarget] = useState<ProjectOverview | null>(null);

  const filtered = useMemo(() => {
    if (!overviews) return [];
    let result = overviews;

    if (statusFilter) {
      result = result.filter((p) => p.status === statusFilter);
    }

    const q = searchText.trim().toLowerCase();
    if (q) {
      result = result.filter(
        (p) =>
          p.name.toLowerCase().includes(q) ||
          (p.description ?? '').toLowerCase().includes(q) ||
          (p.goal ?? '').toLowerCase().includes(q) ||
          (p.tags ?? []).some((t) => t.toLowerCase().includes(q)),
      );
    }

    return result;
  }, [overviews, searchText, statusFilter]);

  const handleEnter = (project: ProjectOverview) => {
    selectProject({
      id: project.id,
      name: project.name,
      description: project.description,
      goal: project.goal,
      tags: project.tags,
      status: project.status,
      created_at: project.created_at,
      updated_at: project.updated_at,
    });
  };

  const handleEdit = (project: ProjectOverview) => {
    setEditTarget(project);
  };

  const handleClearFilters = () => {
    setSearchText('');
    setStatusFilter('');
  };

  // ── Error state ──
  if (isError) {
    return (
      <>
        <PageHeader
          title="项目中心"
          description="管理您的需求分析项目"
        />
        <ErrorState
          message={
            error instanceof Error
              ? error.message
              : '无法连接 API，请确认服务已启动'
          }
          onRetry={() => refetch()}
        />
      </>
    );
  }

  // ── Loading state ──
  if (isLoading) {
    return (
      <>
        <PageHeader
          title="项目中心"
          description="管理您的需求分析项目"
        />
        <LoadingState tip="加载项目列表…" />
      </>
    );
  }

  // ── Empty state (no projects at all) ──
  if (!overviews || overviews.length === 0) {
    return (
      <>
        <PageHeader
          title="项目中心"
          description="管理您的需求分析项目"
        />
        <EmptyState
          title="暂无项目"
          description="创建您的第一个项目，开始需求分析与评审。"
          actionLabel="新建项目"
          onAction={() => setCreateOpen(true)}
        />
        <CreateProjectDialog
          open={createOpen}
          onClose={() => setCreateOpen(false)}
        />
      </>
    );
  }

  const hasFilters = searchText.trim() || statusFilter;

  return (
    <div style={{ maxWidth: 1720, margin: '0 auto', width: '100%' }}>
      <PageHeader
        title="项目中心"
        description="管理您的需求分析项目"
        extra={
          <div style={{ display: 'flex', gap: 8 }}>
            <Button
              icon={<RobotOutlined />}
              onClick={() => {
                if (currentProject) {
                  navigate(`/ai-assistant?project_id=${currentProject.id}&returnTo=/projects`);
                } else {
                  navigate('/ai-assistant');
                }
              }}
            >
              用 AI 分析需求
            </Button>
            <Button
              type="primary"
              icon={<PlusOutlined />}
              onClick={() => setCreateOpen(true)}
            >
              新建项目
            </Button>
          </div>
        }
      />

      {/* Toolbar */}
      <div
        style={{
          display: 'flex',
          gap: 12,
          marginBottom: 20,
          alignItems: 'center',
        }}
      >
        <Input
          placeholder="搜索名称、简介、目标或标签…"
          value={searchText}
          onChange={(e) => setSearchText(e.target.value)}
          allowClear
          style={{ width: 320, flexShrink: 0 }}
        />
        <Select
          value={statusFilter}
          onChange={setStatusFilter}
          options={STATUS_FILTER_OPTIONS}
          style={{ width: 130, flexShrink: 0 }}
        />
        {hasFilters && (
          <Button icon={<ClearOutlined />} onClick={handleClearFilters} style={{ flexShrink: 0 }}>
            清除
          </Button>
        )}
        <div style={{ flex: 1 }} />
        <span style={{ color: 'var(--rp-secondary)', fontSize: 13, whiteSpace: 'nowrap', flexShrink: 0 }}>
          共 {filtered.length} 个项目
        </span>
      </div>

      {/* No results after filtering */}
      {filtered.length === 0 && (
        <EmptyState
          title="没有匹配的项目"
          description="尝试调整搜索条件或状态筛选。"
          actionLabel="清除筛选"
          onAction={handleClearFilters}
        />
      )}

      {/* Project cards grid — responsive: 4 cols max, 3 on lg, 2 on md, 1 on sm */}
      <Row gutter={[16, 16]}>
        {filtered.map((project) => (
          <Col key={project.id} xs={24} sm={12} md={12} lg={8} xl={6} xxl={6}>
            <ProjectCard
              project={project}
              isSelected={currentProject?.id === project.id}
              onEnter={handleEnter}
              onEdit={handleEdit}
            />
          </Col>
        ))}
      </Row>

      <CreateProjectDialog open={createOpen} onClose={() => setCreateOpen(false)} />

      {editTarget && (
        <EditProjectDialog
          project={editTarget}
          open={!!editTarget}
          onClose={() => setEditTarget(null)}
        />
      )}
    </div>
  );
}
