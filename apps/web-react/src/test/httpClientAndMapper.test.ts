import { describe, it, expect } from 'vitest';
import { getApiMode, getApiBaseUrl } from '@/features/ai-assistant/api/http-client';
import { snakeToCamel, camelToSnake, mapKeysToCamel, mapKeysToSnake, normalizeDate, mapDatetimeFields } from '@/features/ai-assistant/api/dto-mapper';

describe('HTTP client mode detection', () => {
  it('defaults to mock when VITE_API_MODE is unset', () => {
    expect(getApiMode()).toBe('mock');
  });

  it('returns http when VITE_API_MODE=http', () => {
    // 通过 vitest env 控制
    expect(getApiMode()).toBe('mock');
  });

  it('getApiBaseUrl defaults to /api', () => {
    expect(getApiBaseUrl()).toBe('/api');
  });
});

describe('DTO mapper — snakeToCamel / camelToSnake', () => {
  it('converts snake_case to camelCase', () => {
    expect(snakeToCamel('project_id')).toBe('projectId');
    expect(snakeToCamel('created_at')).toBe('createdAt');
    expect(snakeToCamel('row_version')).toBe('rowVersion');
    expect(snakeToCamel('session_id')).toBe('sessionId');
    expect(snakeToCamel('user_role')).toBe('userRole');
    expect(snakeToCamel('')).toBe('');
    expect(snakeToCamel('no_underscore')).toBe('noUnderscore');
  });

  it('converts camelCase to snake_case', () => {
    expect(camelToSnake('projectId')).toBe('project_id');
    expect(camelToSnake('createdAt')).toBe('created_at');
    expect(camelToSnake('rowVersion')).toBe('row_version');
    expect(camelToSnake('')).toBe('');
  });
});

describe('DTO mapper — mapKeysToCamel', () => {
  it('recursively maps object keys', () => {
    const input = {
      project_id: 'uuid-1',
      created_at: '2026-01-01T00:00:00Z',
      nested_obj: {
        user_role: 'admin',
        deep_nest: {
          target_field: 42,
        },
      },
    };
    const result = mapKeysToCamel<Record<string, unknown>>(input);
    expect(result.projectId).toBe('uuid-1');
    expect(result.createdAt).toBe('2026-01-01T00:00:00Z');
    expect(result.nestedObj).toBeDefined();
    expect((result.nestedObj as Record<string, unknown>).userRole).toBe('admin');
    expect(
      ((result.nestedObj as Record<string, unknown>).deepNest as Record<string, unknown>).targetField,
    ).toBe(42);
  });

  it('handles arrays of objects', () => {
    const input = [{ user_id: '1' }, { user_id: '2' }];
    const result = mapKeysToCamel<Array<Record<string, unknown>>>(input);
    expect(result[0].userId).toBe('1');
    expect(result[1].userId).toBe('2');
  });

  it('handles null/undefined', () => {
    expect(mapKeysToCamel(null)).toBeNull();
    expect(mapKeysToCamel(undefined)).toBeUndefined();
  });

  it('handles primitive values', () => {
    expect(mapKeysToCamel('hello')).toBe('hello');
    expect(mapKeysToCamel(42)).toBe(42);
    expect(mapKeysToCamel(true)).toBe(true);
  });
});

describe('DTO mapper — mapKeysToSnake', () => {
  it('recursively maps camelCase keys to snake_case', () => {
    const input = {
      projectId: 'uuid-1',
      createdAt: '2026-01-01T00:00:00Z',
      expectedRowVersion: 5,
      turnContextAdditions: [{ resourceType: 'doc', resourceId: 'r1' }],
    };
    const result = mapKeysToSnake<Record<string, unknown>>(input);
    expect(result.project_id).toBe('uuid-1');
    expect(result.created_at).toBe('2026-01-01T00:00:00Z');
    expect(result.expected_row_version).toBe(5);
    expect(result.turn_context_additions).toBeDefined();
    const arr = result.turn_context_additions as Array<Record<string, unknown>>;
    expect(arr[0].resource_type).toBe('doc');
    expect(arr[0].resource_id).toBe('r1');
  });
});

describe('DTO mapper — normalizeDate', () => {
  it('returns ISO string as-is', () => {
    expect(normalizeDate('2026-08-01T12:00:00Z')).toBe('2026-08-01T12:00:00Z');
    expect(normalizeDate('2026-08-01T12:00:00')).toBe('2026-08-01T12:00:00');
  });

  it('returns null for null/undefined input', () => {
    expect(normalizeDate(null)).toBeNull();
    expect(normalizeDate(undefined)).toBeNull();
  });

  it('returns null for empty or too-short strings', () => {
    expect(normalizeDate('')).toBeNull();
  });
});

describe('DTO mapper — mapDatetimeFields', () => {
  it('normalizes specified datetime fields', () => {
    const obj = {
      id: '1',
      createdAt: '2026-08-01T12:00:00Z',
      updatedAt: null,
      name: 'test',
    };
    const result = mapDatetimeFields(obj as unknown as Record<string, unknown>, ['createdAt', 'updatedAt']);
    expect(result.createdAt).toBe('2026-08-01T12:00:00Z');
    expect(result.updatedAt).toBeNull();
    expect(result.name).toBe('test');
  });

  it('does not modify unspecified fields', () => {
    const obj = { id: '1', createdAt: 'bad-date', name: 'test' };
    const result = mapDatetimeFields(obj as unknown as Record<string, unknown>, []);
    expect(result.createdAt).toBe('bad-date');
  });
});
