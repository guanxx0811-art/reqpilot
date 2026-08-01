/** DTO 映射工具：snake_case ↔ camelCase、日期规范化 */

/** snake_case → camelCase 字符串转换 */
export function snakeToCamel(str: string): string {
  return str.replace(/_([a-z])/g, (_match, letter: string) => letter.toUpperCase());
}

/** camelCase → snake_case 字符串转换 */
export function camelToSnake(str: string): string {
  return str.replace(/[A-Z]/g, (letter) => `_${letter.toLowerCase()}`);
}

/** 递归转换对象键名从 snake_case 到 camelCase */
export function mapKeysToCamel<T = Record<string, unknown>>(
  value: unknown,
): T {
  if (value === null || value === undefined) return value as unknown as T;
  if (Array.isArray(value)) {
    return value.map((item) => mapKeysToCamel(item)) as unknown as T;
  }
  if (typeof value !== 'object' || value instanceof Date) {
    return value as unknown as T;
  }
  const result: Record<string, unknown> = {};
  for (const [key, val] of Object.entries(value as Record<string, unknown>)) {
    const camelKey = snakeToCamel(key);
    result[camelKey] = typeof val === 'object' && val !== null && !(val instanceof Date)
      ? mapKeysToCamel(val)
      : val;
  }
  return result as unknown as T;
}

/** 递归转换对象键名从 camelCase 到 snake_case */
export function mapKeysToSnake<T = Record<string, unknown>>(
  value: unknown,
): T {
  if (value === null || value === undefined) return value as unknown as T;
  if (Array.isArray(value)) {
    return value.map((item) => mapKeysToSnake(item)) as unknown as T;
  }
  if (typeof value !== 'object' || value instanceof Date) {
    return value as unknown as T;
  }
  const result: Record<string, unknown> = {};
  for (const [key, val] of Object.entries(value as Record<string, unknown>)) {
    const snakeKey = camelToSnake(key);
    result[snakeKey] = typeof val === 'object' && val !== null && !(val instanceof Date)
      ? mapKeysToSnake(val)
      : val;
  }
  return result as unknown as T;
}

/** 确保值为 ISO 8601 字符串，null/undefined 透传 */
export function normalizeDate(value: string | null | undefined): string | null {
  if (value === null || value === undefined) return null;
  // 已经是合理 ISO 字符串就直接返回
  if (typeof value === 'string' && value.length >= 10) return value;
  return null;
}

/** 批量规范化对象中指定字段的日期值 */
export function mapDatetimeFields<T extends Record<string, unknown>>(
  obj: T,
  fields: string[],
): T {
  const result = { ...obj };
  for (const field of fields) {
    if (field in result) {
      const val = result[field];
      if (typeof val === 'string' || val === null || val === undefined) {
        (result as Record<string, unknown>)[field] = normalizeDate(val as string | null | undefined);
      }
    }
  }
  return result;
}
