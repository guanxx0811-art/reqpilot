import { Tag } from 'antd';
import { getStatusStyle } from '@/lib/statusStyles';

interface StatusTagProps {
  status: string;
  labelOverride?: string;
}

export function StatusTag({ status, labelOverride }: StatusTagProps) {
  const style = getStatusStyle(status);
  const label = labelOverride ?? style.label;

  return (
    <Tag
      style={{
        backgroundColor: style.bg,
        color: style.color,
        border: 'none',
        fontWeight: 500,
        fontSize: 12,
        padding: '1px 10px',
        borderRadius: 12,
        lineHeight: '20px',
      }}
    >
      {label}
    </Tag>
  );
}
