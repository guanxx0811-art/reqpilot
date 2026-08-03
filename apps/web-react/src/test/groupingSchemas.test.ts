import { describe, it, expect } from 'vitest';
import {
  storyGroupingSummarySchema,
  workOrderGroupingPreviewSchema,
  workOrderGroupingConfirmRequestSchema,
  workOrderGroupingConfirmSchema,
  workOrderStorySnapshotSchema,
  GroupingApiError,
  getGroupingErrorMessage,
} from '@/features/work-orders/grouping-schemas';

describe('Grouping Schemas', () => {
  describe('storyGroupingSummarySchema', () => {
    it('parses valid summary', () => {
      const result = storyGroupingSummarySchema.parse({
        storyId: '00000000-0000-4000-a000-000000000001',
        storyNumber: 1,
        title: '用户登录',
        status: 'confirmed',
        adoptedVersionId: '00000000-0000-4000-a000-000000000002',
        versionNumber: 3,
        containsAssumptions: false,
      });
      expect(result.storyNumber).toBe(1);
    });

    it('rejects missing fields', () => {
      expect(() =>
        storyGroupingSummarySchema.parse({}),
      ).toThrow();
    });
  });

  describe('workOrderGroupingPreviewSchema', () => {
    it('parses full preview response', () => {
      const result = workOrderGroupingPreviewSchema.parse({
        sessionId: '00000000-0000-4000-a000-000000000001',
        projectId: '00000000-0000-4000-a000-000000000002',
        selectedStoryIds: ['00000000-0000-4000-a000-000000000003'],
        strategy: 'one_story_per_work_order',
        groups: [
          {
            groupKey: 'story-xxx',
            suggestedTitle: 'WorkOrder 1',
            suggestedDescription: '描述',
            storyIds: ['00000000-0000-4000-a000-000000000003'],
            storySummaries: [
              {
                storyId: '00000000-0000-4000-a000-000000000003',
                storyNumber: 1,
                title: 'Story 1',
                status: 'confirmed',
                adoptedVersionId: '00000000-0000-4000-a000-000000000004',
                versionNumber: 1,
                containsAssumptions: false,
              },
            ],
            acceptanceCriteriaPreview: ['AC1', 'AC2'],
            assumptionsWarning: false,
            sourceVersionIds: ['00000000-0000-4000-a000-000000000004'],
          },
        ],
        warnings: [],
        sourceFingerprint: 'a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6a7b8c9d0e1f2a3b4c5d6a7b8c9d0',
        generatedAt: '2026-08-01T00:00:00Z',
      });
      expect(result.groups).toHaveLength(1);
      expect(result.sourceFingerprint).toBeTruthy();
    });

    it('rejects empty groups', () => {
      expect(() =>
        workOrderGroupingPreviewSchema.parse({
          sessionId: '00000000-0000-4000-a000-000000000001',
          projectId: '00000000-0000-4000-a000-000000000002',
          selectedStoryIds: [],
          strategy: 'one_story_per_work_order',
          groups: 'not-an-array',
          warnings: [],
          sourceFingerprint: 'hash',
          generatedAt: '2026-08-01T00:00:00Z',
        }),
      ).toThrow();
    });
  });

  describe('workOrderGroupingConfirmRequestSchema', () => {
    it('parses valid request', () => {
      const result = workOrderGroupingConfirmRequestSchema.parse({
        requestId: '00000000-0000-4000-a000-000000000001',
        expectedSourceFingerprint: 'a1b2c3d4',
        groups: [
          {
            groupKey: 'story-xxx',
            name: 'WorkOrder 1',
            originalRequirement: '需求描述',
            storyIds: ['00000000-0000-4000-a000-000000000002'],
          },
        ],
      });
      expect(result.requestId).toBe('00000000-0000-4000-a000-000000000001');
    });

    it('rejects empty groups', () => {
      expect(() =>
        workOrderGroupingConfirmRequestSchema.parse({
          requestId: '00000000-0000-4000-a000-000000000001',
          expectedSourceFingerprint: 'hash',
          groups: [],
        }),
      ).toThrow();
    });

    it('rejects empty name', () => {
      expect(() =>
        workOrderGroupingConfirmRequestSchema.parse({
          requestId: '00000000-0000-4000-a000-000000000001',
          expectedSourceFingerprint: 'hash',
          groups: [
            {
              groupKey: 'story-xxx',
              name: '',
              originalRequirement: '需求',
              storyIds: ['00000000-0000-4000-a000-000000000002'],
            },
          ],
        }),
      ).toThrow();
    });
  });

  describe('workOrderGroupingConfirmSchema', () => {
    it('parses success response', () => {
      const result = workOrderGroupingConfirmSchema.parse({
        requestId: '00000000-0000-4000-a000-000000000001',
        createdWorkOrders: [
          {
            groupKey: 'story-xxx',
            workOrderId: '00000000-0000-4000-a000-000000000002',
            name: '测试 WorkOrder',
            status: 'draft',
            storyIds: ['00000000-0000-4000-a000-000000000003'],
            storyTitles: ['用户登录'],
            storyNumbers: [1],
          },
        ],
        snapshotCount: 1,
        isReplay: false,
      });
      expect(result.isReplay).toBe(false);
      expect(result.createdWorkOrders).toHaveLength(1);
      expect(result.createdWorkOrders[0].name).toBe('测试 WorkOrder');
      expect(result.createdWorkOrders[0].status).toBe('draft');
    });

    it('handles isReplay true', () => {
      const result = workOrderGroupingConfirmSchema.parse({
        requestId: '00000000-0000-4000-a000-000000000001',
        createdWorkOrders: [],
        snapshotCount: 0,
        isReplay: true,
      });
      expect(result.isReplay).toBe(true);
    });
  });

  describe('workOrderStorySnapshotSchema', () => {
    it('parses valid snapshot', () => {
      const result = workOrderStorySnapshotSchema.parse({
        id: '00000000-0000-4000-a000-000000000001',
        workOrderId: '00000000-0000-4000-a000-000000000002',
        storyId: '00000000-0000-4000-a000-000000000003',
        storyVersionId: '00000000-0000-4000-a000-000000000004',
        storyNumber: 1,
        snapshotSchemaVersion: 1,
        title: 'Snapshot Title',
        versionNumber: 3,
        snapshotChecksum: 'abc123',
        containsAssumptions: false,
        sourceRefCount: 5,
        createdAt: '2026-08-01T00:00:00Z',
      });
      expect(result.title).toBe('Snapshot Title');
    });

    it('allows null createdAt', () => {
      const result = workOrderStorySnapshotSchema.parse({
        id: '00000000-0000-4000-a000-000000000001',
        workOrderId: '00000000-0000-4000-a000-000000000002',
        storyId: '00000000-0000-4000-a000-000000000003',
        storyVersionId: '00000000-0000-4000-a000-000000000004',
        storyNumber: 1,
        snapshotSchemaVersion: 1,
        title: 'Snapshot',
        versionNumber: 1,
        snapshotChecksum: 'abc',
        containsAssumptions: false,
        sourceRefCount: 0,
        createdAt: null,
      });
      expect(result.createdAt).toBeNull();
    });
  });
});

describe('GroupingApiError', () => {
  it('has correct name and code', () => {
    const err = new GroupingApiError('STALE_PREVIEW', 'fingerprint mismatch');
    expect(err.name).toBe('GroupingApiError');
    expect(err.code).toBe('STALE_PREVIEW');
    expect(err.message).toBe('fingerprint mismatch');
  });
});

describe('getGroupingErrorMessage', () => {
  it('returns Chinese messages for each code', () => {
    expect(getGroupingErrorMessage('TEMPORARY_SESSION')).toContain('临时');
    expect(getGroupingErrorMessage('STALE_PREVIEW')).toContain('变化');
    expect(getGroupingErrorMessage('STORY_ALREADY_USED')).toContain('已');
    expect(getGroupingErrorMessage('NETWORK_ERROR')).toContain('网络');
    expect(getGroupingErrorMessage('UNEXPECTED_ERROR')).toContain('异常');
  });
});
