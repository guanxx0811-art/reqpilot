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
