const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? '/api';

interface RequestOptions {
  method?: string;
  body?: unknown;
  signal?: AbortSignal;
}

export class ApiError extends Error {
  constructor(
    public readonly httpStatus: number,
    message: string,
    public readonly detail?: string,
    public readonly requestId?: string,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

export class ConnectionError extends ApiError {
  constructor(message = '无法连接到 API 服务，请确认服务已启动') {
    super(0, message);
    this.name = 'ConnectionError';
  }
}

export class UnexpectedResponse extends ApiError {
  constructor(message = 'API 返回了非预期响应，请稍后重试') {
    super(0, message);
    this.name = 'UnexpectedResponse';
  }
}

const SAFE_STATUS_MESSAGES: Record<number, string> = {
  404: '未找到请求的资源',
  409: '操作冲突，请刷新后重试',
  422: '输入数据不合法',
  500: '服务内部错误，请稍后重试',
  503: '服务暂不可用，请稍后重试',
};

async function request<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, signal } = opts;

  const headers: Record<string, string> = {};
  if (body !== undefined && !(body instanceof FormData)) {
    headers['Content-Type'] = 'application/json';
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers,
      body:
        body instanceof FormData
          ? body
          : body !== undefined
            ? JSON.stringify(body)
            : undefined,
      signal,
    });
  } catch {
    throw new ConnectionError();
  }

  if (response.status === 204) {
    return undefined as T;
  }

  const contentType = response.headers.get('content-type') ?? '';
  if (!contentType.includes('application/json')) {
    throw new UnexpectedResponse();
  }

  let data: unknown;
  try {
    data = await response.json();
  } catch {
    throw new UnexpectedResponse();
  }

  if (response.status >= 200 && response.status < 300) {
    return data as T;
  }

  if (response.status >= 400) {
    const detail = typeof data === 'object' && data !== null && 'detail' in data
      ? String((data as Record<string, unknown>).detail)
      : undefined;
    const requestId = response.headers.get('X-Request-ID') ?? undefined;
    const msg = SAFE_STATUS_MESSAGES[response.status] ?? `请求失败（${response.status}）`;
    throw new ApiError(response.status, msg, detail, requestId);
  }

  throw new UnexpectedResponse();
}

export const apiClient = {
  get<T>(path: string, signal?: AbortSignal) {
    return request<T>(path, { signal });
  },
  post<T>(path: string, body?: unknown, signal?: AbortSignal) {
    return request<T>(path, { method: 'POST', body, signal });
  },
  patch<T>(path: string, body?: unknown, signal?: AbortSignal) {
    return request<T>(path, { method: 'PATCH', body, signal });
  },
  del<T>(path: string, body?: unknown, signal?: AbortSignal) {
    return request<T>(path, { method: 'DELETE', body, signal });
  },
};
