import { describe, it, expect } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { AppRouter } from '@/app/router';
import { createTestWrapper } from './testUtils';

describe('Router', () => {
  it('redirects root to /projects', async () => {
    render(<AppRouter />, { wrapper: createTestWrapper({ initialRoute: '/' }) });
    await waitFor(() => {
      // The page header renders the h2 with "项目中心"
      const headings = screen.getAllByText('项目中心');
      expect(headings.length).toBeGreaterThanOrEqual(1);
    });
  });

  it('renders project center page header at /projects', async () => {
    render(<AppRouter />, { wrapper: createTestWrapper({ initialRoute: '/projects' }) });
    await waitFor(() => {
      // The page header renders an h2 with "项目中心"
      const heading = screen.getByRole('heading', { name: '项目中心' });
      expect(heading).toBeDefined();
    });
  });

  it('renders sidebar navigation', async () => {
    render(<AppRouter />, { wrapper: createTestWrapper({ initialRoute: '/projects' }) });
    await waitFor(() => {
      expect(screen.getByText('ReqPilot')).toBeDefined();
    });
  });
});
