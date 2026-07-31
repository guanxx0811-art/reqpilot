import { Button, Result } from 'antd';

interface ErrorStateProps {
  title?: string;
  message?: string;
  onRetry?: () => void;
}

export function ErrorState({
  title = '加载失败',
  message = '无法获取数据，请确认 API 服务已启动',
  onRetry,
}: ErrorStateProps) {
  return (
    <Result
      status="warning"
      title={title}
      subTitle={message}
      extra={
        onRetry && (
          <Button type="primary" onClick={onRetry}>
            重试
          </Button>
        )
      }
    />
  );
}
