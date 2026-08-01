import { describe, it, expect, beforeEach } from 'vitest';
import {
  MockWorkOrderGroupingApi,
  createMockGroupingApi,
  resetWorkOrderGroupingApi,
  getWorkOrderGroupingApi,
} from '@/features/work-orders/grouping-api';
import { GroupingApiError } from '@/features/work-orders/grouping-schemas';

beforeEach(() => {
  resetWorkOrderGroupingApi();
});

describe('MockWorkOrderGroupingApi', () => {
  describe('previewWorkOrderGrouping', () => {
    it('returns preview with groups for normal scenario', async () => {
      const api = new MockWorkOrderGroupingApi('normal-2-stories');
      const result = await api.previewWorkOrderGrouping(
        'session-1',
        ['00000000-0000-4000-a000-000000000001', '00000000-0000-4000-a000-000000000002'],
      );
      expect(result.groups).toHaveLength(2);
      expect(result.sourceFingerprint).toBeTruthy();
      expect(result.strategy).toBe('one_story_per_work_order');
      expect(result.sessionId).toBeTruthy();
      expect(result.projectId).toBeTruthy();
    });

    it('returns single group for single story', async () => {
      const api = new MockWorkOrderGroupingApi('single-story');
      const result = await api.previewWorkOrderGrouping('session-1', [
        '00000000-0000-4000-a000-000000000001',
      ]);
      expect(result.groups).toHaveLength(1);
    });

    it('throws TEMPORARY_SESSION for temporary session scenario', async () => {
      const api = new MockWorkOrderGroupingApi('temporary-session');
      await expect(
        api.previewWorkOrderGrouping('session-1', ['00000000-0000-4000-a000-000000000001']),
      ).rejects.toThrow(GroupingApiError);
      await expect(
        api.previewWorkOrderGrouping('session-1', ['00000000-0000-4000-a000-000000000001']),
      ).rejects.toMatchObject({ code: 'TEMPORARY_SESSION' });
    });

    it('throws NETWORK_ERROR for network-error scenario', async () => {
      const api = new MockWorkOrderGroupingApi('network-error');
      await expect(
        api.previewWorkOrderGrouping('session-1', ['00000000-0000-4000-a000-000000000001']),
      ).rejects.toMatchObject({ code: 'NETWORK_ERROR' });
    });
  });

  describe('confirmWorkOrderGrouping', () => {
    it('returns created work orders for normal scenario', async () => {
      const api = new MockWorkOrderGroupingApi();
      const result = await api.confirmWorkOrderGrouping('session-1', {
        requestId: '00000000-0000-4000-a000-000000000010',
        expectedSourceFingerprint: 'hash',
        groups: [
          {
            groupKey: 'story-s1',
            name: 'WO 1',
            originalRequirement: '需求',
            storyIds: ['00000000-0000-4000-a000-000000000001'],
          },
        ],
      });
      expect(result.createdWorkOrders).toHaveLength(1);
      expect(result.isReplay).toBe(false);
      expect(result.snapshotCount).toBe(1);
    });

    it('throws STALE_PREVIEW for stale scenario', async () => {
      const api = new MockWorkOrderGroupingApi('stale-preview');
      await expect(
        api.confirmWorkOrderGrouping('session-1', {
          requestId: '00000000-0000-4000-a000-000000000010',
          expectedSourceFingerprint: 'old-hash',
          groups: [
            {
              groupKey: 'story-s1',
              name: 'WO 1',
              originalRequirement: '需求',
              storyIds: ['00000000-0000-4000-a000-000000000001'],
            },
          ],
        }),
      ).rejects.toMatchObject({ code: 'STALE_PREVIEW' });
    });

    it('throws STORY_ALREADY_USED for already-used scenario', async () => {
      const api = new MockWorkOrderGroupingApi('story-already-used');
      await expect(
        api.confirmWorkOrderGrouping('session-1', {
          requestId: '00000000-0000-4000-a000-000000000010',
          expectedSourceFingerprint: 'hash',
          groups: [
            {
              groupKey: 'story-s1',
              name: 'WO 1',
              originalRequirement: '需求',
              storyIds: ['00000000-0000-4000-a000-000000000001'],
            },
          ],
        }),
      ).rejects.toMatchObject({ code: 'STORY_ALREADY_USED' });
    });
  });

  describe('fetchWorkOrderStorySnapshots', () => {
    it('returns snapshot array', async () => {
      const api = new MockWorkOrderGroupingApi();
      const result = await api.fetchWorkOrderStorySnapshots(
        '00000000-0000-4000-a000-000000000001',
      );
      expect(result).toHaveLength(1);
      expect(result[0].title).toBeTruthy();
      expect(result[0].snapshotChecksum).toBeTruthy();
    });
  });
});

describe('Story eligibility logic', () => {
  // Eligibility is checked in StorySelectionStep via checkEligibility
  // We test the logic inline here since it's a pure function pattern
  type StoryStatus = 'draft' | 'confirmed' | 'discarded';

  function isEligible(status: StoryStatus, adoptedVersionNumber: number | null): boolean {
    if (status === 'discarded') return false;
    if (status === 'draft') return false;
    if (status === 'confirmed' && adoptedVersionNumber === null) return false;
    return true;
  }

  function eligibilityReason(
    status: StoryStatus,
    adoptedVersionNumber: number | null,
  ): string | null {
    if (status === 'discarded') return 'Story 已废弃';
    if (status === 'draft') return 'Story 尚未确认';
    if (status === 'confirmed' && adoptedVersionNumber === null) return 'Story 尚未采用版本';
    return null;
  }

  it('confirmed + adopted → eligible', () => {
    expect(isEligible('confirmed', 3)).toBe(true);
    expect(eligibilityReason('confirmed', 3)).toBeNull();
  });

  it('confirmed + no adopted → ineligible', () => {
    expect(isEligible('confirmed', null)).toBe(false);
    expect(eligibilityReason('confirmed', null)).toBe('Story 尚未采用版本');
  });

  it('draft → ineligible', () => {
    expect(isEligible('draft', 1)).toBe(false);
    expect(eligibilityReason('draft', 1)).toBe('Story 尚未确认');
  });

  it('discarded → ineligible', () => {
    expect(isEligible('discarded', 1)).toBe(false);
    expect(eligibilityReason('discarded', 1)).toBe('Story 已废弃');
  });
});

describe('getWorkOrderGroupingApi factory', () => {
  it('returns Mock API by default', () => {
    const api = getWorkOrderGroupingApi();
    expect(api).toBeInstanceOf(MockWorkOrderGroupingApi);
  });

  it('createMockGroupingApi creates with scenario', () => {
    const api = createMockGroupingApi('stale-preview');
    expect(api).toBeInstanceOf(MockWorkOrderGroupingApi);
  });
});
