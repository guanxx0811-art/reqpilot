import { Button, Empty } from 'antd';
import type { ReactNode } from 'react';

interface EmptyStateProps {
  title: string;
  description?: string;
  actionLabel?: string;
  onAction?: () => void;
  children?: ReactNode;
}

export function EmptyState({
  title,
  description,
  actionLabel,
  onAction,
  children,
}: EmptyStateProps) {
  return (
    <div
      style={{
        textAlign: 'center',
        padding: '60px 20px',
        backgroundColor: 'var(--rp-secondary-purple-bg)',
        border: '1px dashed var(--rp-purple-border)',
        borderRadius: 'var(--rp-radius-card)',
        margin: '16px 0',
      }}
    >
      {children ?? (
        <Empty
          image={Empty.PRESENTED_IMAGE_SIMPLE}
          description={
            <>
              <div style={{ fontWeight: 600, fontSize: 16, color: 'var(--rp-title)', marginBottom: 8 }}>
                {title}
              </div>
              {description && (
                <div style={{ color: 'var(--rp-secondary)', fontSize: 14 }}>
                  {description}
                </div>
              )}
            </>
          }
        >
          {actionLabel && onAction && (
            <Button type="primary" onClick={onAction}>
              {actionLabel}
            </Button>
          )}
        </Empty>
      )}
    </div>
  );
}
