import { Tag, Tooltip, Empty } from 'antd';
import { FileTextOutlined, UserOutlined, RobotOutlined, FileSearchOutlined, WarningOutlined } from '@ant-design/icons';

// Static mock data — in real app would come from an API endpoint
const MOCK_SOURCE_REFS: Record<string, Array<{
  fieldName: string;
  sourceType: 'user_message' | 'project_document' | 'requirement_version' | 'ai_inference';
  displayLabel: string;
  locator: string | null;
  isInference: boolean;
  available: boolean;
}>> = {};

function getSources(storyId: string) {
  if (MOCK_SOURCE_REFS[storyId]) return MOCK_SOURCE_REFS[storyId];
  // Generate deterministic sources based on story ID
  const hash = storyId.charCodeAt(0) % 4;
  const sources = [
    {
      fieldName: 'title',
      sourceType: 'project_document' as const,
      displayLabel: hash < 2 ? '支付系统需求文档 §3.1' : '用户中心 PRD §2.3',
      locator: 'doc-ref-001',
      isInference: false,
      available: true,
    },
    {
      fieldName: 'description',
      sourceType: 'user_message' as const,
      displayLabel: '用户输入：分析退款流程',
      locator: null,
      isInference: false,
      available: true,
    },
    {
      fieldName: 'acceptanceCriteria',
      sourceType: hash % 2 === 0 ? 'ai_inference' as const : 'project_document' as const,
      displayLabel: hash % 2 === 0 ? 'AI 推断' : '需求文档 §4.2',
      locator: null,
      isInference: hash % 2 === 0,
      available: true,
    },
    {
      fieldName: 'businessRules',
      sourceType: 'project_document' as const,
      displayLabel: '支付系统需求文档 §3.2',
      locator: 'doc-pay-v2.3',
      isInference: false,
      available: hash !== 3,
    },
  ];
  MOCK_SOURCE_REFS[storyId] = sources;
  return sources;
}

function sourceIcon(type: string) {
  switch (type) {
    case 'user_message':
      return <UserOutlined />;
    case 'project_document':
      return <FileTextOutlined />;
    case 'requirement_version':
      return <FileSearchOutlined />;
    case 'ai_inference':
      return <RobotOutlined />;
    default:
      return <FileTextOutlined />;
  }
}

function sourceTypeLabel(type: string): string {
  switch (type) {
    case 'user_message':
      return '用户消息';
    case 'project_document':
      return '项目文档';
    case 'requirement_version':
      return '需求版本';
    case 'ai_inference':
      return 'AI 推断';
    default:
      return type;
  }
}

interface StorySourceRefsProps {
  storyId: string;
}

export function StorySourceRefs({ storyId }: StorySourceRefsProps) {
  // For mock, we use a deterministic generator
  const sources = getSources(storyId);

  if (sources.length === 0) {
    return <Empty description="暂无来源信息" />;
  }

  return (
    <div>
      {sources.map((src, i) => (
        <div
          key={i}
          style={{
            display: 'flex',
            alignItems: 'flex-start',
            gap: 8,
            padding: '8px 0',
            borderBottom: i < sources.length - 1 ? '1px solid var(--rp-normal-border)' : 'none',
            fontSize: 13,
            opacity: src.available ? 1 : 0.5,
          }}
        >
          <span style={{ marginTop: 2, color: 'var(--rp-secondary)' }}>
            {sourceIcon(src.sourceType)}
          </span>
          <div style={{ flex: 1, minWidth: 0 }}>
            <div style={{ fontSize: 11, color: 'var(--rp-secondary)', marginBottom: 2 }}>
              {src.fieldName}
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <span
                style={{
                  textDecoration: src.available ? 'none' : 'line-through',
                  color: src.available ? 'var(--rp-text, #333)' : 'var(--rp-secondary)',
                }}
              >
                {src.displayLabel}
              </span>
              {!src.available && (
                <Tooltip title="来源当前不可用">
                  <WarningOutlined style={{ color: '#faad14' }} />
                </Tooltip>
              )}
            </div>
            <div style={{ marginTop: 2 }}>
              <Tag style={{ fontSize: 10, lineHeight: '16px', padding: '0 4px' }}>
                {sourceTypeLabel(src.sourceType)}
              </Tag>
              {src.isInference && (
                <Tag color="purple" style={{ fontSize: 10, lineHeight: '16px', padding: '0 4px' }}>
                  AI 推断
                </Tag>
              )}
              {src.locator && (
                <span style={{ fontSize: 10, color: 'var(--rp-secondary)' }}>
                  {src.locator}
                </span>
              )}
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}
