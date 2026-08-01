import { useState, useCallback, useRef } from 'react';
import { Modal, Radio, Button, Space, Typography, App } from 'antd';
import { DownloadOutlined } from '@ant-design/icons';
import type { UserStorySummaryView } from '../story-schemas';
import type { ExportFormat, ExportScope } from '../api/export-interface';
import { getApiMode } from '../api/http-client';
import { HttpUserStoryExportApi, ExportHttpError } from '../api/export-http';
import { createMockUserStoryExportApi } from '../api/export-mock';
import type { UserStoryExportApi } from '../api/export-interface';
import styles from './ExportModal.module.css';

const { Text } = Typography;

const FORMAT_OPTIONS: { value: ExportFormat; label: string }[] = [
  { value: 'xlsx', label: 'XLSX' },
  { value: 'markdown', label: 'Markdown' },
  { value: 'txt', label: 'TXT' },
];

interface ExportModalProps {
  open: boolean;
  onClose: () => void;
  sessionId: string;
  selectedStory: UserStorySummaryView | undefined;
  stories: UserStorySummaryView[];
}

function isStoryExportable(story: UserStorySummaryView | undefined): {
  exportable: boolean;
  reason?: string;
} {
  if (!story) return { exportable: false, reason: '未选中 Story' };
  if (story.status === 'discarded') return { exportable: false, reason: '当前 Story 已废弃，无法导出' };
  if (story.adoptedVersionNumber === null) return { exportable: false, reason: '当前 Story 尚未采用版本，请先采用一个版本' };
  return { exportable: true };
}

function hasAdoptedStories(stories: UserStorySummaryView[]): boolean {
  return stories.some((s) => s.status !== 'discarded' && s.adoptedVersionNumber !== null);
}

function createExportApi(): UserStoryExportApi {
  if (getApiMode() === 'http') {
    return new HttpUserStoryExportApi();
  }
  return createMockUserStoryExportApi();
}

const exportApi = createExportApi();

export function ExportModal({ open, onClose, sessionId, selectedStory, stories }: ExportModalProps) {
  const { message } = App.useApp();
  const [format, setFormat] = useState<ExportFormat>('xlsx');
  const [scope, setScope] = useState<ExportScope>('selected');
  const [loading, setLoading] = useState(false);
  const [inlineError, setInlineError] = useState<string | null>(null);
  const submittingRef = useRef(false);
  const objectUrlRef = useRef<string | null>(null);

  // ── Eligibility ──
  const selectedEligibility = isStoryExportable(selectedStory);
  const anyAdopted = hasAdoptedStories(stories);

  // ── Reset on open ──
  const handleClose = useCallback(() => {
    setInlineError(null);
    setLoading(false);
    submittingRef.current = false;
    onClose();
  }, [onClose]);

  // ── Effective defaults on open ──
  const effectiveScope: ExportScope = selectedEligibility.exportable ? scope : 'all_adopted';
  const scopeResolved = open
    ? (selectedEligibility.exportable ? 'selected' : 'all_adopted') as ExportScope
    : effectiveScope;

  // ── Trigger download ──
  const triggerDownload = useCallback((blob: Blob, filename: string) => {
    // Release previous object URL
    if (objectUrlRef.current) {
      URL.revokeObjectURL(objectUrlRef.current);
    }
    const url = URL.createObjectURL(blob);
    objectUrlRef.current = url;

    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
  }, []);

  // ── Submit ──
  const handleExport = useCallback(async () => {
    if (submittingRef.current) return;
    submittingRef.current = true;
    setLoading(true);
    setInlineError(null);

    try {
      const reqScope = scopeResolved;
      const storyIds = reqScope === 'selected' && selectedStory
        ? [selectedStory.id]
        : undefined;

      const result = await exportApi.exportStories({
        sessionId,
        format,
        scope: reqScope,
        storyIds,
      });

      triggerDownload(result.blob, result.filename);
      message.success('导出成功');
      handleClose();
    } catch (e) {
      if (e instanceof ExportHttpError) {
        setInlineError(e.detail ?? e.message);
      } else if (e instanceof Error) {
        setInlineError(e.message);
      } else {
        setInlineError('导出失败，请稍后重试');
      }
    } finally {
      setLoading(false);
      submittingRef.current = false;
    }
  }, [sessionId, format, scopeResolved, selectedStory, triggerDownload, message, handleClose]);

  // ── Cleanup object URL on unmount ──
  // handled by ref being released

  return (
    <Modal
      title="导出 User Stories"
      open={open}
      onCancel={handleClose}
      width={480}
      destroyOnClose
      footer={[
        <Button key="cancel" onClick={handleClose} disabled={loading}>
          取消
        </Button>,
        <Button
          key="export"
          type="primary"
          icon={<DownloadOutlined />}
          loading={loading}
          onClick={handleExport}
          disabled={
            (scopeResolved === 'selected' && !selectedEligibility.exportable) ||
            (scopeResolved === 'all_adopted' && !anyAdopted)
          }
        >
          导出
        </Button>,
      ]}
    >
      <div className={styles.form}>
        {/* ── Scope ── */}
        <div className={styles.field}>
          <div className={styles.fieldLabel}>导出范围</div>
          <Radio.Group
            value={scopeResolved}
            onChange={(e) => {
              setScope(e.target.value);
              setInlineError(null);
            }}
          >
            <Space direction="vertical" size={4}>
              <Radio
                value="selected"
                disabled={!selectedEligibility.exportable}
              >
                <span className={styles.radioLabel}>当前 Story</span>
              </Radio>
              {!selectedEligibility.exportable && selectedEligibility.reason && (
                <Text type="secondary" className={styles.radioHint}>
                  {selectedEligibility.reason}
                </Text>
              )}
              <Radio
                value="all_adopted"
                disabled={!anyAdopted && stories.length > 0}
              >
                <span className={styles.radioLabel}>全部已采用 Story</span>
              </Radio>
              {!anyAdopted && stories.length > 0 && (
                <Text type="secondary" className={styles.radioHint}>
                  当前会话中没有已采用版本的 Story
                </Text>
              )}
            </Space>
          </Radio.Group>
        </div>

        {/* ── Format ── */}
        <div className={styles.field}>
          <div className={styles.fieldLabel}>文件格式</div>
          <Radio.Group
            value={format}
            onChange={(e) => {
              setFormat(e.target.value);
              setInlineError(null);
            }}
          >
            <Space size={12}>
              {FORMAT_OPTIONS.map((opt) => (
                <Radio key={opt.value} value={opt.value}>
                  {opt.label}
                </Radio>
              ))}
            </Space>
          </Radio.Group>
        </div>

        {/* ── Inline Error ── */}
        {inlineError && (
          <div className={styles.error}>{inlineError}</div>
        )}
      </div>
    </Modal>
  );
}
