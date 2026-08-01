import { Alert, Button } from 'antd';
import { ReloadOutlined } from '@ant-design/icons';

type BannerType =
  | 'archived'
  | 'conflict'
  | 'structured-failed'
  | 'access-denied'
  | 'server-error';

interface AssistantStatusBannerProps {
  type: BannerType;
  message?: string;
  onRetry?: () => void;
  isRetrying?: boolean;
}

const BANNER_CONFIG: Record<
  BannerType,
  { message: string; alertType: 'warning' | 'error' | 'info' }
> = {
  'archived': {
    message: '此会话已归档，只读',
    alertType: 'info',
  },
  'conflict': {
    message: '数据已被其他操作修改，已刷新',
    alertType: 'warning',
  },
  'structured-failed': {
    message: '本轮结论整理失败',
    alertType: 'warning',
  },
  'access-denied': {
    message: '无权访问该项目',
    alertType: 'error',
  },
  'server-error': {
    message: '服务异常，请稍后重试',
    alertType: 'error',
  },
};

export function AssistantStatusBanner({
  type,
  message: overrideMessage,
  onRetry,
  isRetrying,
}: AssistantStatusBannerProps) {
  const config = BANNER_CONFIG[type];
  const message = overrideMessage ?? config.message;

  return (
    <Alert
      type={config.alertType}
      message={
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span>{message}</span>
          {onRetry && (
            <Button
              size="small"
              icon={<ReloadOutlined />}
              loading={isRetrying}
              onClick={onRetry}
              aria-label="重试"
            >
              重试
            </Button>
          )}
        </div>
      }
      showIcon
      banner
    />
  );
}
