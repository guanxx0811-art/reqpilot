import { Result, Button, Space } from 'antd';
import { ExperimentOutlined, HomeOutlined } from '@ant-design/icons';
import { useNavigate } from 'react-router-dom';

interface MigrationPlaceholderProps {
  title: string;
  /** Whether the backend already has API support for this feature */
  hasBackendSupport?: boolean;
}

export function MigrationPlaceholder({
  title,
  hasBackendSupport = false,
}: MigrationPlaceholderProps) {
  const navigate = useNavigate();

  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        minHeight: '60vh',
      }}
    >
      <Result
        icon={<ExperimentOutlined style={{ color: 'var(--rp-brand)' }} />}
        title={title}
        subTitle={
          <div style={{ maxWidth: 480, margin: '0 auto' }}>
            <p style={{ marginBottom: 8 }}>
              该功能正在从 Streamlit 迁移至 React，当前不可用。
            </p>
            <p style={{ color: 'var(--rp-secondary)', fontSize: 13 }}>
              {hasBackendSupport
                ? '后端 API 已就绪，前端页面仍在开发中。'
                : '后端 API 与前端页面均在开发中，请继续使用 Streamlit 版本完成相关操作。'}
            </p>
          </div>
        }
        extra={
          <Space>
            <Button
              type="primary"
              icon={<HomeOutlined />}
              onClick={() => navigate('/projects')}
            >
              返回项目中心
            </Button>
          </Space>
        }
      />
    </div>
  );
}
