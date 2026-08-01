import { useState, useMemo } from 'react';
import { Badge, Spin } from 'antd';
import { useConclusions, useSession } from '../hooks';
import { CATEGORY_LABELS } from '../labels';
import type { ConclusionCategory, ConclusionItemView } from '../schemas';
import { ConclusionItemCard } from './ConclusionItemCard';
import { RevisionHistoryDrawer } from './RevisionHistoryDrawer';
import styles from './StructuredConclusionPanel.module.css';

interface StructuredConclusionPanelProps {
  sessionId: string;
}

export function StructuredConclusionPanel({
  sessionId,
}: StructuredConclusionPanelProps) {
  const { data: conclusions, isLoading } = useConclusions(sessionId);
  const { data: session } = useSession(sessionId);
  const isArchived = session?.status === 'archived';

  const [revisionTarget, setRevisionTarget] = useState<{
    itemId: string;
  } | null>(null);

  // Group conclusions by category
  const grouped = useMemo(() => {
    if (!conclusions) return new Map<ConclusionCategory, ConclusionItemView[]>();
    const map = new Map<ConclusionCategory, ConclusionItemView[]>();
    for (const c of conclusions) {
      const list = map.get(c.category) ?? [];
      list.push(c);
      map.set(c.category, list);
    }
    return map;
  }, [conclusions]);

  const [collapsedCategories, setCollapsedCategories] = useState<
    Set<ConclusionCategory>
  >(new Set());

  const toggleCategory = (cat: ConclusionCategory) => {
    setCollapsedCategories((prev) => {
      const next = new Set(prev);
      if (next.has(cat)) {
        next.delete(cat);
      } else {
        next.add(cat);
      }
      return next;
    });
  };

  if (isLoading) {
    return (
      <div className={styles.panel}>
        <div className={styles.header}>结构化结论</div>
        <div style={{ textAlign: 'center', padding: '32px 0' }}>
          <Spin size="small" />
        </div>
      </div>
    );
  }

  if (!conclusions || conclusions.length === 0) {
    return (
      <div className={styles.panel}>
        <div className={styles.header}>结构化结论</div>
        <div className={styles.emptyAll}>
          <p>AI 尚未生成结构化结论</p>
          <p style={{ fontSize: 12, color: 'var(--rp-secondary)' }}>
            发送消息后 AI 将自动分析并整理结论
          </p>
        </div>
      </div>
    );
  }

  const categories = Array.from(grouped.entries());

  return (
    <div className={styles.panel}>
      <div className={styles.header}>
        结构化结论
        <Badge
          count={conclusions.length}
          style={{ marginLeft: 8, backgroundColor: 'var(--rp-purple, #7f56d9)' }}
        />
      </div>
      <div className={styles.content}>
        {categories.map(([cat, items]) => (
          <div key={cat} className={styles.categoryGroup}>
            <div
              className={styles.categoryHeader}
              onClick={() => toggleCategory(cat)}
              role="button"
              tabIndex={0}
              aria-label={`${CATEGORY_LABELS[cat]}，${items.length} 条`}
              onKeyDown={(e) => {
                if (e.key === 'Enter') toggleCategory(cat);
              }}
            >
              <span>{CATEGORY_LABELS[cat]}</span>
              <Badge count={items.length} size="small" />
            </div>
            {!collapsedCategories.has(cat) && (
              <div className={styles.itemList}>
                {items.map((item) => (
                  <ConclusionItemCard
                    key={item.id}
                    item={item}
                    sessionId={sessionId}
                    isArchived={isArchived ?? false}
                    onShowRevisions={() =>
                      setRevisionTarget({ itemId: item.id })
                    }
                  />
                ))}
              </div>
            )}
          </div>
        ))}
      </div>

      {revisionTarget && (
        <RevisionHistoryDrawer
          sessionId={sessionId}
          itemId={revisionTarget.itemId}
          open={true}
          onClose={() => setRevisionTarget(null)}
        />
      )}
    </div>
  );
}
