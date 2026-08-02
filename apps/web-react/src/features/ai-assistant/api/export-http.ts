/** UserStoryExportApi HTTP Adapter — 直接 fetch 处理 Blob 下载 */

import { getApiBaseUrl } from './http-client';
import type { UserStoryExportApi, ExportStoriesRequest, ExportStoriesResult } from './export-interface';

const SAFE_STATUS_MESSAGES: Record<number, string> = {
  404: '未找到请求的资源',
  409: '操作冲突，请刷新后重试',
  422: '输入数据不合法',
  500: '服务内部错误，请稍后重试',
};

export class ExportHttpError extends Error {
  constructor(
    public readonly httpStatus: number,
    message: string,
    public readonly detail?: string,
  ) {
    super(message);
    this.name = 'ExportHttpError';
  }
}

export class ExportNetworkError extends ExportHttpError {
  constructor(message = '无法连接到 API 服务，请确认服务已启动') {
    super(0, message);
    this.name = 'ExportNetworkError';
  }
}

/**
 * 解析 Content-Disposition header。
 * 优先 RFC 5987 filename*，fallback 到 filename。
 */
function parseContentDisposition(header: string | null): string | null {
  if (!header) return null;

  // 优先 filename*=UTF-8''encoded
  const starMatch = header.match(/filename\*=UTF-8''([^;]+)/i);
  if (starMatch) {
    try {
      return decodeURIComponent(starMatch[1].trim());
    } catch {
      // fall through
    }
  }

  // Fallback: filename="..."
  const fnMatch = header.match(/filename="([^"]+)"/i);
  if (fnMatch) return fnMatch[1];

  // Loose fallback: filename=...
  const looseMatch = header.match(/filename=([^;]+)/i);
  if (looseMatch) {
    const raw = looseMatch[1].trim();
    return raw.replace(/^["']|["']$/g, '');
  }

  return null;
}

async function parseErrorBody(response: Response): Promise<string | undefined> {
  try {
    const contentType = response.headers.get('content-type') ?? '';
    if (contentType.includes('application/json')) {
      const body = await response.json();
      if (body && typeof body === 'object' && 'detail' in body) {
        return String(body.detail);
      }
    }
    return undefined;
  } catch {
    return undefined;
  }
}

export class HttpUserStoryExportApi implements UserStoryExportApi {
  private basePath = '/brainstorm';

  async exportStories(
    req: ExportStoriesRequest,
    signal?: AbortSignal,
  ): Promise<ExportStoriesResult> {
    const apiBase = getApiBaseUrl();
    const path = `${apiBase}${this.basePath}/sessions/${req.sessionId}/user-stories/export`;
    const body: Record<string, unknown> = {
      format: req.format,
      scope: req.scope,
      story_ids: req.scope === 'selected' && req.storyIds ? req.storyIds : [],
    };

    let response: Response;
    try {
      response = await fetch(path, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
        signal,
      });
    } catch (e) {
      if (e instanceof DOMException && e.name === 'AbortError') {
        throw e;
      }
      throw new ExportNetworkError();
    }

    if (!response.ok) {
      const detail = await parseErrorBody(response);
      const msg = SAFE_STATUS_MESSAGES[response.status] ?? `导出失败（${response.status}）`;
      throw new ExportHttpError(response.status, msg, detail);
    }

    const blob = await response.blob();

    const contentDisposition = response.headers.get('content-disposition');
    const filename = parseContentDisposition(contentDisposition) ?? _defaultFilename(req.format);

    const mediaType =
      response.headers.get('content-type') ?? _defaultMediaType(req.format);

    return { blob, filename, mediaType };
  }
}

function _defaultFilename(format: string): string {
  const ext = _defaultExtension(format);
  return `ReqPilot_user_stories_export.${ext}`;
}

function _defaultExtension(format: string): string {
  switch (format) {
    case 'markdown':
      return 'md';
    case 'txt':
      return 'txt';
    case 'xlsx':
      return 'xlsx';
    default:
      return 'txt';
  }
}

function _defaultMediaType(format: string): string {
  switch (format) {
    case 'markdown':
      return 'text/markdown; charset=utf-8';
    case 'txt':
      return 'text/plain; charset=utf-8';
    case 'xlsx':
      return 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';
    default:
      return 'application/octet-stream';
  }
}
