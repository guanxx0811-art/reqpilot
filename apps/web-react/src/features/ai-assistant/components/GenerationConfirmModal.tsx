import { useState } from 'react';
import { Modal, Checkbox } from 'antd';
import { WarningOutlined } from '@ant-design/icons';
import { useReadiness } from '../story-hooks';

interface GenerationConfirmModalProps {
  open: boolean;
  sessionId: string;
  onConfirm: () => void;
  onCancel: () => void;
  isGenerating: boolean;
}

export function GenerationConfirmModal({
  open,
  sessionId,
  onConfirm,
  onCancel,
  isGenerating,
}: GenerationConfirmModalProps) {
  const { data: readiness } = useReadiness(sessionId);
  const [acknowledged, setAcknowledged] = useState(false);

  const handleCancel = () => {
    setAcknowledged(false);
    onCancel();
  };

  const handleOk = () => {
    if (acknowledged) {
      setAcknowledged(false);
      onConfirm();
    }
  };

  return (
    <Modal
      title={
        <>
          <WarningOutlined style={{ color: '#faad14', marginRight: 8 }} />
          确认生成 User Stories
        </>
      }
      open={open}
      onOk={handleOk}
      onCancel={handleCancel}
      okText="确认生成"
      cancelText="取消"
      confirmLoading={isGenerating}
      okButtonProps={{ disabled: !acknowledged }}
    >
      <p>
        当前尚有内容未确认：
      </p>
      <ul>
        {readiness && (
          <>
            <li>AI 建议（未确认）：{readiness.aiSuggestedCount} 条</li>
            <li>待澄清问题：{readiness.clarificationCount} 条</li>
          </>
        )}
      </ul>
      <p style={{ color: 'var(--rp-secondary)', fontSize: 13 }}>
        未确认的内容将作为假设带入生成的 User Stories 中，生成的 Story
        将标记为内容包含假设。
      </p>
      <Checkbox
        checked={acknowledged}
        onChange={(e) => setAcknowledged(e.target.checked)}
      >
        我了解这些未确认内容将作为假设带入 User Stories
      </Checkbox>
    </Modal>
  );
}
