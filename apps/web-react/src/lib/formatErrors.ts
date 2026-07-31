import type { FieldErrors } from 'react-hook-form';

export function formatValidationErrors(errors: FieldErrors): string | null {
  const messages: string[] = [];

  for (const [key, error] of Object.entries(errors)) {
    if (error?.message) {
      const labelMap: Record<string, string> = {
        name: '项目名称',
        description: '项目简介',
        goal: '项目目标',
        status: '项目状态',
      };
      const label = labelMap[key] ?? key;
      messages.push(`${label}：${String(error.message)}`);
    }
  }

  if (messages.length === 0) return null;
  return `请修正以下问题：${messages.join('；')}`;
}
