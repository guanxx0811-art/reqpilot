import { Divider } from 'antd';

interface PageHeaderProps {
  title: string;
  description?: string;
  extra?: React.ReactNode;
}

export function PageHeader({ title, description, extra }: PageHeaderProps) {
  return (
    <div style={{ marginBottom: 20 }}>
      <div
        style={{
          display: 'flex',
          alignItems: 'flex-start',
          justifyContent: 'space-between',
          marginBottom: 4,
        }}
      >
        <div>
          <h2
            style={{
              color: 'var(--rp-title)',
              fontWeight: 600,
              fontSize: 24,
              margin: 0,
              padding: 0,
            }}
          >
            {title}
          </h2>
          {description && (
            <p
              style={{
                color: 'var(--rp-secondary)',
                fontSize: 14,
                margin: '4px 0 0',
              }}
            >
              {description}
            </p>
          )}
        </div>
        {extra && <div>{extra}</div>}
      </div>
      <Divider style={{ margin: '16px 0 0' }} />
    </div>
  );
}
