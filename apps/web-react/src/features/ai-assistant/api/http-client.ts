/** API 模式配置与环境切换 */

export type ApiMode = 'mock' | 'http';

/** 读取 VITE_API_MODE 环境变量，默认 mock */
export function getApiMode(): ApiMode {
  const mode = import.meta.env.VITE_API_MODE;
  if (mode === 'http') return 'http';
  return 'mock';
}

/** 读取 VITE_API_BASE_URL，默认 /api */
export function getApiBaseUrl(): string {
  return (import.meta.env.VITE_API_BASE_URL as string) ?? '/api';
}
