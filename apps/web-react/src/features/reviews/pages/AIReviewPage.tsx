import { Table, Tag, Alert } from 'antd';
import { useProjectContext } from '@/features/projects/context';
import { useReviewRuns } from '../hooks';
import { PageHeader } from '@/components/PageHeader';
import { LoadingState } from '@/components/LoadingState';
import { EmptyState } from '@/components/EmptyState';
import { ErrorState } from '@/components/ErrorState';
import { getStatusStyle } from '@/lib/statusStyles';
import dayjs from 'dayjs';

export function AIReviewPage() {
  const { currentProject } = useProjectContext();
  const projectId = currentProject?.id;

  const { data: reviewRuns, isLoading, isError, error, refetch } = useReviewRuns(projectId);

  if (!projectId) {
    return (
      <>
        <PageHeader title="AI 评审记录" description="查看当前项目的 AI 评审历史" />
        <EmptyState
          title="尚未选择项目"
          description="请先在项目中心选择一个项目。"
        />
      </>
    );
  }

  if (isError) {
    return (
      <>
        <PageHeader title="AI 评审记录" description="查看当前项目的 AI 评审历史" />
        <ErrorState
          message={error instanceof Error ? error.message : '无法加载评审记录'}
          onRetry={() => refetch()}
        />
      </>
    );
  }

  if (isLoading) {
    return (
      <>
        <PageHeader title="AI 评审记录" description="查看当前项目的 AI 评审历史" />
        <LoadingState tip="加载评审记录…" />
      </>
    );
  }

  const columns = [
    {
      title: '评审目标',
      dataIndex: 'review_goal',
      key: 'review_goal',
      ellipsis: true,
      render: (v: string | null) => v || '—',
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      width: 100,
      render: (status: string) => {
        const style = getStatusStyle(status);
        return (
          <Tag style={{ backgroundColor: style.bg, color: style.color, border: 'none' }}>
            {style.label}
          </Tag>
        );
      },
    },
    {
      title: '创建时间',
      dataIndex: 'created_at',
      key: 'created_at',
      width: 160,
      render: (v: string | null) => (v ? dayjs(v).format('YYYY-MM-DD HH:mm') : '—'),
    },
    {
      title: '开始时间',
      dataIndex: 'started_at',
      key: 'started_at',
      width: 160,
      render: (v: string | null) => (v ? dayjs(v).format('YYYY-MM-DD HH:mm') : '—'),
    },
    {
      title: '完成时间',
      dataIndex: 'completed_at',
      key: 'completed_at',
      width: 160,
      render: (v: string | null) => (v ? dayjs(v).format('YYYY-MM-DD HH:mm') : '—'),
    },
  ];

  return (
    <div style={{ maxWidth: 1720, margin: '0 auto', width: '100%' }}>
      <PageHeader
        title="AI 评审记录"
        description={`当前项目：${currentProject.name}`}
      />

      <Alert
        message="AI 评审记录通过工作单发起"
        description="评审记录来自需求工作单的 AI 评审流程。当前显示基于 ReviewRun 数据的只读列表。完整的评审详情和 Evidence 查看将在 R4 工作单详情中实现。"
        type="info"
        showIcon
        style={{ marginBottom: 20 }}
      />

      {!reviewRuns || reviewRuns.length === 0 ? (
        <EmptyState
          title="暂无评审记录"
          description="当前项目尚未发起 AI 评审。请前往需求工作单创建并启动评审。"
        />
      ) : (
        <Table
          dataSource={reviewRuns}
          columns={columns}
          rowKey="id"
          size="middle"
          pagination={false}
        />
      )}
    </div>
  );
}
