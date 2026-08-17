import { VALID_FINAL_TYPES } from './components/ReviewDecisionCards';

export function isDecisionComplete(d: { decision: string; registry_action: string | null; target_requirement_id: string | null; clarification_note: string; rejection_reason: string; edited_content: Record<string, unknown> | null } | undefined): boolean {
  if (!d || !d.decision) return false;
  switch (d.decision) {
    case 'confirmed':
      if (!d.registry_action) return false;
      if ((d.registry_action === 'update_existing' || d.registry_action === 'no_longer_applicable') && !d.target_requirement_id) return false;
      return true;
    case 'confirmed_after_edit': {
      const ec = d.edited_content as Record<string, string> | null;
      if (!ec || !ec.title?.trim()) return false;
      // Must have a valid final type
      const finalType = ec.requirement_type;
      if (!finalType || !(VALID_FINAL_TYPES as readonly string[]).includes(finalType)) return false;
      if (!d.registry_action) return false;
      if ((d.registry_action === 'update_existing' || d.registry_action === 'no_longer_applicable') && !d.target_requirement_id) return false;
      return true;
    }
    case 'clarification_required':
      if (!d.clarification_note?.trim()) return false;
      if (!d.registry_action) return false;
      if ((d.registry_action === 'update_existing' || d.registry_action === 'no_longer_applicable') && !d.target_requirement_id) return false;
      return true;
    case 'rejected':
      return !!(d.rejection_reason?.trim());
    default:
      return false;
  }
}

/**
 * Returns 1-based display indices of new (unsaved) decisions that are selected
 * but incomplete—e.g. "confirmed" without a registry_action.
 * Used to warn the user before saving.
 */
export function getIncompleteNewDecisionIndices(
  decisions: Record<string, { decision: string; registry_action: string | null; target_requirement_id: string | null; clarification_note: string; rejection_reason: string; edited_content: Record<string, unknown> | null }>,
  savedRequirementIds: Set<string>,
  candidateOrder: string[],
): number[] {
  const result: number[] = [];
  candidateOrder.forEach((reqId, idx) => {
    if (savedRequirementIds.has(reqId)) return; // already saved — skip
    const d = decisions[reqId];
    if (!d || !d.decision) return;              // no decision selected — skip
    if (!isDecisionComplete(d)) {
      result.push(idx + 1); // 1-based display index
    }
  });
  return result;
}

/**
 * Build a requirement_id → title lookup from AI candidate items so the
 * registration result table can render human-readable candidate titles
 * instead of internal candidate UUIDs.
 */
export function buildCandidateTitleMap(
  aiCandidates: readonly { requirement_id: string; title: string }[],
): Map<string, string> {
  return new Map(aiCandidates.map((c) => [c.requirement_id, c.title]));
}
