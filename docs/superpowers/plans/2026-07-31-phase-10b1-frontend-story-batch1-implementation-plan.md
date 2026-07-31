# Phase 10B1 Frontend Story Batch 1 Implementation Plan

**Goal:** 在 Chat-first AI 需求助手基础上，新增 User Story 工作区，支持 readiness 检查、显式生成、Story 列表/详情、版本管理、adopt/confirm/discard 和 manual edit，全部通过 Mock API 驱动。

**Architecture:** 方案 B — AI Assistant 内部双模式（对话 / User Stories），通过独立 `UserStoryAssistantApi`（12 个方法）和独立 Provider 注入 Mock adapter。

---

## Global Constraints

- 仅实现 Batch 1（generation、list、detail、version、diff、adopt、confirm、discard、manual edit）
- 不修改 BrainstormAssistantApi（22 方法）
- 不修改后端
- 不新增依赖
- 不修改 package.json / pnpm-lock.yaml
- 不使用 Redux/Zustand/新 UI library
- Mock-first — 不实现真实 HTTP adapter

---

## File Map

### New Files

```
apps/web-react/src/features/ai-assistant/
├── story-schemas.ts
├── story-labels.ts
├── api/
│   ├── story-interface.ts
│   ├── story-errors.ts
│   ├── story-mock-fixtures.ts
│   └── story-mock.ts
├── story-context.tsx
├── story-hooks.ts
└── components/
    ├── ReadinessIndicator.tsx
    ├── ReadinessIndicator.module.css
    ├── GenerationConfirmModal.tsx
    ├── StoryWorkspace.tsx
    ├── StoryWorkspace.module.css
    ├── StoryListPanel.tsx
    ├── StoryListPanel.module.css
    ├── StoryDetailPanel.tsx
    ├── StoryDetailPanel.module.css
    ├── StoryVersionTimeline.tsx
    ├── StoryVersionDiff.tsx
    ├── StoryEditDrawer.tsx
    └── StorySourceRefs.tsx

apps/web-react/src/test/
└── aiAssistantStories.test.tsx
```

### Modified Files

```
apps/web-react/src/app/providers.tsx              — inject StoryApiProvider
apps/web-react/src/features/ai-assistant/pages/AssistantPage.tsx  — add mode switch + StoryWorkspace
```

---

## Task 1: View Models, UserStoryAssistantApi, Mock, Provider

### Produces

- `story-schemas.ts` — 10 Zod schemas
- `story-labels.ts` — Chinese labels
- `api/story-errors.ts` — StoryApiError + error codes
- `api/story-interface.ts` — UserStoryAssistantApi (12 methods)
- `api/story-mock-fixtures.ts` — deterministic mock data
- `api/story-mock.ts` — MockUserStoryAssistantApi + factory
- `story-context.tsx` — StoryApiProvider + useStoryApi
- `story-hooks.ts` — TanStack Query hooks
- `aiAssistantStories.test.tsx` — Task 1 tests

### Commit

```
feat: add user story frontend contracts and mock adapter
```

---

## Task 2: Mode Switch, Readiness, Explicit Generation

### Produces

- Modify `AssistantPage.tsx` — add Segmented mode switch, StoryWorkspace
- Create `ReadinessIndicator.tsx` + `.module.css`
- Create `GenerationConfirmModal.tsx`

### Commit

```
feat: add AI assistant mode switch and story readiness
```

---

## Task 3: Story List, Detail, Source Refs

### Produces

- `StoryWorkspace.tsx` + `.module.css`
- `StoryListPanel.tsx` + `.module.css`
- `StoryDetailPanel.tsx` + `.module.css`
- `StorySourceRefs.tsx`

### Commit

```
feat: add user story list, detail and source references
```

---

## Task 4: Version History, Diff, Adopt, Confirm, Discard

### Produces

- `StoryVersionTimeline.tsx`
- `StoryVersionDiff.tsx`
- Update `StoryDetailPanel.tsx` with adopt/confirm/discard actions

### Commit

```
feat: add user story version management and lifecycle
```

---

## Task 5: Manual Edit, States, Tests, Quality Gate

### Produces

- `StoryEditDrawer.tsx`
- Test file updates
- State coverage: loading/empty/error/conflict/disabled

### Commit

```
feat: add user story manual edit and finalize batch 1 foundation
```

---

## Self-Check

- [x] 5 Tasks with clear boundaries
- [x] Each Task has file list, tests, commit message
- [x] No TBD/TODO/placeholders
- [x] Only Batch 1 scope
- [x] No backend, no real API, no new deps
