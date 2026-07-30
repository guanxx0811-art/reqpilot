import { useState } from 'react';
import { Modal, Input, App } from 'antd';
import { usePasteVersion } from '../hooks';

interface PasteVersionDialogProps {
  projectId: string;
  documentId: string;
  documentTitle: string;
  open: boolean;
  onClose: () => void;
}

export function PasteVersionDialog({
  projectId,
  documentId,
  documentTitle,
  open,
  onClose,
}: PasteVersionDialogProps) {
  const { message } = App.useApp();
  const pasteMutation = usePasteVersion(projectId);
  const [text, setText] = useState('');

  const handlePaste = async () => {
    const trimmed = text.trim();
    if (!trimmed) {
      message.warning('请输入文本内容');
      return;
    }

    try {
      const result = await pasteMutation.mutateAsync({ documentId, text: trimmed });
      message.success(`文本粘贴成功，版本 ${result.version_number}`);
      setText('');
      onClose();
    } catch {
      message.error('粘贴失败，请重试');
    }
  };

  return (
    <Modal
      title={`粘贴文本 — ${documentTitle}`}
      open={open}
      onCancel={() => {
        setText('');
        onClose();
      }}
      onOk={handlePaste}
      confirmLoading={pasteMutation.isPending}
      okText="提交"
      cancelText="取消"
      width={640}
      destroyOnClose
    >
      <Input.TextArea
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder="在此粘贴文档文本内容…"
        rows={12}
        style={{ marginTop: 16 }}
      />
    </Modal>
  );
}
