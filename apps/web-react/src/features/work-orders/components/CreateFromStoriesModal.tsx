import { useState, useRef, useCallback, useEffect } from 'react';
import { Modal } from 'antd';
import { v4 as uuidv4 } from 'uuid';
import { useStories } from '@/features/ai-assistant/story-hooks';
import { useProjectContext } from '@/features/projects/context';
import { getWorkOrderGroupingApi, type WorkOrderGroupingApi } from '../grouping-api';
import type {
  WorkOrderGroupingPreview,
  WorkOrderGroupingConfirm,
  GroupingErrorCode,
} from '../grouping-schemas';
import { GroupingApiError } from '../grouping-schemas';
import { StorySelectionStep } from './StorySelectionStep';
import { GroupingPreviewStep } from './GroupingPreviewStep';
import { CreationResultStep } from './CreationResultStep';

type Step = 'selection' | 'preview' | 'result';

interface ErrorState {
  code: GroupingErrorCode | 'NOT_PROJECT';
  message: string;
}

interface CreateFromStoriesModalProps {
  open: boolean;
  onClose: () => void;
  sessionId: string;
  isTemporarySession: boolean;
  defaultSelectedIds?: string[];
}

export function CreateFromStoriesModal({
  open,
  onClose,
  sessionId,
  isTemporarySession,
  defaultSelectedIds,
}: CreateFromStoriesModalProps) {
  const [step, setStep] = useState<Step>('selection');
  const [selectedStoryIds, setSelectedStoryIds] = useState<string[]>([]);

  // Sync initial selection when modal opens
  useEffect(() => {
    if (open && defaultSelectedIds && defaultSelectedIds.length > 0) {
      setSelectedStoryIds(defaultSelectedIds);
    }
  }, [open, defaultSelectedIds]);
  const [previewData, setPreviewData] = useState<WorkOrderGroupingPreview | null>(null);
  const [fingerprint, setFingerprint] = useState<string>('');
  const [previewLoading, setPreviewLoading] = useState(false);
  const [requestId, setRequestId] = useState<string | null>(null);
  const [isCreating, setIsCreating] = useState(false);
  const [createResult, setCreateResult] = useState<WorkOrderGroupingConfirm | null>(null);
  const [error, setError] = useState<ErrorState | null>(null);

  const previewSeqRef = useRef(0);
  const apiRef = useRef<WorkOrderGroupingApi>(getWorkOrderGroupingApi());

  const { currentProject } = useProjectContext();
  const projectId = currentProject?.id ?? '';

  const { data: stories } = useStories(sessionId);

  // Reset all state when modal opens/closes
  const handleClose = useCallback(() => {
    setStep('selection');
    setSelectedStoryIds([]);
    setPreviewData(null);
    setFingerprint('');
    setRequestId(null);
    setIsCreating(false);
    setCreateResult(null);
    setError(null);
    onClose();
  }, [onClose]);

  // ── Handle Preview ──
  const handlePreview = useCallback(async () => {
    if (selectedStoryIds.length === 0) return;

    const seq = ++previewSeqRef.current;
    setPreviewLoading(true);
    setError(null);

    try {
      const result = await apiRef.current.previewWorkOrderGrouping(
        sessionId,
        selectedStoryIds,
      );
      if (seq !== previewSeqRef.current) return; // ignore stale response

      setPreviewData(result);
      setFingerprint(result.sourceFingerprint);
      setRequestId(null); // clear old request_id, generate new on confirm
      setStep('preview');
    } catch (e) {
      if (seq !== previewSeqRef.current) return;
      if (e instanceof GroupingApiError) {
        setError({ code: e.code, message: e.message });
        // 422 INELIGIBLE_STORIES → stay on selection, clear invalid selections
        if (e.code === 'INELIGIBLE_STORIES') {
          setStep('selection');
        }
      } else {
        setError({ code: 'UNEXPECTED_ERROR', message: String(e) });
      }
    } finally {
      if (seq === previewSeqRef.current) {
        setPreviewLoading(false);
      }
    }
  }, [sessionId, selectedStoryIds]);

  // ── Handle Confirm ──
  const handleConfirm = useCallback(async () => {
    if (!previewData || isCreating) return;

    const id = requestId ?? uuidv4();
    if (!requestId) {
      setRequestId(id);
    }

    setIsCreating(true);
    setError(null);

    try {
      const result = await apiRef.current.confirmWorkOrderGrouping(sessionId, {
        requestId: id,
        expectedSourceFingerprint: fingerprint,
        groups: previewData.groups.map((g) => ({
          groupKey: g.groupKey,
          name: g.suggestedTitle,
          originalRequirement: g.suggestedDescription,
          storyIds: g.storyIds,
        })),
      });

      setCreateResult(result);
      setStep('result');
    } catch (e) {
      if (e instanceof GroupingApiError) {
        setError({ code: e.code, message: e.message });

        // 409 stale → back to selection, re-preview required
        if (e.code === 'STALE_PREVIEW') {
          setPreviewData(null);
          setFingerprint('');
          setRequestId(null);
          setStep('selection');
        }
        // 409 story already used → back to selection
        if (e.code === 'STORY_ALREADY_USED') {
          setPreviewData(null);
          setFingerprint('');
          setRequestId(null);
          setStep('selection');
        }
        // Other errors: stay on preview with inline error
      } else {
        setError({ code: 'UNEXPECTED_ERROR', message: String(e) });
      }
    } finally {
      setIsCreating(false);
    }
  }, [previewData, isCreating, requestId, fingerprint, sessionId]);

  // ── Handle Back (preview → selection) ──
  const handleBack = useCallback(() => {
    // Keep selectedStoryIds so user doesn't have to re-select
    setStep('selection');
    setPreviewData(null);
    setFingerprint('');
    setRequestId(null);
    setError(null);
  }, []);

  // ── Handle Retry (same request_id) ──
  const handleRetry = useCallback(() => {
    setError(null);
    handleConfirm();
  }, [handleConfirm]);

  // ── Handle Story selection change → invalidate request_id ──
  const handleSelectionChange = useCallback((ids: string[]) => {
    setSelectedStoryIds(ids);
    // Story selection changed → the old request_id is no longer valid
    // (But we clear it on preview success, not here)
  }, []);

  return (
    <Modal
      title="从 User Story 创建 WorkOrder"
      open={open}
      onCancel={handleClose}
      footer={null}
      width={640}
      destroyOnClose
    >
      {step === 'selection' && (
        <StorySelectionStep
          stories={stories ?? []}
          selectedIds={selectedStoryIds}
          onSelectionChange={handleSelectionChange}
          isTemporarySession={isTemporarySession}
          onPreview={handlePreview}
          onCancel={handleClose}
          isLoading={previewLoading}
          error={error}
        />
      )}

      {step === 'preview' && previewData && (
        <GroupingPreviewStep
          previewData={previewData}
          isCreating={isCreating}
          onConfirm={handleConfirm}
          onBack={handleBack}
          error={error}
        />
      )}

      {step === 'result' && (
        <CreationResultStep
          result={createResult}
          projectId={projectId}
          onClose={handleClose}
          error={error}
          onRetry={handleRetry}
        />
      )}
    </Modal>
  );
}
