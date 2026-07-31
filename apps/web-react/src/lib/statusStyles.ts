type StatusStyle = { bg: string; color: string; label: string };

const STATUS_STYLE_MAP: Record<string, StatusStyle> = {
  planning: { bg: '#F0F2F5', color: '#667085', label: '规划中' },
  completed: { bg: '#ECFDF3', color: '#17B26A', label: '已完成' },
  archived: { bg: '#F9FAFB', color: '#98A2B3', label: '已归档' },
  active: { bg: '#F4EBFF', color: '#7F56D9', label: '进行中' },
  running: { bg: '#F4EBFF', color: '#7F56D9', label: '运行中' },
  pending: { bg: '#FFFAEB', color: '#F79009', label: '待处理' },
  awaiting_human: { bg: '#FFFAEB', color: '#F79009', label: '待审核' },
  failed: { bg: '#FEF3F2', color: '#F04438', label: '失败' },
  draft: { bg: '#F9FAFB', color: '#98A2B3', label: '草稿' },
  parsing: { bg: '#F4EBFF', color: '#7F56D9', label: '解析中' },
  parsed: { bg: '#ECFDF3', color: '#17B26A', label: '已解析' },
  ready: { bg: '#ECFDF3', color: '#17B26A', label: '就绪' },
  indexing: { bg: '#F4EBFF', color: '#7F56D9', label: '索引中' },
  indexed: { bg: '#ECFDF3', color: '#17B26A', label: '已索引' },
  queued: { bg: '#F9FAFB', color: '#98A2B3', label: '排队中' },
  needs_clarification: { bg: '#FFFAEB', color: '#F79009', label: '待澄清' },
  confirmed: { bg: '#ECFDF3', color: '#17B26A', label: '已确认' },
  rejected: { bg: '#FEF3F2', color: '#F04438', label: '已拒绝' },
  superseded: { bg: '#F9FAFB', color: '#98A2B3', label: '已取代' },
  implemented: { bg: '#ECFDF3', color: '#17B26A', label: '已实现' },
};

const DEFAULT_STYLE: StatusStyle = { bg: '#F9FAFB', color: '#98A2B3', label: '' };

export function getStatusStyle(status: string): StatusStyle {
  return STATUS_STYLE_MAP[status] ?? { ...DEFAULT_STYLE, label: status };
}
