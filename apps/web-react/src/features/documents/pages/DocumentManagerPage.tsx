import { useState, useMemo } from 'react';
import { Button, Input, Select, Table, Tag, Space } from 'antd';
import {
  PlusOutlined,
  UploadOutlined,
  SnippetsOutlined,
  HistoryOutlined,
} from '@ant-design/icons';
import { useProjectContext } from '@/features/projects/context';
import { useDocuments } from '../hooks';
import { PageHeader } from '@/components/PageHeader';
import { LoadingState } from '@/components/LoadingState';
import { EmptyState } from '@/components/EmptyState';
import { ErrorState } from '@/components/ErrorState';
import { CreateDocumentDialog } from '../components/CreateDocumentDialog';
import { UploadVersionDialog } from '../components/UploadVersionDialog';
import { PasteVersionDialog } from '../components/PasteVersionDialog';
import { VersionDrawer } from '../components/VersionDrawer';
import { getStatusStyle } from '@/lib/statusStyles';
import type { DocumentInfo } from '../schemas';
import dayjs from 'dayjs';

const STATUS_OPTIONS = [
  { value: '', label: '全部状态' },
  { value: 'active', label: '进行中' },
  { value: 'draft', label: '草稿' },
  { value: 'completed', label: '已完成' },
  { value: 'archived', label: '已归档' },
];

export function DocumentManagerPage() {
  const { currentProject } = useProjectContext();
  const projectId = currentProject?.id;

  const { data: documents, isLoading, isError, error, refetch } = useDocuments(projectId);

  const [searchText, setSearchText] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [createOpen, setCreateOpen] = useState(false);
  const [uploadTarget, setUploadTarget] = useState<DocumentInfo | null>(null);
  const [pasteTarget, setPasteTarget] = useState<DocumentInfo | null>(null);
  const [versionDoc, setVersionDoc] = useState<DocumentInfo | null>(null);

  const filtered = useMemo(() => {
    if (!documents) return [];
    let result = documents;
    if (statusFilter) {
      result = result.filter((d) => d.status === statusFilter);
    }
    const q = searchText.trim().toLowerCase();
    if (q) {
      result = result.filter(
        (d) =>
          d.title.toLowerCase().includes(q) ||
          (d.description ?? '').toLowerCase().includes(q),
      );
    }
    return result;
  }, [documents, searchText, statusFilter]);

  // ── No project selected ──
  if (!projectId) {
    return (
      <>
        <PageHeader title="文档管理" description="管理当前项目的文档和版本" />
        <EmptyState
          title="尚未选择项目"
          description="请先在项目中心选择一个项目，然后访问文档管理。"
        />
      </>
    );
  }

  // ── Error ──
  if (isError) {
    return (
      <>
        <PageHeader title="文档管理" description="管理当前项目的文档和版本" />
        <ErrorState
          message={error instanceof Error ? error.message : '无法加载文档列表'}
          onRetry={() => refetch()}
        />
      </>
    );
  }

  // ── Loading ──
  if (isLoading) {
    return (
      <>
        <PageHeader title="文档管理" description="管理当前项目的文档和版本" />
        <LoadingState tip="加载文档列表…" />
      </>
    );
  }

  const columns = [
    {
      title: '文档名称',
      dataIndex: 'title',
      key: 'title',
      ellipsis: true,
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
      title: '描述',
      dataIndex: 'description',
      key: 'description',
      ellipsis: true,
      width: 200,
      render: (v: string | null) => v || '—',
    },
    {
      title: '更新时间',
      dataIndex: 'updated_at',
      key: 'updated_at',
      width: 160,
      render: (v: string) => dayjs(v).format('YYYY-MM-DD HH:mm'),
    },
    {
      title: '操作',
      key: 'actions',
      width: 260,
      render: (_: unknown, record: DocumentInfo) => (
        <Space size={4}>
          <Button
            size="small"
            icon={<HistoryOutlined />}
            onClick={() => setVersionDoc(record)}
          >
            版本
          </Button>
          <Button
            size="small"
            icon={<UploadOutlined />}
            onClick={() => setUploadTarget(record)}
          >
            上传
          </Button>
          <Button
            size="small"
            icon={<SnippetsOutlined />}
            onClick={() => setPasteTarget(record)}
          >
            粘贴
          </Button>
        </Space>
      ),
    },
  ];

  return (
    <div style={{ maxWidth: 1720, margin: '0 auto', width: '100%' }}>
      <PageHeader
        title="文档管理"
        description={`当前项目：${currentProject?.name ?? '—'}`}
        extra={
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateOpen(true)}>
            新建文档
          </Button>
        }
      />

      {/* Toolbar */}
      <div style={{ display: 'flex', gap: 12, marginBottom: 20, alignItems: 'center' }}>
        <Input
          placeholder="搜索文档名称或描述…"
          value={searchText}
          onChange={(e) => setSearchText(e.target.value)}
          allowClear
          style={{ width: 300, flexShrink: 0 }}
        />
        <Select
          value={statusFilter}
          onChange={setStatusFilter}
          options={STATUS_OPTIONS}
          style={{ width: 130, flexShrink: 0 }}
        />
        <div style={{ flex: 1 }} />
        <span style={{ color: 'var(--rp-secondary)', fontSize: 13 }}>
          共 {filtered.length} 个文档
        </span>
      </div>

      {/* Empty */}
      {!documents || documents.length === 0 ? (
        <EmptyState
          title="暂无文档"
          description="创建文档并上传文件或粘贴文本，开始 AI 需求分析。"
          actionLabel="新建文档"
          onAction={() => setCreateOpen(true)}
        />
      ) : filtered.length === 0 ? (
        <EmptyState
          title="没有匹配的文档"
          description="尝试调整搜索条件或状态筛选。"
        />
      ) : (
        <Table
          dataSource={filtered}
          columns={columns}
          rowKey="id"
          size="middle"
          pagination={false}
          locale={{ emptyText: '暂无文档' }}
        />
      )}

      <CreateDocumentDialog
        projectId={projectId}
        open={createOpen}
        onClose={() => setCreateOpen(false)}
      />
      {uploadTarget && (
        <UploadVersionDialog
          projectId={projectId}
          documentId={uploadTarget.id}
          documentTitle={uploadTarget.title}
          open={!!uploadTarget}
          onClose={() => setUploadTarget(null)}
        />
      )}
      {pasteTarget && (
        <PasteVersionDialog
          projectId={projectId}
          documentId={pasteTarget.id}
          documentTitle={pasteTarget.title}
          open={!!pasteTarget}
          onClose={() => setPasteTarget(null)}
        />
      )}
      {versionDoc && (
        <VersionDrawer
          projectId={projectId}
          document={versionDoc}
          open={!!versionDoc}
          onClose={() => setVersionDoc(null)}
        />
      )}
    </div>
  );
}
