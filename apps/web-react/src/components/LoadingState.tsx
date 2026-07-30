import { Spin } from 'antd';

interface LoadingStateProps {
  tip?: string;
  fullPage?: boolean;
}

export function LoadingState({ tip = '加载中…', fullPage = false }: LoadingStateProps) {
  if (fullPage) {
    return (
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          minHeight: '60vh',
        }}
      >
        <Spin size="large" tip={tip}>
          <div style={{ padding: 50 }} />
        </Spin>
      </div>
    );
  }

  return (
    <div style={{ textAlign: 'center', padding: '40px 0' }}>
      <Spin tip={tip}>
        <div style={{ padding: 30 }} />
      </Spin>
    </div>
  );
}
