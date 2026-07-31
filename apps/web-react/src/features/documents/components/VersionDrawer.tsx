import { Drawer, Table, Tag, Descriptions, Empty } from 'antd';
import { useDocumentVersions } from '../hooks';
import { LoadingState } from '@/components/LoadingState';
import { ErrorState } from '@/components/ErrorState';
import type { DocumentInfo } from '../schemas';
import { getStatusStyle } from '@/lib/statusStyles';
import dayjs from 'dayjs';

interface VersionDrawerProps {
  projectId: string;
  document: DocumentInfo;
  open: boolean;
  onClose: () => void;
}

export function VersionDrawer({ projectId, document: doc, open, onClose }: VersionDrawerProps) {
  const { data: versions, isLoading, isError, error, refetch } = useDocumentVersions(
    projectId,
    open ? doc.id : undefined,
  );

  const columns = [
    {
      title: '版本',
      dataIndex: 'version_number',
      key: 'version_number',
      width: 70,
      render: (v: number) => `v${v}`,
    },
    {
      title: '文件名',
      dataIndex: 'filename',
      key: 'filename',
      ellipsis: true,
      render: (v: string | null) => v || '—',
    },
    {
      title: '类型',
      dataIndex: 'document_type',
      key: 'document_type',
      width: 90,
    },
    {
      title: '来源',
      dataIndex: 'source_kind',
      key: 'source_kind',
      width: 80,
      render: (v: string) => {
        const label: Record<string, string> = { upload: '上传', paste: '粘贴' };
        return label[v] ?? v;
      },
    },
    {
      title: '解析状态',
      dataIndex: 'parse_status',
      key: 'parse_status',
      width: 100,
      render: (status: string) => {
        const style = getStatusStyle(status);
        return (
          <Tag
            style={{
              backgroundColor: style.bg,
              color: style.color,
              border: 'none',
            }}
          >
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
      render: (v: string) => dayjs(v).format('YYYY-MM-DD HH:mm'),
    },
  ];

  return (
    <Drawer
      title={`版本历史 — ${doc.title}`}
      open={open}
      onClose={onClose}
      width={720}
    >
      <Descriptions column={2} size="small" style={{ marginBottom: 20 }}>
        <Descriptions.Item label="文档名称">{doc.title}</Descriptions.Item>
        <Descriptions.Item label="状态">
          <Tag
            style={{
              backgroundColor: getStatusStyle(doc.status).bg,
              color: getStatusStyle(doc.status).color,
              border: 'none',
            }}
          >
            {getStatusStyle(doc.status).label}
          </Tag>
        </Descriptions.Item>
        {doc.description && (
          <Descriptions.Item label="描述" span={2}>{doc.description}</Descriptions.Item>
        )}
        <Descriptions.Item label="创建时间">
          {dayjs(doc.created_at).format('YYYY-MM-DD HH:mm')}
        </Descriptions.Item>
        <Descriptions.Item label="更新时间">
          {dayjs(doc.updated_at).format('YYYY-MM-DD HH:mm')}
        </Descriptions.Item>
      </Descriptions>

      <h4 style={{ marginBottom: 12, color: 'var(--rp-title)', fontSize: 14 }}>
        版本列表
      </h4>

      {isLoading && <LoadingState tip="加载版本列表…" />}
      {isError && (
        <ErrorState
          message={error instanceof Error ? error.message : '加载版本失败'}
          onRetry={() => refetch()}
        />
      )}
      {versions && versions.length === 0 && (
        <Empty description="暂无版本，请上传文件或粘贴文本" />
      )}
      {versions && versions.length > 0 && (
        <Table
          dataSource={versions}
          columns={columns}
          rowKey="id"
          size="small"
          pagination={false}
        />
      )}
    </Drawer>
  );
}
