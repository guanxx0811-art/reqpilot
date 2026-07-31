import { useState } from 'react';
import {
  Button,
  Tag,
  Modal,
  Input,
  Space,
  Tooltip,
  message,
} from 'antd';
import {
  EditOutlined,
  DeleteOutlined,
  InboxOutlined,
  UndoOutlined,
  ExclamationCircleOutlined,
} from '@ant-design/icons';
import { useSession, useRenameSession, useArchiveSession, useRestoreSession, useDeleteSession } from '../hooks';
import { SESSION_MODE_LABELS, SESSION_STATUS_LABELS } from '../labels';

interface AssistantHeaderProps {
  sessionId: string;
}

export function AssistantHeader({ sessionId }: AssistantHeaderProps) {
  const { data: session } = useSession(sessionId);
  const renameMutation = useRenameSession();
  const archiveMutation = useArchiveSession();
  const restoreMutation = useRestoreSession();
  const deleteMutation = useDeleteSession();

  const [renameOpen, setRenameOpen] = useState(false);
  const [newTitle, setNewTitle] = useState('');

  if (!session) return null;

  const isArchived = session.status === 'archived';

  const handleRename = () => {
    setNewTitle(session.title);
    setRenameOpen(true);
  };

  const handleRenameOk = async () => {
    if (!newTitle.trim()) return;
    try {
      await renameMutation.mutateAsync({ sessionId, title: newTitle.trim() });
      setRenameOpen(false);
      message.success('会话已重命名');
    } catch {
      message.error('重命名失败');
    }
  };

  const handleArchive = async () => {
    Modal.confirm({
      title: '归档会话',
      icon: <ExclamationCircleOutlined />,
      content: '归档后会话变为只读，确定要归档吗？',
      okText: '归档',
      cancelText: '取消',
      onOk: async () => {
        try {
          await archiveMutation.mutateAsync(sessionId);
          message.success('会话已归档');
        } catch {
          message.error('归档失败');
        }
      },
    });
  };

  const handleRestore = async () => {
    try {
      await restoreMutation.mutateAsync(sessionId);
      message.success('会话已恢复');
    } catch {
      message.error('恢复失败');
    }
  };

  const handleDelete = () => {
    Modal.confirm({
      title: '删除会话',
      icon: <ExclamationCircleOutlined />,
      content: '删除后不可恢复，确定要删除此会话吗？',
      okText: '删除',
      okType: 'danger',
      cancelText: '取消',
      onOk: async () => {
        try {
          await deleteMutation.mutateAsync(sessionId);
          message.success('会话已删除');
        } catch {
          message.error('删除失败');
        }
      },
    });
  };

  return (
    <div
      style={{
        padding: '12px 20px',
        borderBottom: '1px solid var(--rp-normal-border)',
        display: 'flex',
        alignItems: 'center',
        gap: 12,
        background: 'var(--rp-white, #fff)',
      }}
    >
      <h2
        style={{
          margin: 0,
          fontSize: 16,
          fontWeight: 600,
          color: 'var(--rp-title)',
          flex: 1,
          overflow: 'hidden',
          textOverflow: 'ellipsis',
          whiteSpace: 'nowrap',
        }}
      >
        {session.title}
      </h2>

      <Tag>{SESSION_MODE_LABELS[session.mode]}</Tag>

      {isArchived && <Tag color="default">{SESSION_STATUS_LABELS.archived}</Tag>}

      {!isArchived && (
        <Space size={4}>
          <Tooltip title="重命名">
            <Button
              size="small"
              icon={<EditOutlined />}
              onClick={handleRename}
              aria-label="重命名会话"
            />
          </Tooltip>
          <Tooltip title="归档">
            <Button
              size="small"
              icon={<InboxOutlined />}
              onClick={handleArchive}
              aria-label="归档会话"
            />
          </Tooltip>
          <Tooltip title="删除">
            <Button
              size="small"
              danger
              icon={<DeleteOutlined />}
              onClick={handleDelete}
              aria-label="删除会话"
            />
          </Tooltip>
        </Space>
      )}

      {isArchived && (
        <Tooltip title="恢复会话">
          <Button
            size="small"
            icon={<UndoOutlined />}
            onClick={handleRestore}
            aria-label="恢复会话"
          />
        </Tooltip>
      )}

      <Modal
        title="重命名会话"
        open={renameOpen}
        onOk={handleRenameOk}
        onCancel={() => setRenameOpen(false)}
        okText="保存"
        cancelText="取消"
        confirmLoading={renameMutation.isPending}
      >
        <Input
          value={newTitle}
          onChange={(e) => setNewTitle(e.target.value)}
          onPressEnter={handleRenameOk}
          placeholder="输入新标题"
          aria-label="会话标题"
        />
      </Modal>
    </div>
  );
}
