import { describe, it, expect, beforeEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { createTestWrapper } from './testUtils';
import { CreateFromStoriesModal } from '@/features/work-orders/components/CreateFromStoriesModal';
import { resetWorkOrderGroupingApi } from '@/features/work-orders/grouping-api';

beforeEach(() => {
  resetWorkOrderGroupingApi();
});

describe('CreateFromStoriesModal', () => {
  const wrapper = createTestWrapper();

  it('renders modal with title', () => {
    render(
      <CreateFromStoriesModal
        open={true}
        onClose={() => {}}
        sessionId="session-1"
        isTemporarySession={false}
      />,
      { wrapper },
    );
    expect(screen.getByText('从 User Story 创建 WorkOrder')).toBeDefined();
  });

  it('shows story list empty state', () => {
    render(
      <CreateFromStoriesModal
        open={true}
        onClose={() => {}}
        sessionId="session-1"
        isTemporarySession={false}
      />,
      { wrapper },
    );
    expect(screen.getByText('当前会话暂无 Story')).toBeDefined();
  });

  it('preview button is disabled when no stories selected', () => {
    render(
      <CreateFromStoriesModal
        open={true}
        onClose={() => {}}
        sessionId="session-1"
        isTemporarySession={false}
      />,
      { wrapper },
    );
    const btn = screen.getByRole('button', { name: /预览/ });
    expect(btn).toBeDisabled();
  });

  it('shows temporary session warning when isTemporarySession is true', () => {
    render(
      <CreateFromStoriesModal
        open={true}
        onClose={() => {}}
        sessionId="session-1"
        isTemporarySession={true}
      />,
      { wrapper },
    );
    // The Alert message contains this text
    const warningElement = screen.getByText(/需先转为项目会话/);
    expect(warningElement).toBeDefined();
  });

  it('calls onClose when cancel clicked', () => {
    let closed = false;
    render(
      <CreateFromStoriesModal
        open={true}
        onClose={() => {
          closed = true;
        }}
        sessionId="session-1"
        isTemporarySession={false}
      />,
      { wrapper },
    );
    // Ant Design Button with text "取 消" (space between chars from CSS)
    const cancelBtn = screen.getByRole('button', { name: /取/ });
    fireEvent.click(cancelBtn);
    expect(closed).toBe(true);
  });
});

// ── StoryListPanel WorkOrder selection button state ──

import { StoryListPanel } from '@/features/ai-assistant/components/StoryListPanel';
import type { UserStorySummaryView } from '@/features/ai-assistant/story-schemas';

function makeEligibleStory(overrides: Partial<UserStorySummaryView> = {}): UserStorySummaryView {
  return {
    id: `00000000-0000-4000-a000-${String(Math.random()).slice(2, 14)}`,
    sessionId: '00000000-0000-4000-a000-000000000099',
    storyNumber: 1,
    title: 'Test Story',
    status: 'confirmed',
    adoptedVersionNumber: 1,
    containsAssumptions: false,
    createdAt: '2026-08-02T12:00:00Z',
    updatedAt: '2026-08-02T12:00:00Z',
    ...overrides,
  };
}

describe('StoryListPanel — WorkOrder button state', () => {
  const wrapper = createTestWrapper();

  it('0 selected → button disabled', () => {
    const s1 = makeEligibleStory({ id: 's1', storyNumber: 1 });
    const s2 = makeEligibleStory({ id: 's2', storyNumber: 2 });
    const selectedIds: string[] = [];
    const handleChange = (ids: string[]) => { selectedIds.length = 0; selectedIds.push(...ids); };

    const { container } = render(
      <StoryListPanel
        stories={[s1, s2]}
        selectedStoryId={undefined}
        onSelect={() => {}}
        sessionId="sess-1"
        isTemporarySession={false}
        workOrderSelectedIds={selectedIds}
        onWorkOrderSelectionChange={handleChange}
      />,
      { wrapper },
    );

    const btn = container.querySelector('button') as HTMLButtonElement;
    expect(btn.disabled).toBe(true);
  });

  it('1 selected → button disabled', () => {
    const s1 = makeEligibleStory({ id: 's1', storyNumber: 1 });
    const s2 = makeEligibleStory({ id: 's2', storyNumber: 2 });
    const selectedIds = ['s1'];
    const handleChange = (ids: string[]) => { selectedIds.length = 0; selectedIds.push(...ids); };

    const { container } = render(
      <StoryListPanel
        stories={[s1, s2]}
        selectedStoryId={undefined}
        onSelect={() => {}}
        sessionId="sess-1"
        isTemporarySession={false}
        workOrderSelectedIds={selectedIds}
        onWorkOrderSelectionChange={handleChange}
      />,
      { wrapper },
    );

    const btn = container.querySelector('button') as HTMLButtonElement;
    expect(btn.disabled).toBe(true);
  });

  it('2 selected → button enabled', () => {
    const s1 = makeEligibleStory({ id: 's1', storyNumber: 1 });
    const s2 = makeEligibleStory({ id: 's2', storyNumber: 2 });
    const selectedIds = ['s1', 's2'];
    const handleChange = (ids: string[]) => { selectedIds.length = 0; selectedIds.push(...ids); };

    const { container } = render(
      <StoryListPanel
        stories={[s1, s2]}
        selectedStoryId={undefined}
        onSelect={() => {}}
        sessionId="sess-1"
        isTemporarySession={false}
        workOrderSelectedIds={selectedIds}
        onWorkOrderSelectionChange={handleChange}
      />,
      { wrapper },
    );

    const btn = container.querySelector('button') as HTMLButtonElement;
    expect(btn.disabled).toBe(false);
  });

  it('real click: check 2, button enables; uncheck 1, disables again', async () => {
    const s1 = makeEligibleStory({ id: 's1', storyNumber: 1, title: 'Story One' });
    const s2 = makeEligibleStory({ id: 's2', storyNumber: 2, title: 'Story Two' });

    let selectedIds: string[] = [];
    const handleChange = (ids: string[]) => { selectedIds = [...ids]; };

    const { container, rerender } = render(
      <StoryListPanel
        stories={[s1, s2]}
        selectedStoryId={undefined}
        onSelect={() => {}}
        sessionId="sess-1"
        isTemporarySession={false}
        workOrderSelectedIds={selectedIds}
        onWorkOrderSelectionChange={handleChange}
      />,
      { wrapper },
    );

    const checkboxes = container.querySelectorAll('.ant-checkbox-input');
    expect(checkboxes.length).toBeGreaterThanOrEqual(2);

    // Click first → select s1
    fireEvent.click(checkboxes[0] as HTMLElement);
    selectedIds = ['s1'];
    rerender(
      <StoryListPanel
        stories={[s1, s2]}
        selectedStoryId={undefined}
        onSelect={() => {}}
        sessionId="sess-1"
        isTemporarySession={false}
        workOrderSelectedIds={selectedIds}
        onWorkOrderSelectionChange={handleChange}
      />,
    );
    let btn = container.querySelector('button') as HTMLButtonElement;
    expect(btn.disabled).toBe(true);

    // Click second → select s2 (now 2)
    fireEvent.click(checkboxes[1] as HTMLElement);
    selectedIds = ['s1', 's2'];
    rerender(
      <StoryListPanel
        stories={[s1, s2]}
        selectedStoryId={undefined}
        onSelect={() => {}}
        sessionId="sess-1"
        isTemporarySession={false}
        workOrderSelectedIds={selectedIds}
        onWorkOrderSelectionChange={handleChange}
      />,
    );
    btn = container.querySelector('button') as HTMLButtonElement;
    expect(btn.disabled).toBe(false);

    // Uncheck → back to 1
    fireEvent.click(checkboxes[0] as HTMLElement);
    selectedIds = ['s2'];
    rerender(
      <StoryListPanel
        stories={[s1, s2]}
        selectedStoryId={undefined}
        onSelect={() => {}}
        sessionId="sess-1"
        isTemporarySession={false}
        workOrderSelectedIds={selectedIds}
        onWorkOrderSelectionChange={handleChange}
      />,
    );
    btn = container.querySelector('button') as HTMLButtonElement;
    expect(btn.disabled).toBe(true);
  });

  it('ineligible story does not affect selection count', () => {
    const s1 = makeEligibleStory({ id: 's1', storyNumber: 1 });
    const s2 = makeEligibleStory({ id: 's2', status: 'draft' as const, adoptedVersionNumber: null, storyNumber: 2 });
    const selectedIds = ['s1'];
    const handleChange = (ids: string[]) => { selectedIds.length = 0; selectedIds.push(...ids); };

    const { container } = render(
      <StoryListPanel
        stories={[s1, s2]}
        selectedStoryId={undefined}
        onSelect={() => {}}
        sessionId="sess-1"
        isTemporarySession={false}
        workOrderSelectedIds={selectedIds}
        onWorkOrderSelectionChange={handleChange}
      />,
      { wrapper },
    );

    const btn = container.querySelector('button') as HTMLButtonElement;
    expect(btn.disabled).toBe(true);
  });
});
