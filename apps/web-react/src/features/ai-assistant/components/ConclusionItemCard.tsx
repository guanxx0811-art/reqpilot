import { useState } from 'react';
import {
  Button,
  Tag,
  Modal,
  Input,
  message,
  Tooltip,
} from 'antd';
import {
  CheckOutlined,
  EditOutlined,
  DeleteOutlined,
  FileSearchOutlined,
  HistoryOutlined,
  CloseOutlined,
  QuestionCircleOutlined,
  ExclamationCircleOutlined,
} from '@ant-design/icons';
import type { ConclusionItemView } from '../schemas';
import { STATUS_LABELS } from '../labels';
import { useConfirmConclusion, useEditConclusion, useDiscardConclusion, useAdoptRevision, useRejectRevision, useResolveClarification } from '../hooks';
import { AssistantApiError } from '../api/errors';
import { AssistantStatusBanner } from './AssistantStatusBanner';
import styles from './ConclusionItemCard.module.css';

interface ConclusionItemCardProps {
  item: ConclusionItemView;
  sessionId: string;
  isArchived: boolean;
  onShowRevisions?: () => void;
}

function statusColor(status: string): string {
  switch (status) {
    case 'confirmed':
      return 'green';
    case 'ai_suggested':
      return 'purple';
    case 'needs_clarification':
      return 'orange';
    default:
      return 'default';
  }
}

export function ConclusionItemCard({
  item,
  sessionId,
  isArchived,
  onShowRevisions,
}: ConclusionItemCardProps) {
  const confirmMutation = useConfirmConclusion();
  const editMutation = useEditConclusion();
  const discardMutation = useDiscardConclusion();
  const adoptMutation = useAdoptRevision();
  const rejectMutation = useRejectRevision();
  const resolveMutation = useResolveClarification();

  const [editOpen, setEditOpen] = useState(false);
  const [editContent, setEditContent] = useState('');
  const [clarifyOpen, setClarifyOpen] = useState(false);
  const [clarifyText, setClarifyText] = useState('');
  const [showSources, setShowSources] = useState(false);
  const [conflictMsg, setConflictMsg] = useState<string | null>(null);

  const handleConfirm = async () => {
    try {
      await confirmMutation.mutateAsync({
        sessionId,
        itemId: item.id,
        expectedRowVersion: item.rowVersion,
      });
      message.success('已确认');
      setConflictMsg(null);
    } catch (e) {
      if (e instanceof AssistantApiError && e.code === 'CONCLUSION_ROW_VERSION_CONFLICT') {
        setConflictMsg(e.message);
      }
    }
  };

  const handleEditOpen = () => {
    setEditContent(item.content);
    setEditOpen(true);
  };

  const handleEditOk = async () => {
    try {
      await editMutation.mutateAsync({
        sessionId,
        itemId: item.id,
        content: editContent,
        expectedRowVersion: item.rowVersion,
      });
      setEditOpen(false);
      message.success('已保存');
      setConflictMsg(null);
    } catch (e) {
      if (e instanceof AssistantApiError && e.code === 'CONCLUSION_ROW_VERSION_CONFLICT') {
        setConflictMsg(e.message);
        setEditOpen(false);
      }
    }
  };

  const handleDiscard = () => {
    Modal.confirm({
      title: '废弃结论',
      icon: <ExclamationCircleOutlined />,
      content: '确定要废弃此结论吗？此操作不可撤销。',
      okText: '废弃',
      okType: 'danger',
      cancelText: '取消',
      onOk: async () => {
        try {
          await discardMutation.mutateAsync({
            sessionId,
            itemId: item.id,
            expectedRowVersion: item.rowVersion,
          });
          message.success('已废弃');
        } catch (e) {
          if (e instanceof AssistantApiError && e.code === 'CONCLUSION_ROW_VERSION_CONFLICT') {
            setConflictMsg(e.message);
          }
        }
      },
    });
  };

  const handleAdopt = async () => {
    if (!item.proposedChange) return;
    try {
      await adoptMutation.mutateAsync({
        sessionId,
        itemId: item.id,
        revisionId: item.proposedChange.id,
        expectedRowVersion: item.rowVersion,
      });
      message.success('已采用建议');
      setConflictMsg(null);
    } catch (e) {
      if (e instanceof AssistantApiError && e.code === 'CONCLUSION_ROW_VERSION_CONFLICT') {
        setConflictMsg(e.message);
      }
    }
  };

  const handleReject = async () => {
    if (!item.proposedChange) return;
    try {
      await rejectMutation.mutateAsync({
        sessionId,
        itemId: item.id,
        revisionId: item.proposedChange.id,
      });
      message.success('已拒绝建议');
    } catch {
      // error handled by mutation
    }
  };

  const handleClarifyOpen = () => {
    setClarifyText('');
    setClarifyOpen(true);
  };

  const handleClarifyOk = async () => {
    try {
      await resolveMutation.mutateAsync({
        sessionId,
        itemId: item.id,
        resolution: clarifyText,
        expectedRowVersion: item.rowVersion,
      });
      setClarifyOpen(false);
      message.success('已解决');
      setConflictMsg(null);
    } catch (e) {
      if (e instanceof AssistantApiError && e.code === 'CONCLUSION_ROW_VERSION_CONFLICT') {
        setConflictMsg(e.message);
        setClarifyOpen(false);
      }
    }
  };

  return (
    <div className={styles.card}>
      {conflictMsg && (
        <AssistantStatusBanner type="conflict" message={conflictMsg} />
      )}

      <div className={styles.cardHeader}>
        <Tag color={statusColor(item.status)}>
          {STATUS_LABELS[item.status]}
        </Tag>
        <span style={{ fontSize: 11, color: 'var(--rp-secondary)' }}>
          v{item.rowVersion}
        </span>
      </div>

      <div className={styles.cardContent}>{item.content}</div>

      <div className={styles.cardMeta}>
        {new Date(item.updatedAt).toLocaleString('zh-CN')}
      </div>

      {/* Proposal banner */}
      {item.proposedChange && !isArchived && (
        <div className={styles.proposalBanner}>
          <div className={styles.proposalLabel}>💡 AI 修改建议</div>
          <div className={styles.proposalContent}>
            {item.proposedChange.proposedContent}
          </div>
          {item.proposedChange.reason && (
            <div className={styles.proposalReason}>
              原因：{item.proposedChange.reason}
            </div>
          )}
          <div className={styles.cardActions}>
            <Button
              size="small"
              type="primary"
              icon={<CheckOutlined />}
              onClick={handleAdopt}
              loading={adoptMutation.isPending}
              aria-label="采用 AI 建议"
            >
              采用
            </Button>
            <Button
              size="small"
              icon={<CloseOutlined />}
              onClick={handleReject}
              loading={rejectMutation.isPending}
              aria-label="拒绝 AI 建议"
            >
              拒绝
            </Button>
          </div>
        </div>
      )}

      {/* Source refs */}
      {showSources && item.sourceRefs.length > 0 && (
        <div className={styles.sourceRefs}>
          {item.sourceRefs.map((ref, i) => (
            <div
              key={i}
              className={`${styles.sourceRef} ${!ref.available ? styles.sourceRefUnavailable : ''}`}
            >
              <FileSearchOutlined />
              <span>
                {ref.label}
                {!ref.available && (
                  <Tooltip title="来源当前不可用">
                    <span style={{ marginLeft: 6, color: 'var(--rp-warning)' }}>
                      ⚠
                    </span>
                  </Tooltip>
                )}
              </span>
              <Tag style={{ fontSize: 10, marginLeft: 4 }}>
                {ref.type === 'user_message'
                  ? '用户'
                  : ref.type === 'project_document'
                    ? '文档'
                    : ref.type === 'requirement_version'
                      ? '需求'
                      : 'AI'}
              </Tag>
            </div>
          ))}
        </div>
      )}

      {/* Actions */}
      {!isArchived && (
        <div className={styles.cardActions}>
          {item.status === 'ai_suggested' && (
            <>
              <Button
                size="small"
                icon={<CheckOutlined />}
                onClick={handleConfirm}
                loading={confirmMutation.isPending}
                aria-label="确认结论"
              >
                确认
              </Button>
              <Button
                size="small"
                icon={<EditOutlined />}
                onClick={handleEditOpen}
                aria-label="编辑结论"
              >
                编辑
              </Button>
              <Button
                size="small"
                danger
                icon={<DeleteOutlined />}
                onClick={handleDiscard}
                aria-label="废弃结论"
              >
                废弃
              </Button>
            </>
          )}

          {item.status === 'confirmed' && !item.proposedChange && (
            <>
              <Button
                size="small"
                icon={<EditOutlined />}
                onClick={handleEditOpen}
                aria-label="编辑结论"
              >
                编辑
              </Button>
              <Button
                size="small"
                icon={<FileSearchOutlined />}
                onClick={() => setShowSources(!showSources)}
                aria-label="查看来源"
              >
                来源
              </Button>
              <Button
                size="small"
                icon={<HistoryOutlined />}
                onClick={onShowRevisions}
                aria-label="查看修订历史"
              >
                修订
              </Button>
            </>
          )}

          {item.status === 'confirmed' && item.proposedChange && (
            <>
              <Button
                size="small"
                icon={<FileSearchOutlined />}
                onClick={() => setShowSources(!showSources)}
                aria-label="查看来源"
              >
                来源
              </Button>
              <Button
                size="small"
                icon={<HistoryOutlined />}
                onClick={onShowRevisions}
                aria-label="查看修订历史"
              >
                修订
              </Button>
            </>
          )}

          {item.status === 'needs_clarification' && (
            <Button
              size="small"
              type="primary"
              icon={<QuestionCircleOutlined />}
              onClick={handleClarifyOpen}
              aria-label="解决待澄清"
            >
              解决
            </Button>
          )}
        </div>
      )}

      {/* Edit Modal */}
      <Modal
        title="编辑结论"
        open={editOpen}
        onOk={handleEditOk}
        onCancel={() => setEditOpen(false)}
        okText="保存"
        cancelText="取消"
        confirmLoading={editMutation.isPending}
        width={600}
      >
        <Input.TextArea
          value={editContent}
          onChange={(e) => setEditContent(e.target.value)}
          autoSize={{ minRows: 3, maxRows: 10 }}
          aria-label="编辑结论内容"
        />
      </Modal>

      {/* Clarify Modal */}
      <Modal
        title="解决待澄清问题"
        open={clarifyOpen}
        onOk={handleClarifyOk}
        onCancel={() => setClarifyOpen(false)}
        okText="提交"
        cancelText="取消"
        confirmLoading={resolveMutation.isPending}
      >
        <p style={{ color: 'var(--rp-secondary)', fontSize: 13, marginBottom: 8 }}>
          {item.content}
        </p>
        <Input.TextArea
          value={clarifyText}
          onChange={(e) => setClarifyText(e.target.value)}
          placeholder="输入你的回复或澄清说明…"
          autoSize={{ minRows: 3, maxRows: 8 }}
          aria-label="澄清回复"
        />
      </Modal>
    </div>
  );
}
