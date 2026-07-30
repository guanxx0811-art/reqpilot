import { Result } from 'antd';
import { ExperimentOutlined } from '@ant-design/icons';

interface MigrationPlaceholderProps {
  title: string;
}

export function MigrationPlaceholder({ title }: MigrationPlaceholderProps) {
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
          <span>
            该页面正在从 Streamlit 迁移至 React，当前不可用。
            <br />
            请继续使用 Streamlit 版本完成相关操作。
          </span>
        }
      />
    </div>
  );
}
