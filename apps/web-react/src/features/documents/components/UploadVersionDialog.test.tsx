import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { App } from 'antd';
import { UploadVersionDialog } from './UploadVersionDialog';

const SUPPORTED_ACCEPT = '.pdf,.docx,.pptx,.xlsx,.txt';

function renderDialog() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <App>
        <UploadVersionDialog
          projectId="p-1"
          documentId="d-1"
          documentTitle="测试文档"
          open
          onClose={() => {}}
        />
      </App>
    </QueryClientProvider>,
  );
}

describe('UploadVersionDialog 文件类型契约', () => {
  it('上传控件 accept 仅允许 PDF/DOCX/PPTX/XLSX/TXT，不包含 MD', () => {
    renderDialog();
    const input = document.querySelector('input[type="file"]') as HTMLInputElement;
    expect(input).not.toBeNull();
    const accept = input.getAttribute('accept') ?? '';
    expect(accept).toBe(SUPPORTED_ACCEPT);
    expect(accept).not.toContain('.md');
  });

  it('提示文案不包含 MD', () => {
    renderDialog();
    const hint = screen.getByText((content) => content.includes('支持 PDF'));
    expect(hint.textContent).not.toContain('MD');
  });
});
