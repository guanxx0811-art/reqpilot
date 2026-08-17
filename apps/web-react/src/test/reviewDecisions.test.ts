import { describe, it, expect } from 'vitest';
import { isDecisionComplete, getIncompleteNewDecisionIndices, buildCandidateTitleMap } from '@/features/work-orders/review-decisions';

interface Decision {
  decision: string;
  registry_action: string | null;
  target_requirement_id: string | null;
  edited_content: Record<string, unknown> | null;
  clarification_note: string;
  rejection_reason: string;
}

function makeDecision(overrides: Partial<Decision> = {}): Decision {
  return {
    decision: 'clarification_required',
    registry_action: null,
    target_requirement_id: null,
    edited_content: null,
    clarification_note: '',
    rejection_reason: '',
    ...overrides,
  };
}

describe('isDecisionComplete — clarification_required registry_action 契约', () => {
  it('待澄清有 note 但无 registry_action → 未完成', () => {
    expect(isDecisionComplete(makeDecision({ clarification_note: '需要澄清' }))).toBe(false);
  });

  it('待澄清有 note + create_new → 完成', () => {
    expect(isDecisionComplete(makeDecision({ clarification_note: '需要澄清', registry_action: 'create_new' }))).toBe(true);
  });

  it('待澄清无 note 但有 registry_action → 未完成', () => {
    expect(isDecisionComplete(makeDecision({ registry_action: 'create_new' }))).toBe(false);
  });
});

describe('getIncompleteNewDecisionIndices — clarification_required', () => {
  it('待澄清有 note 但无 registry_action → 计入未完成', () => {
    const decisions = { 'req-1': makeDecision({ clarification_note: '需要澄清' }) };
    expect(getIncompleteNewDecisionIndices(decisions, new Set(), ['req-1'])).toEqual([1]);
  });

  it('待澄清有 note + create_new → 不计入未完成', () => {
    const decisions = { 'req-1': makeDecision({ clarification_note: '需要澄清', registry_action: 'create_new' }) };
    expect(getIncompleteNewDecisionIndices(decisions, new Set(), ['req-1'])).toEqual([]);
  });
});

describe('buildCandidateTitleMap — 登记结果表 candidate title 映射', () => {
  it('按 requirement_id 映射到人类可读 title（不返回 UUID）', () => {
    const map = buildCandidateTitleMap([
      { requirement_id: 'f6d5c6ba-0aa8-40e8-820e-7b67790f02e8', title: '验收标准建议：核心需求…' },
      { requirement_id: 'e9a2f872-e4e5-4574-8e0a-bc447470bce6', title: '核心需求：系统应支持仓储入库…' },
    ]);
    expect(map.get('f6d5c6ba-0aa8-40e8-820e-7b67790f02e8')).toBe('验收标准建议：核心需求…');
    expect(map.get('e9a2f872-e4e5-4574-8e0a-bc447470bce6')).toBe('核心需求：系统应支持仓储入库…');
  });

  it('未知 requirement_id 返回 undefined（不泄漏 UUID）', () => {
    const map = buildCandidateTitleMap([
      { requirement_id: 'f6d5c6ba-0aa8-40e8-820e-7b67790f02e8', title: '验收标准建议：核心需求…' },
    ]);
    expect(map.get('unknown-id')).toBeUndefined();
  });

  it('空候选列表返回空 Map', () => {
    expect(buildCandidateTitleMap([]).size).toBe(0);
  });
});
