import { useState } from 'react';
import {
  Button,
  Input,
  Tag,
  Spin,
  Modal,
  Tooltip,
} from 'antd';
import {
  PlusOutlined,
  SearchOutlined,
  EditOutlined,
  DeleteOutlined,
  InboxOutlined,
  UndoOutlined,
  ExclamationCircleOutlined,
} from '@ant-design/icons';
import { useSessions, useCreateTemporarySession, useRenameSession, useArchiveSession, useRestoreSession, useDeleteSession } from '../hooks';
import { SESSION_MODE_LABELS } from '../labels';
import styles from './SessionSidebar.module.css';

interface SessionSidebarProps {
  selectedSessionId: string | undefined;
  projectId: string | undefined;
  onSelectSession: (sessionId: string) => void;
}

export function SessionSidebar({
  selectedSessionId,
  projectId,
  onSelectSession,
}: SessionSidebarProps) {
  const [search, setSearch] = useState('');
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState('');

  const { data: sessions, isLoading, isError, refetch } = useSessions(
    projectId ? { projectId } : {},
  );
  const createMutation = useCreateTemporarySession();
  const renameMutation = useRenameSession();
  const archiveMutation = useArchiveSession();
  const restoreMutation = useRestoreSession();
  const deleteMutation = useDeleteSession();

  const filtered = sessions
    ? sessions.filter((s) => {
        if (search.trim()) {
          return s.title.toLowerCase().includes(search.trim().toLowerCase());
        }
        return true;
      })
    : [];

  const activeSessions = filtered.filter((s) => s.status === 'active');
  const archivedSessions = filtered.filter((s) => s.status === 'archived');

  const handleCreate = async () => {
    try {
      const s = await createMutation.mutateAsync();
      onSelectSession(s.id);
    } catch {
      // error handled by mutation
    }
  };

  const handleStartRename = (sessionId: string, currentTitle: string) => {
    setEditingId(sessionId);
    setEditTitle(currentTitle);
  };

  const handleRenameOk = async (sessionId: string) => {
    if (!editTitle.trim()) {
      setEditingId(null);
      return;
    }
    try {
      await renameMutation.mutateAsync({ sessionId, title: editTitle.trim() });
      setEditingId(null);
    } catch {
      // error handled by mutation
    }
  };

  const handleArchive = (sessionId: string) => {
    Modal.confirm({
      title: '归档会话',
      icon: <ExclamationCircleOutlined />,
      content: '归档后会话变为只读，确定要归档吗？',
      okText: '归档',
      cancelText: '取消',
      onOk: () => archiveMutation.mutateAsync(sessionId),
    });
  };

  const handleRestore = (sessionId: string) => {
    restoreMutation.mutateAsync(sessionId);
  };

  const handleDelete = (sessionId: string) => {
    Modal.confirm({
      title: '删除会话',
      icon: <ExclamationCircleOutlined />,
      content: '删除后不可恢复，确定要删除此会话吗？',
      okText: '删除',
      okType: 'danger',
      cancelText: '取消',
      onOk: () => deleteMutation.mutateAsync(sessionId),
    });
  };

  const renderSessionItem = (s: (typeof filtered)[number]) => {
    const isActive = s.id === selectedSessionId;
    const isEditing = editingId === s.id;

    return (
      <div
        key={s.id}
        className={`${styles.sessionItem} ${isActive ? styles.sessionItemActive : ''}`}
        onClick={() => onSelectSession(s.id)}
        role="button"
        tabIndex={0}
        aria-label={`会话：${s.title}`}
        onKeyDown={(e) => {
          if (e.key === 'Enter') onSelectSession(s.id);
        }}
      >
        <div className={styles.sessionInfo}>
          {isEditing ? (
            <Input
              size="small"
              value={editTitle}
              onChange={(e) => setEditTitle(e.target.value)}
              onPressEnter={() => handleRenameOk(s.id)}
              onBlur={() => handleRenameOk(s.id)}
              autoFocus
              onClick={(e) => e.stopPropagation()}
              aria-label="编辑会话标题"
            />
          ) : (
            <>
              <div className={styles.sessionTitle}>{s.title}</div>
              <div className={styles.sessionMeta}>
                <Tag style={{ fontSize: 11, padding: '0 6px', lineHeight: '18px' }}>
                  {SESSION_MODE_LABELS[s.mode]}
                </Tag>
                {s.projectName && (
                  <span>{s.projectName}</span>
                )}
                <span>{s.messageCount} 条消息</span>
                <span>{new Date(s.updatedAt).toLocaleDateString('zh-CN')}</span>
              </div>
            </>
          )}
        </div>
        <div
          className={styles.sessionActions}
          onClick={(e) => e.stopPropagation()}
        >
          {s.status === 'active' && (
            <>
              <Tooltip title="重命名">
                <Button
                  size="small"
                  type="text"
                  icon={<EditOutlined />}
                  onClick={() => handleStartRename(s.id, s.title)}
                  aria-label="重命名会话"
                />
              </Tooltip>
              <Tooltip title="归档">
                <Button
                  size="small"
                  type="text"
                  icon={<InboxOutlined />}
                  onClick={() => handleArchive(s.id)}
                  aria-label="归档会话"
                />
              </Tooltip>
              <Tooltip title="删除">
                <Button
                  size="small"
                  type="text"
                  danger
                  icon={<DeleteOutlined />}
                  onClick={() => handleDelete(s.id)}
                  aria-label="删除会话"
                />
              </Tooltip>
            </>
          )}
          {s.status === 'archived' && (
            <>
              <Tooltip title="恢复">
                <Button
                  size="small"
                  type="text"
                  icon={<UndoOutlined />}
                  onClick={() => handleRestore(s.id)}
                  aria-label="恢复会话"
                />
              </Tooltip>
              <Tooltip title="删除">
                <Button
                  size="small"
                  type="text"
                  danger
                  icon={<DeleteOutlined />}
                  onClick={() => handleDelete(s.id)}
                  aria-label="删除会话"
                />
              </Tooltip>
            </>
          )}
        </div>
      </div>
    );
  };

  return (
    <div className={styles.sidebar}>
      <div className={styles.header}>
        <div className={styles.headerTitle}>会话列表</div>
        <Button
          type="primary"
          icon={<PlusOutlined />}
          block
          onClick={handleCreate}
          loading={createMutation.isPending}
          aria-label="新建会话"
          style={{ marginBottom: 8 }}
        >
          新建会话
        </Button>
        <Input
          className={styles.searchInput}
          placeholder="搜索会话…"
          prefix={<SearchOutlined />}
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          allowClear
          aria-label="搜索会话"
        />
      </div>

      <div className={styles.listArea}>
        {isLoading && (
          <div style={{ textAlign: 'center', padding: '32px 0' }}>
            <Spin size="small" />
          </div>
        )}

        {isError && (
          <div className={styles.emptyState}>
            <p>加载失败</p>
            <Button size="small" onClick={() => refetch()}>
              重试
            </Button>
          </div>
        )}

        {!isLoading && !isError && filtered.length === 0 && (
          <div className={styles.emptyState}>
            <p>暂无会话</p>
            <p style={{ fontSize: 12, color: 'var(--rp-secondary)' }}>
              点击「新建会话」开始
            </p>
          </div>
        )}

        {activeSessions.map(renderSessionItem)}

        {archivedSessions.length > 0 && (
          <div className={styles.archivedSection}>
            <div
              style={{
                padding: '8px 16px',
                fontSize: 12,
                color: 'var(--rp-secondary)',
                fontWeight: 500,
              }}
            >
              已归档 ({archivedSessions.length})
            </div>
            {archivedSessions.map(renderSessionItem)}
          </div>
        )}
      </div>
    </div>
  );
}
