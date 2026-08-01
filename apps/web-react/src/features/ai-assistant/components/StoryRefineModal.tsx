import { useState, useCallback, useRef } from 'react';
import { Modal, Input, Alert, Space, Typography, Tag } from 'antd';
import { v4 as uuidv4 } from 'uuid';
import { useRefineStory } from '../refinement-hooks';
import type { StoryRefineInput } from '../api/refinement-interface';
import type { StoryErrorCode } from '../story-schemas';
import { getStoryErrorMessage } from '../api/story-errors';
import { StoryApiError } from '../api/story-errors';

const { Text } = Typography;
const { TextArea } = Input;

interface StoryRefineModalProps {
  open: boolean;
  storyId: string;
  storyNumber: number;
  storyTitle: string;
  /** Modal 打开时固定的 adopted version ID */
  baseVersionId: string;
  /** Modal 打开时固定的 adopted version 号（展示用） */
  baseVersionNumber: number;
  onClose: () => void;
  /** 成功后回调，传递 response.newVersion.id */
  onSuccess: (newVersionId: string, newVersionNumber: number) => void;
}

const VALIDATION_EMPTY = '请输入优化要求';
const VALIDATION_WHITESPACE = '优化要求不能为空';

const NON_RETRYABLE_CODES: Set<StoryErrorCode> = new Set([
  'SESSION_NOT_FOUND',
  'STORY_NOT_FOUND',
  'VERSION_NOT_FOUND',
  'BASE_VERSION_INVALID',
  'STORY_DISCARDED',
]);

function isRetryable(code: StoryErrorCode): boolean {
  return !NON_RETRYABLE_CODES.has(code);
}

export function StoryRefineModal({
  open,
  storyId,
  storyNumber,
  storyTitle,
  baseVersionId,
  baseVersionNumber,
  onClose,
  onSuccess,
}: StoryRefineModalProps) {
  const [instruction, setInstruction] = useState('');
  const [validationError, setValidationError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [errorCode, setErrorCode] = useState<StoryErrorCode | null>(null);
  const submittingRef = useRef(false);

  const refineMutation = useRefineStory();

  // Reset state when modal opens/closes
  const handleAfterOpenChange = useCallback((isOpen: boolean) => {
    if (isOpen) {
      setInstruction('');
      setValidationError(null);
      setError(null);
      setErrorCode(null);
      submittingRef.current = false;
    }
  }, []);

  const handleSubmit = useCallback(async () => {
    // Validate
    const trimmed = instruction.trim();
    if (!trimmed) {
      setValidationError(VALIDATION_EMPTY);
      return;
    }
    if (instruction.trim() !== instruction && instruction.trim() === '') {
      setValidationError(VALIDATION_WHITESPACE);
      return;
    }

    // Block double submit
    if (submittingRef.current) return;
    submittingRef.current = true;
    setValidationError(null);
    setError(null);
    setErrorCode(null);

    const data: StoryRefineInput = {
      operation: 'rewrite',
      requestId: uuidv4(),
      generationIntentId: uuidv4(),
      userInstruction: trimmed,
      relatedStoryIds: [],
      baseVersionId: baseVersionId,
    };

    try {
      const result = await refineMutation.mutateAsync({ storyId, data });
      // Success
      submittingRef.current = false;
      onSuccess(result.newVersion.id, result.newVersion.versionNumber);
    } catch (e) {
      submittingRef.current = false;
      if (e instanceof StoryApiError) {
        setErrorCode(e.code);
        setError(getStoryErrorMessage(e.code));
      } else {
        setError(e instanceof Error ? e.message : '未知错误');
      }
    }
  }, [instruction, storyId, baseVersionId, refineMutation, onSuccess]);

  const handleClose = useCallback(() => {
    if (refineMutation.isPending) return; // Block close during submit
    onClose();
  }, [refineMutation.isPending, onClose]);

  const isSubmitting = refineMutation.isPending;

  return (
    <Modal
      title={
        <Space size={8}>
          <span>AI 优化</span>
          <Tag color="purple">Story #{storyNumber}</Tag>
        </Space>
      }
      open={open}
      onOk={handleSubmit}
      onCancel={handleClose}
      afterOpenChange={handleAfterOpenChange}
      okText={isSubmitting ? '提交中...' : '提交优化'}
      cancelText="取消"
      okButtonProps={{
        loading: isSubmitting,
        disabled: isSubmitting,
      }}
      cancelButtonProps={{
        disabled: isSubmitting,
      }}
      maskClosable={!isSubmitting}
      closable={!isSubmitting}
      width={540}
      destroyOnClose
    >
      <Space direction="vertical" style={{ width: '100%' }} size={12}>
        {/* Story info */}
        <div style={{ fontSize: 13 }}>
          <Text type="secondary">Story：</Text>
          <Text strong>{storyTitle}</Text>
        </div>
        <div style={{ fontSize: 13 }}>
          <Text type="secondary">基础版本：</Text>
          <Tag>v{baseVersionNumber}</Tag>
        </div>

        {/* Info alert */}
        <Alert
          type="info"
          showIcon
          message="AI 将创建新版本，不会覆盖当前版本，也不会自动采用。您可以在版本 Tab 中对比后手动采用。"
          style={{ fontSize: 12 }}
        />

        {/* Instruction input */}
        <div style={{ paddingBottom: 20 }}>
          <Text type="secondary" style={{ fontSize: 12, display: 'block', marginBottom: 4 }}>
            优化要求 <span style={{ color: '#ff4d4f' }}>*</span>
          </Text>
          <TextArea
            value={instruction}
            onChange={(e) => {
              setInstruction(e.target.value);
              if (validationError) setValidationError(null);
            }}
            placeholder="描述您希望如何优化此 Story，例如：&#10;• 补充业务规则&#10;• 调整验收标准覆盖边界情况&#10;• 改为更简练的描述"
            rows={5}
            maxLength={2000}
            showCount
            disabled={isSubmitting}
            status={validationError ? 'error' : undefined}
          />
          {validationError && (
            <Text type="danger" style={{ fontSize: 12 }}>
              {validationError}
            </Text>
          )}
        </div>

        {/* Error alert */}
        {error && (
          <Alert
            type="error"
            showIcon
            message={error}
            description={
              errorCode && !isRetryable(errorCode)
                ? '请关闭窗口后重新打开'
                : '请修改优化要求后重试'
            }
            style={{ fontSize: 12 }}
          />
        )}
      </Space>
    </Modal>
  );
}
