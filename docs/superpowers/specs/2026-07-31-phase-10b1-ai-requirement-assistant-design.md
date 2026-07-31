# ReqPilot Phase 10B 第一批 AI 需求助手与 User Story Draft 设计规格

## 1. 文档目的与状态

本文档定义 ReqPilot Phase 10B 第一批（10B1）「AI 需求助手与 User Story Draft」的完整产品与技术设计。

文档性质：正式设计规格，不实现功能、不编写 Migration、不修改 API、不开发前端。

基线：

- 主仓库：`D:/开发/reqpilot`
- Phase 10A 封板分支：`phase-10a-requirement-work-order`
- Phase 10A 封板 HEAD：`cba243a`
- Phase 10B1 工作分支：`phase-10b1-ai-requirement-assistant`
- Phase 10B1 worktree：`D:/开发/reqpilot-phase10b1`

本轮只允许修改并提交本设计文档。

---

## 2. Phase 10B 第一批目标

本批次名称：**AI 需求助手与 User Story Draft**。

### 2.1 核心流程

```text
临时探索或选择项目
→ 创建头脑风暴会话
→ 每轮通过 requirement_brainstorm Skill 对话
→ 增量沉淀结构化结论
→ 用户确认、编辑或删除结论
→ 用户显式点击生成 User Stories
→ 重新生成、AI 调整、人工编辑与版本采用
→ 中文导出 Markdown、TXT、XLSX
→ 选择一个或多个当前采用版本
→ AI 给出 WorkOrder 分组建议
→ 用户最终确认
→ 创建包含 User Story 版本快照的 WorkOrder
```

### 2.2 AI 助手定位

AI 助手是**辅助工作区**，不属于 WorkOrder 必经主流程。Phase 10A 已交付的需求工作单流程是本项目的核心业务路径，AI 助手围绕该路径提供对话式分析与辅助编辑能力。

用户不使用 AI 助手时：

- 项目中心正常工作；
- 文档管理正常工作；
- WorkOrder 正常创建和流转；
- AI Review、人工审核和需求登记不受影响。

### 2.3 范围

本批次实现：

- 临时探索与项目绑定两类会话；
- requirement_brainstorm Skill 驱动的头脑风暴对话；
- 结构化结论的增量沉淀、确认、编辑与删除；
- User Story 的显式生成、批次管理、版本管理、显式采用；
- 人工直接编辑与 AI 调整（user_story_refinement）；
- 中文导出 Markdown、TXT、XLSX；
- WorkOrder 创建与不可变 Story 版本快照；
- AI 分组建议。

### 2.4 Non-goals

本批次明确不做：

- 既存项目文档批量导入；
- 初始化需求提取；
- 初始化审核；
- 全项目自动 RAG；
- 当前需求基线自然语言问答；
- 历史需求时间线问答；
- 需求变更原因问答；
- 跨历史 Requirement 影响分析；
- Change WorkOrder；
- 第三方 Jira/Confluence 同步；
- 多人协作；
- 会话共享；
- Story Points；
- Sprint；
- 负责人；
- AI 自动推进 WorkOrder；
- 用户自由选模型；
- 多模型竞赛；
- PDF/Word 导出；
- Phase 10A 主流程重构。

---

## 3. 产品原则

### 3.1 稳定基线下的受控生成

本批次的 AI 行为遵循 **Controlled Generation with a Stable Baseline**（稳定基线下的受控生成）原则。

Skill 提供稳定基线：

- 固定任务目标；
- 固定必要分析步骤；
- 固定输入输出契约；
- 固定质量约束；
- 固定禁止行为；
- 建立稳定生成基线。

LLM 保留合理发挥空间：

- 可以合理理解用户表达；
- 可以调整追问顺序和措辞；
- 可以补充合理场景；
- 可以发现异常路径、风险和依赖；
- 可以提出拆分和改进建议；
- 不得偏离用户需求；
- 不得把推断包装成已确认事实；
- 不得绕过 Skill 自由生成正式结果。

Skill 不完全限制 LLM 自由发挥，而是在固定边界内提供受控生成能力。Skill 的边界由输入输出契约、质量约束和禁止行为清单定义，LLM 在边界内部可以灵活调整具体措辞和追问策略。

### 3.2 AI 助手不影响主流程

AI 助手只能：

- 分析；
- 讨论；
- 提问；
- 整理；
- 生成草稿；
- 给出建议；
- 创建待用户确认的候选内容。

AI 助手不得：

- 自动创建 WorkOrder；
- 自动推进 WorkOrder 阶段；
- 自动修改正在运行的 WorkOrder；
- 自动取消或作废 WorkOrder；
- 自动登记正式 Requirement；
- 修改已有 WorkOrder 快照；
- 因 AI 服务不可用而阻塞 Phase 10A 主流程。

---

## 4. 会话模型与项目绑定

### 4.1 两种会话模式

#### 临时探索（Exploratory）

- `BrainstormSession.project_id` 允许为空；
- 可以聊天；
- 可以执行头脑风暴；
- 可以生成临时 User Story；
- 不能读取项目文档；
- 不能读取正式 Requirement；
- 不能保存为项目正式资产；
- 不能创建 WorkOrder。

#### 项目模式（Project-bound）

- 会话绑定明确 `project_id`；
- 可以使用受控选择的项目上下文；
- 可以正式保存 User Story；
- 可以选择 Story 创建 WorkOrder。

### 4.2 一次性项目绑定

临时会话可以显式绑定一个项目。

绑定规则：

- 必须由用户确认；
- 绑定成功后 `project_id` 不可变；
- 不能切换到其他项目；
- 顶部项目选择器切换不能静默改变会话归属；
- 已绑定会话始终属于原项目；
- 需要其他项目时创建新会话。

### 4.3 会话生命周期

- 用户发送第一条消息后自动持久化；
- AI 自动生成会话标题（由 LLM 根据首条消息生成，用户可修改）；
- 用户可以修改标题；
- 每轮消息自动保存；
- 结构化结论自动保存；
- User Story 批次和版本自动保存；
- 创建 WorkOrder 后会话不结束；
- 一个会话可以产生多个批次和多张 WorkOrder；
- 用户可手动归档；
- 归档后只读；
- 用户可以显式恢复归档会话；
- 删除需要二次确认；
- 删除助手会话不得级联删除既有 WorkOrder 快照或正式 Requirement。

第一批不做：

- 文件夹；
- 标签；
- 多人共享；
- 批量会话管理。

### 4.4 会话标识

- 会话列表展示：会话标题、模式标识（临时/项目名）、消息数、创建时间、归档状态。
- 临时会话标记：「临时探索」。
- 项目会话标记：项目名称。

---

## 5. 双区域交互设计

### 5.1 布局

页面使用双区域布局：

**左侧：对话区**

- 自然语言对话；
- 支持 streaming；
- 用户消息气泡；
- AI 消息气泡；
- 单轮临时上下文标识；
- 生成状态（生成中/完成/失败）；
- 重试状态。

**右侧：工作区**

- 结构化结论面板；
- User Story 面板；
- 上下文选择面板；
- 来源引用展示；
- 版本和批次信息。

### 5.2 结构化结论更新规则

结构化结论不能随 token 流逐字变化。

处理流程：

```text
用户发送消息
→ requirement_brainstorm Skill 执行
→ 左侧自然语言回复流式展示
→ 后端生成完整结构化增量
→ Pydantic Schema 校验
→ 校验通过后原子更新右侧结论
```

结构化整理失败时：

- 保留自然语言回复（左侧已展示内容不撤回）；
- 保留上一版结构化结论（右侧不更新）；
- 在右侧显示「本轮结论整理失败」提示；
- 允许单独触发「重新整理」操作；
- 重新整理不重复创建用户消息；
- 重新整理不重复创建 AI 消息。

---

## 6. 结构化结论

### 6.1 结论维度

结构化结论至少覆盖以下 15 个维度：

| 维度 | 说明 |
|------|------|
| 用户角色 | 目标用户及其特征 |
| 用户目标 | 用户希望达成的目标 |
| 业务价值 | 目标达成的业务收益 |
| 使用场景 | 具体使用场景描述 |
| 范围内 | 明确在需求范围内的内容 |
| 范围外 | 明确不在需求范围内的内容 |
| 业务规则 | 必须遵守的业务规则 |
| 异常路径 | 异常和边界情况 |
| 约束 | 技术、时间、资源等约束 |
| 依赖 | 外部依赖和前置条件 |
| 风险 | 已识别的风险 |
| 假设 | AI 推断但未确认的假设 |
| 待澄清问题 | 需要用户确认的问题 |
| 讨论结论 | 对话中达成的明确结论 |
| User Story 生成准备度 | 当前结论是否足以生成 User Story（ready / partial / insufficient） |

### 6.2 结论状态

每条内容具有以下三种状态之一：

- **confirmed**（已确认）：用户已确认，AI 不得静默覆盖；
- **ai_suggested**（AI 建议）：AI 自动沉淀的初始状态；
- **needs_clarification**（待澄清）：AI 标记为需要用户澄清的内容。

### 6.3 结论规则

- AI 自动沉淀结论（状态 `ai_suggested`）；
- 用户可以确认（`ai_suggested` → `confirmed`）；
- 用户可以编辑任意状态的内容；
- 用户可以删除任意状态的内容；
- 已确认内容不能被 AI 静默覆盖；
- AI 需要修改已确认内容时，只能创建变更建议（另存为新条目，状态 `ai_suggested`，标记被替代条目）；
- 待澄清内容不能作为确定事实参与 User Story 生成；
- 待澄清内容在生成 User Story 时进入 assumptions。

### 6.4 结论持久化

- 每轮对话的结论增量作为独立修订（`StructuredConclusionRevision`）持久化；
- 当前有效结论为所有修订的合并视图；
- 人工编辑创建显式修订记录（来源为 `user_edit`）；
- 阅读结论时按维度分组展示，标注每条内容的来源和状态。

---

## 7. 软门槛生成

### 7.1 触发方式

用户显式点击「生成 User Stories」按钮，不允许每轮对话自动生成 User Story。

### 7.2 软门槛检查

点击生成时，系统检查是否存在 `ai_suggested` 或 `needs_clarification` 状态的结构化结论。

如果存在未确认内容：

- 不硬阻断；
- 展示未确认项摘要（按维度分组）；
- 用户确认后可以继续生成；
- 未确认内容必须进入 `assumptions`；
- 生成的 Story 标记「包含假设」；
- 未确认内容不得改写为确定事实写入 User Story 描述、业务规则或验收标准正文。

如果所有结论均为 `confirmed`：

- 直接进入 `user_story_generation` Skill；
- 不展示软门槛弹窗。

---

## 8. 三个固定 Skill

所有 AI 能力通过以下三个固定 Skill 暴露。Skill 统一经过 Model Gateway，禁止直接访问外部模型。

### 8.1 requirement_brainstorm

**用途**：每一轮用户输入都必须经过该 Skill。是本批次最核心的 Skill。

**输入**：

| 字段 | 类型 | 说明 |
|------|------|------|
| current_user_message | text | 当前用户消息全文 |
| conversation_history | BrainstormMessage[] | 会话历史消息 |
| current_structured_conclusions | StructuredConclusionItem[] | 当前结构化结论合并视图 |
| session_mode | enum | exploratory / project_bound |
| project_info | ProjectInfo | null | 项目基础信息（名称、描述） |
| selected_context | SessionContextSelection | 本轮实际选择的上下文 |
| skill_version | string | Skill 版本标识 |

**输出**：

| 字段 | 类型 | 说明 |
|------|------|------|
| natural_language_reply | text | 流式展示的自然语言回复 |
| needs_follow_up | bool | 是否需要追问 |
| structured_conclusion_delta | StructuredConclusionItem[] | 结构化结论增量 |
| status_change_suggestions | StatusChangeSuggestion[] | 状态变更建议 |
| source_refs | SourceRef[] | 来源引用列表 |
| assumptions | string[] | 本轮新增假设 |
| story_generation_readiness | enum | ready / partial / insufficient |
| risks | Risk[] | 新识别风险 |
| dependencies | Dependency[] | 新识别依赖 |
| audit_info | SkillRunAudit | 调用审计信息 |

不要求每轮重新输出完整结论，只输出增量（delta）。第一次对话时输出初始完整结论集。

### 8.2 user_story_generation

**用途**：首次生成整批 Story、重新生成全部、重新生成选定 Story 范围。

**输入**：

| 字段 | 类型 | 说明 |
|------|------|------|
| current_conclusions | StructuredConclusionItem[] | 当前结构化结论合并视图 |
| confirmed_items | StructuredConclusionItem[] | 已确认内容子集 |
| unconfirmed_items | StructuredConclusionItem[] | 未确认内容子集 |
| assumptions | string[] | 当前全部 assumptions |
| user_supplement | string | null | 用户补充要求 |
| selected_source_refs | SourceRef[] | 用户选择的来源引用 |
| existing_story_summaries | StorySummary[] | 现有 Story 摘要 |
| skill_version | string | Skill 版本标识 |

**输出**：

| 字段 | 类型 | 说明 |
|------|------|------|
| generation_batch | GenerationBatch | 生成批次元数据 |
| candidate_stories | UserStoryCandidate[] | 1～N 条 User Story 候选 |
| source_refs | SourceRef[] | 每条 Story 的来源引用汇总 |
| assumptions | string[] | 生成过程中使用的假设 |
| risks | Risk[] | 识别风险 |
| split_rationale | string | null | 拆分理由 |
| correlation_info | StoryCorrelation[] | Story 间关联性信息 |

每条候选 Story 包含完整业务字段（标题、角色、目标、业务价值、描述、验收标准、业务规则等）。

### 8.3 user_story_refinement

**用途**：拆分、合并、补充、改写、改变用户角色、补充异常场景、调整验收标准、自然语言修改选定 Story。

**输入**：

| 字段 | 类型 | 说明 |
|------|------|------|
| current_adopted_story | UserStoryVersion | 当前采用版本 |
| user_refinement_request | text | 用户调整要求 |
| related_stories | UserStorySummary[] | 相关 Story 摘要 |
| structured_conclusions | StructuredConclusionItem[] | 当前结论 |
| source_refs | SourceRef[] | 相关来源引用 |
| skill_version | string | Skill 版本标识 |

**输出**：

| 字段 | 类型 | 说明 |
|------|------|------|
| new_candidate_version | UserStoryVersion | 新候选版本（修改现有 Story 时） |
| new_candidate_stories | UserStoryCandidate[] | 新候选 Story（拆分/合并时） |
| change_summary | string | 变更摘要 |
| source_refs | SourceRef[] | 来源引用 |
| assumptions | string[] | 假设 |
| risks | Risk[] | 风险 |

人工直接编辑（不调用 LLM）不经过 `user_story_refinement`，直接创建人工编辑版本。

---

## 9. 项目上下文选择

### 9.1 受控上下文

项目绑定后自动带入：

- 项目名称；
- 项目描述；
- 项目基础信息。

项目资料由用户显式选择：

- 项目文档（具体文档及版本）；
- 正式 Requirement（明确版本）；
- Requirement 的明确版本。

### 9.2 上下文层级

**会话默认上下文**：

- 已选择文档；
- 已选择 Requirement；
- 项目基础信息。
- 对会话中每轮 AI 调用持续生效，除非单轮覆盖。

**单轮临时上下文**：

- 临时追加资料（仅本轮生效）；
- 临时排除资料（仅本轮生效）；
- 只影响当前轮次；
- 不修改会话默认上下文。

### 9.3 第一批限制

- 禁止自动扫描所有工作单；
- 禁止自动扫描全部项目历史；
- 全项目自动 RAG 不在第一批范围；
- 当前基线自然语言问答不在第一批范围；
- 历史影响分析不在第一批范围。

上下文选择的实现方式：用户在右侧面板勾选或搜索项目文档和 Requirement；选择结果在会话创建和消息发送时随请求提交到服务端。

---

## 10. 字段级来源追溯

### 10.1 来源类型

结构化结论和 User Story 字段支持 `source_refs`，来源类型至少包括：

| 来源类型 | 说明 | 引用内容 |
|----------|------|----------|
| user_message | 用户表达 | 消息 ID + 片段位置 |
| project_document | 项目文档 | 文档 ID + 版本 ID + 片段位置 |
| requirement_version | 正式需求 | Requirement ID + 版本 ID |
| ai_inference | AI 推断 | 标记 `ai_inference`，产生该推断的 Skill Run ID |

### 10.2 来源规则

- 用户表达关联消息 ID；
- 文档引用关联文档 ID、版本 ID 和片段位置；
- Requirement 引用关联 Requirement ID 和版本；
- AI 推断必须明确标记为 `ai_inference`；
- 一条内容允许多个来源；
- Story 继承所依据结论的来源；
- 导出时用户可选择是否包含来源引用；
- 来源当前不可访问时，历史内容仍保留；
- 不可访问来源显示「来源当前不可用」。

不要求每句聊天回复逐句引用。

---

## 11. User Story 数据结构

### 11.1 业务字段

| 字段 | 类型 | 说明 |
|------|------|------|
| story_id | UUID | 系统生成的唯一标识 |
| title | string | 用户故事标题 |
| user_role | string | 用户角色（As a...） |
| goal | string | 用户目标（I want...） |
| business_value | string | 业务价值（So that...） |
| description | string | 需求详细描述 |
| acceptance_criteria | string[] | 验收标准列表 |
| business_rules | string[] | 业务规则列表 |
| assumptions | string[] | 假设与待确认项 |
| dependencies | string[] | 依赖项 |
| risks | Risk[] | 风险列表 |
| priority | string | null | 优先级（可选） |
| status | enum | draft / confirmed / discarded |
| adopted_version | UUID | 当前采用的版本 ID |
| source_refs | SourceRef[] | 来源引用 |
| created_at | datetime | 创建时间 |
| updated_at | datetime | 更新时间 |
| generation_batch_id | UUID | 所属生成批次 |

### 11.2 标准展示

```text
As a <user_role>
I want <goal>
So that <business_value>
```

### 11.3 状态说明

- **draft**（草稿）：AI 生成或人工编辑后尚未确认；
- **confirmed**（已确认）：用户已确认，可作为创建 WorkOrder 的依据；
- **discarded**（已废弃）：用户或系统废弃。

是否已创建过 WorkOrder 不放入单一 `converted` 状态，通过 `Story` 与 `WorkOrder` 的关联记录（`UserStoryWorkOrderLink`）判断使用情况。

### 11.4 第一批不加入

- Story Points；
- Sprint；
- 负责人；
- 开发工时；
- Jira 状态；
- Epic / Feature / Theme 层级。

---

## 12. Generation Batch 和版本

### 12.1 核心实体关系

```text
GenerationBatch (1) ──── (N) UserStory (1) ──── (N) UserStoryVersion
       │                        │
       │                        └── adopted_version_id → UserStoryVersion
       └── batch_id              └── generation_batch_id
```

### 12.2 Generation Batch

生成批次记录单次 `user_story_generation` 调用的完整结果。

| 字段 | 类型 | 说明 |
|------|------|------|
| batch_id | UUID | 批次唯一标识 |
| session_id | UUID | 所属会话 |
| skill_version | string | 生成时 Skill 版本 |
| skill_run_id | UUID | 关联的 SkillRun |
| generation_type | enum | full / selected |
| story_count | int | 生成 Story 数量 |
| created_at | datetime | 创建时间 |

批次不可修改，用于审计和对比。

### 12.3 User Story Version

每条 Story 的所有版本记录在同一 `UserStory` 下。

| 字段 | 类型 | 说明 |
|------|------|------|
| version_id | UUID | 版本唯一标识 |
| story_id | UUID | 所属 Story |
| version_number | int | 版本号（自增） |
| version_source | enum | ai_first_gen / ai_regenerate / ai_refinement / manual_edit |
| generation_batch_id | UUID | null | 关联批次（AI 生成时） |
| skill_run_id | UUID | null | 关联 SkillRun |
| change_summary | string | 变更摘要 |
| origin_version_id | UUID | null | 来源版本（拆分/合并时） |

每个版本的完整业务字段快照存储在 `UserStoryVersion` 中（title、user_role、goal、business_value、description、acceptance_criteria、business_rules、assumptions、dependencies、risks、priority、source_refs）。

### 12.4 版本规则

- AI 首次生成形成版本（`version_number=1`，`version_source=ai_first_gen`）；
- AI 重新生成形成新批次（`version_source=ai_regenerate`），产生对应 Story 的新候选版本；
- AI 调整形成新候选版本（`version_source=ai_refinement`）；
- 人工编辑形成新版本（`version_source=manual_edit`）；
- 每条 Story 同一时间仅一个当前采用版本；
- AI 新版本不能自动替换当前采用版本；
- 用户点击「采用此版本」后更新 `adopted_version_id`；
- 历史版本只读；
- 可以从历史版本继续创建新版本（`origin_version_id` 指向历史版本）；
- 创建 WorkOrder 只能使用当前采用版本；
- 尚无采用版本时不能创建 WorkOrder；
- 拆分时原 Story 保留，产生 n 条新 Story（每条 `origin_version_id` 指向原 Story 的采用版本）；
- 合并时产生 1 条新 Story，原 Story（m 条）保留；
- 旧版本不复用版本号。

### 12.5 版本对比

第一批只做字段级变化（展示哪些字段在新旧版本间发生了变化），不做逐字 diff。

对比维度：title、user_role、goal、business_value、description、acceptance_criteria、business_rules、assumptions、dependencies、risks 的增删改。

---

## 13. 人工编辑与 AI 调整

### 13.1 人工直接编辑

- 用户直接修改 Story 的业务字段；
- 生成新的 `UserStoryVersion`（`version_source=manual_edit`）；
- 不调用 LLM；
- 用户可以立即采用或保留为候选；
- 不直接改写历史版本（历史版本持久化不可变）。

### 13.2 AI 调整

- 调用 `user_story_refinement` Skill；
- 创建候选版本（`version_source=ai_refinement`）；
- 保留原版本（原采用版本不受影响）；
- 用户明确选择是否采用新版本；
- 不静默覆盖。

### 13.3 重新生成全部

- 调用 `user_story_generation` Skill（`generation_type=full`）；
- 创建新 `GenerationBatch`；
- 生成新 Story + Version；
- 原批次和原 Story 保留；
- 旧 Story 的采用版本不受影响；
- 用户可以逐步决定哪些新 Story 采用、哪些保留旧版。

### 13.4 重新生成选定 Story

- 调用 `user_story_generation` Skill（`generation_type=selected`）；
- 创建对应 Story 的候选版本或替代候选 Story；
- 不影响未选 Story；
- 不影响已选 Story 的旧版本。

---

## 14. 中文导出

### 14.1 导出格式

第一批支持三种格式：

- **Markdown**（`.md`）：中文章节标题，标准 User Story 结构，列表展示验收标准和业务规则；
- **纯文本**（`.txt`）：与 Markdown 内容一致，去除 Markdown 标记，UTF-8 编码；
- **Excel**（`.xlsx`）：一条 Story 一行，数组字段使用单元格内换行。

### 14.2 导出范围

用户可选择：

- 已勾选 Story；
- 当前批次全部 Story；
- 会话全部 Story 的当前采用版本。

### 14.3 默认规则

- 只导出当前采用版本；
- 导出 `draft` 和 `confirmed` 状态；
- 不导出 `discarded` 状态；
- 不导出历史候选版本；
- 用户可选择附带追溯信息。

### 14.4 字段映射

内部字段使用英文，导出使用中文字段名：

| 内部字段 | 导出中文字段 |
|----------|-------------|
| story_id | 用户故事编号 |
| title | 用户故事标题 |
| user_role | 用户角色 |
| goal | 用户目标 |
| business_value | 业务价值 |
| description | 需求描述 |
| acceptance_criteria | 验收标准 |
| business_rules | 业务规则 |
| assumptions | 假设与待确认项 |
| dependencies | 依赖项 |
| risks | 风险 |
| priority | 优先级 |
| status | 状态 |
| version | 当前采用版本 |
| generation_batch | 生成批次 |
| source_refs | 来源引用 |
| related_work_orders | 关联工作单 |
| created_at | 创建时间 |
| updated_at | 更新时间 |

状态值也导出中文：

- `draft` → 草稿
- `confirmed` → 已确认
- `discarded` → 已废弃

### 14.5 默认文件名

```text
<会话标题>_用户故事_<YYYYMMDD-HHmm>.<ext>
```

示例：`智能订单系统需求分析_用户故事_20260815-1430.md`

### 14.6 第一批不做

- PDF 导出；
- Word 导出；
- Jira 专用格式；
- 导出模板管理；
- 中英双语切换。

---

## 15. WorkOrder 创建与快照

### 15.1 创建规则

用户可以选择一条或多条当前采用版本（`status=confirmed`）创建 WorkOrder。

必须持久化的快照数据：

| 字段 | 来源 |
|------|------|
| Story ID | `UserStory.story_id` |
| Story Version ID | `UserStoryVersion.version_id` |
| 标题 | `UserStoryVersion.title` |
| As a / I want / So that | `UserStoryVersion.user_role` / `goal` / `business_value` |
| 描述 | `UserStoryVersion.description` |
| 验收标准 | `UserStoryVersion.acceptance_criteria` |
| 业务规则 | `UserStoryVersion.business_rules` |
| assumptions | `UserStoryVersion.assumptions` |
| source_refs | `UserStoryVersion.source_refs` |
| Generation Batch ID | `UserStoryVersion.generation_batch_id` |
| 来源会话 ID | `BrainstormSession.session_id` |
| 快照创建时间 | 当前时间戳 |

### 15.2 快照不可变原则

- WorkOrder 保存不可变 Story 版本快照；
- Story 后续修改不影响既有 WorkOrder；
- WorkOrder 后续状态不影响助手会话；
- AI 助手不能自动创建 WorkOrder；
- 用户必须显式确认（弹窗展示即将创建快照的 Story 摘要）；
- 同一 Story 可以多次用于创建 WorkOrder；
- 再次使用时必须提示已经关联的 WorkOrder 列表；
- 用户二次确认后才能继续；
- 每次保存独立版本快照（快照层面不合并）。

---

## 16. AI 分组建议

### 16.1 触发

用户选择多条 Story（current adopted version）后，可以点击「分析分组」。

### 16.2 分析维度

AI 分析以下维度并输出关联性建议：

- 目标相关性：Story 是否面向相同或相近的业务目标；
- 角色相关性：Story 是否面向相同或相近的用户角色；
- 业务范围：Story 是否属于同一业务模块或流程；
- 依赖关系：Story 之间是否存在前置/后置或数据依赖。

### 16.3 建议等级

| 等级 | 说明 |
|------|------|
| 高关联 | 建议放入同一 WorkOrder |
| 部分关联 | 可以放入同一 WorkOrder，建议备注关联关系 |
| 低关联 | 不建议放入同一 WorkOrder，建议拆分 |

### 16.4 建议输出

AI 可以建议：

- 创建一张 WorkOrder（全部高关联）；
- 拆成多张 WorkOrder（按关联性分组）；
- 推荐分组组合；
- 说明理由。

### 16.5 最终决定权

- 最终决定权属于用户；
- 系统不得未经确认自动拆分；
- 系统不得未经确认自动创建多张 WorkOrder；
- 用户坚持将低关联 Story 放入一张 WorkOrder 时：二次确认后保存用户选择，不硬阻断。

---

## 17. Model Gateway 与执行控制

### 17.1 调用链

三个 Skill 统一通过现有 Model Gateway，禁止 Skill 直接访问外部模型。

```text
AI Assistant（应用层）
→ Skill（业务编排）
→ Model Gateway（统一模型访问）
→ 服务端配置的模型
→ 结构化输出校验
→ 持久化
```

关键约束：

1. 三个 Skill 不能直接调用具体模型供应商的 SDK；
2. Skill 只能调用 Model Gateway；
3. 模型名称、provider、temperature、token limit、timeout 由服务端配置；
4. 普通用户不能在第一批切换模型；
5. 模型选择不是领域模型、数据库结构或 Skill 契约的固定依赖；
6. 后续更换模型不应修改 BrainstormSession、UserStory 或 WorkOrder 快照数据结构；
7. SkillRun 必须记录实际使用的 provider、model 和参数；
8. 测试应通过 Model Gateway fake/stub，不依赖真实模型；
9. 不新增自动降级链或多模型竞赛。

当前开发环境默认模型为 `glm-5.2`（示例配置，可由服务端配置替换）。

### 17.2 模型角色分配

沿用现有 Model Gateway 的逻辑角色体系。Skill 通过角色（而非具体模型 ID）声明需求：

- `requirement_brainstorm`：`standard` 角色，Thinking 开启、`high` reasoning effort；
- `user_story_generation`：`standard` 角色，Thinking 开启、`high` reasoning effort；
- `user_story_refinement`：`standard` 角色，Thinking 开启、`high` reasoning effort。

不引入新的逻辑角色。具体模型映射由 Model Gateway 根据服务端配置决定。

### 17.3 服务端配置

以下参数由服务端配置控制，普通用户不能调整：

- 模型 ID（provider + model name）；
- 温度；
- Token 上限；
- 超时；
- Skill 版本；
- Prompt 版本。

### 17.4 超时建议

| Skill | 超时 |
|-------|------|
| requirement_brainstorm | 60 秒 |
| user_story_generation | 90 秒 |
| user_story_refinement | 90 秒 |

### 17.5 并发控制

同一会话同时只允许一个 AI 任务。新的 AI 请求在已有任务执行中时返回 409 Conflict。

### 17.6 审计记录

每次 Skill 执行记录 `SkillRun`：

| 字段 | 说明 |
|------|------|
| skill_name | Skill 名称 |
| skill_version | Skill 版本 |
| prompt_version | Prompt 版本 |
| model_provider | 模型供应商 |
| model_id | 实际使用的模型 ID |
| model_params | 模型参数（温度、token 上限、reasoning effort 等） |
| started_at | 开始时间 |
| completed_at | 结束时间 |
| latency_ms | 耗时（毫秒） |
| input_tokens | 输入 Token 数 |
| output_tokens | 输出 Token 数 |
| execution_result | success / schema_failure / timeout / error |
| error_type | 错误类型（失败时） |
| retry_count | 重试次数 |
| cancellation_status | none / requested / cancelled |

第一批不展示金额成本。

### 17.7 第一批不做

- 用户模型切换；
- 多模型竞赛；
- 自动模型降级链。

---

## 18. 失败、重试和取消

### 18.1 分层失败处理

**自然语言成功、结构化结论失败**：

- 保存对话（用户消息 + AI 回复）；
- 不更新结构化结论；
- 保留上一版结论；
- 允许单独重试结构化整理（不重复消息）。

**User Story 生成失败**：

- 不创建空批次；
- 保留已有批次；
- 不创建半成品 Story（整批原子）；
- 允许用户重试。

**Skill 完整失败**（模型超时、网络错误等）：

- 不绕过 Skill 调用普通 LLM；
- 显示明确失败信息和错误类型；
- 不影响已有数据；
- 不影响 WorkOrder 主流程（Phase 10A 主流程独立运行）。

### 18.2 自动重试策略

- 网络超时或临时服务错误：最多自动重试 1 次；
- Schema 校验失败：最多自动修复 1 次（修复 Prompt 只修复格式）；
- 第二次失败交给用户手动重试。

### 18.3 幂等保证

必须保证以下操作不产生重复数据：

- 不重复用户消息；
- 不重复 AI 消息；
- 不重复 Generation Batch；
- 不重复 Story Version（同一 version_number + story_id）；
- 不覆盖已确认结论；
- 不覆盖已采用版本。

实现方式：

- `request_id`（客户端生成）用于消息发送幂等；
- `generation_intent_id`（客户端生成）用于生成操作幂等；
- PostgreSQL 唯一约束作为最后防线。

### 18.4 取消

- 前端提供取消按钮（在 AI 任务执行中显示）；
- 后端尝试取消任务（通过 `CancellationToken` 或等价机制）；
- 无法立即中止时，迟到结果不能覆盖当前页面展示；
- 使用 `generation_intent_id` 判断结果是否仍有效：如果当前页面展示的 `generation_intent_id` 与返回结果的 `generation_intent_id` 不一致，丢弃迟到结果。

---

## 19. 数据边界

### 19.1 候选实体与引入批次

本批次需要设计的实体及职责。每项标注引入批次，不得在 10B1-A 一次创建所有表。

| 实体 | 职责 | 引入批次 | 说明 |
|------|------|---------|------|
| BrainstormSession | 会话元数据、模式、生命周期 | **10B1-A** | 核心实体，A 批必须 |
| BrainstormMessage | 消息记录（user/ai） | **10B1-A** | 与 Session 共存，A 批必须 |
| SessionContextSelection | 会话默认上下文 | **10B1-B** | 上下文选择在 B 批才需要实际使用；A 批可预留外键字段但不建独立表 |
| SkillRun | Skill 执行审计 | **10B1-A** | A 批需要记录 fake/stub Skill 的执行审计 |
| StructuredConclusionItem | 结构化结论条目（维度、内容、状态） | **10B1-B** | B 批引入，A 批不需要 |
| StructuredConclusionRevision | 结论修订记录 | **10B1-B** | B 批引入，与 ConclusionItem 共存 |
| GenerationBatch | User Story 生成批次 | **10B1-C** | C 批引入 |
| UserStory | User Story 聚合根 | **10B1-C** | C 批引入 |
| UserStoryVersion | Story 版本 | **10B1-C** | C 批引入 |
| UserStorySourceRef | Story/Conclusion 来源引用 | **10B1-C** | C 批引入 |
| UserStoryWorkOrderLink | Story 与 WorkOrder 关联 | **10B1-E** | E 批引入 |
| WorkOrderUserStorySnapshot | WorkOrder 中 Story 版本快照 | **10B1-E** | E 批引入 |
| ExportJob | 导出任务记录 | **10B1-D（可延后）** | 同步导出可不需要独立实体；如需异步导出则在 D 批引入 |
| StoryCorrelation | Story 间关联性 | 延后 | 第一批不做 |

### 19.1.1 10B1-A 最小实体集合

10B1-A 仅创建以下实体的数据库表和 Repository：

- `BrainstormSession`
- `BrainstormMessage`
- `SkillRun`

理由：

- `SessionContextSelection`：A 批会话创建时不需要上下文选择，可在 B 批消息发送时再引入；
- `StructuredConclusionItem` 及后续实体：属于 B～E 批功能，不在 A 批 Migration 中提前创建；
- A 批的目标是「会话存在、消息可存、Skill 可注册、审计可记录」，不需要后续业务实体的表结构。

如果某个实体只在后续批次使用：可以在设计中保留字段定义，但不要求在 10B1-A Migration 中提前创建，除非缺少它会阻塞当前批次的真实闭环。

### 19.2 设计原则

- 不把完整数据模型塞进一个 JSON 字段（如把结构化结论整存为单一 JSONB）；
- 可变内容具有版本或修订记录（`StructuredConclusionItem` + `StructuredConclusionRevision`、`UserStory` + `UserStoryVersion`）；
- 关联关系使用关系表（`UserStorySourceRef`、`UserStoryWorkOrderLink`）；
- PostgreSQL 是事实源；
- Qdrant 不作为第一批事实源；
- 不新增 Migration，本轮只是设计；
- 明确哪些实体第一批必须存在、哪些可以延后；
- 避免过度设计（不为「可能的需要」预留泛化字段）。

### 19.3 实体关系概览

```text
BrainstormSession (1) ──── (N) BrainstormMessage
BrainstormSession (1) ──── (1) SessionContextSelection
BrainstormSession (1) ──── (N) StructuredConclusionItem
StructuredConclusionItem (1) ──── (N) StructuredConclusionRevision
BrainstormSession (1) ──── (N) SkillRun
BrainstormSession (1) ──── (N) GenerationBatch
GenerationBatch (1) ──── (N) UserStory
UserStory (1) ──── (N) UserStoryVersion
UserStory (1) ──── (N) UserStorySourceRef
StructuredConclusionItem (1) ──── (N) UserStorySourceRef
UserStory (1) ──── (N) UserStoryWorkOrderLink
WorkOrder (1) ──── (N) WorkOrderUserStorySnapshot
WorkOrderUserStorySnapshot ──── UserStoryVersion (只读快照)
```

---

## 20. 前端信息架构

### 20.1 入口

```text
工作台
└─ AI 需求助手

项目页面
└─ 用 AI 分析需求
```

两个入口进入同一个独立页面。不把 AI 助手嵌入 WorkOrder 详情页，不把 AI 助手变成 WorkOrder 必经阶段。

### 20.2 页面结构

```text
AI 需求助手
├─ 会话列表（左侧边栏）
│   ├─ 新建会话
│   ├─ 会话项（标题、模式标识、消息数、时间）
│   ├─ 归档/恢复
│   └─ 删除
├─ 对话工作区（中间主区域）
│   ├─ 消息列表（streaming）
│   ├─ 输入框
│   ├─ 上下文标签（当前轮临时上下文）
│   └─ 重试/取消
├─ 结构化结论（右侧面板）
│   ├─ 维度分组
│   ├─ 状态标识
│   ├─ 确认/编辑/删除
│   └─ 整理失败提示
├─ 上下文选择（右侧面板）
│   ├─ 会话默认上下文
│   ├─ 单轮临时上下文
│   └─ 来源引用不可用提示
└─ User Story 工作区（底部或右侧 Tab）
    ├─ 生成按钮
    ├─ Story 列表
    ├─ 版本选择器
    ├─ 版本对比
    ├─ 采用/编辑/AI 调整
    ├─ 导出
    ├─ 分组建议
    └─ 创建 WorkOrder
```

### 20.3 需要设计的关键交互

- 会话列表（临时/项目模式标识、归档与恢复）；
- 对话 streaming（逐 token 展示、完成状态、错误状态）；
- 结构化结论面板（状态色标、确认/编辑/删除操作、变更建议提示）；
- 上下文选择器（文档搜索、Requirement 搜索、临时追加/排除）；
- 生成 Story 触发（软门槛弹窗、未确认项摘要）；
- Story 列表（标准 As a / I want / So that 展示、状态标识、包含假设标记）；
- 版本切换（下拉或列表，当前采用版本高亮）；
- 版本对比（字段级增删改）；
- 采用版本（显式按钮、确认弹窗）；
- 人工编辑表单；
- AI 调整入口；
- 导出（范围选择、格式选择、下载）；
- 分组建议（关联性热力图或列表、分组推荐、用户调整）；
- 创建 WorkOrder 确认（Story 摘要预览、重复创建提示）。

本轮设计文档不需要高保真 UI，不生成图片。

### 20.4 不得进行的改动

- 不得把完整聊天嵌入 WorkOrder 页面；
- 不得把 AI 助手变成 WorkOrder 必经阶段；
- 不得修改现有 Phase 10A 菜单语义；
- 不得移除「工作台 → 项目中心」入口。

---

## 21. 安全、权限与项目隔离

### 21.1 服务端校验

以下校验必须在服务端执行，前端不可信：

- `project_id` 必须属于当前用户有权限访问的项目；
- 临时会话（`project_id=null`）禁止访问任何项目资产；
- 项目会话只能访问绑定项目的资产；
- Context Selection 中的文档 ID 和 Requirement ID 必须属于绑定项目；
- `RequirementVersion` 必须属于绑定项目；
- 文档必须属于绑定项目；
- WorkOrder 创建的 `project_id` 必须与绑定项目一致。

### 21.2 数据隔离

- `source_refs` 不得泄露其他项目数据（服务端过滤，只返回当前项目可见的来源）；
- 导出只能包含当前用户有权限访问的内容；
- 会话删除不级联删除正式资产（WorkOrder、Requirement、ReviewRun 等独立生命周期）。

### 21.3 WorkOrder 创建安全

- 服务端不能信任前端传入的 adopted version 内容；
- 创建 WorkOrder 时从 PostgreSQL 重新读取权威 `UserStoryVersion` 数据构建快照；
- 前端传入 `story_id` 和 `version_id`，服务端从数据库加载真实数据；
- 对比前端提交的 version_id 与数据库中的 `adopted_version_id`：不一致时拒绝并提示。

### 21.4 前端上下文校验

- `returnTo` 参数和前端 project context 不能代替后端权限校验；
- 所有 API 端点独立验证 `project_id` 归属。

---

## 22. API 与事件设计

### 22.1 概念 API

以下为概念 API，不要求最终 URL 完全锁定。

#### 会话

| 方法 | 路径（概念） | 说明 |
|------|------------|------|
| POST | `/sessions` | 创建会话 |
| GET | `/sessions` | 列出会话 |
| GET | `/sessions/{id}` | 获取会话详情 |
| PATCH | `/sessions/{id}` | 更新会话（标题等） |
| POST | `/sessions/{id}/bind-project` | 绑定项目 |
| POST | `/sessions/{id}/archive` | 归档 |
| POST | `/sessions/{id}/restore` | 恢复 |
| DELETE | `/sessions/{id}` | 删除（二次确认） |
| PUT | `/sessions/{id}/default-context` | 更新默认上下文 |

#### 消息与头脑风暴

| 方法 | 路径（概念） | 说明 |
|------|------------|------|
| POST | `/sessions/{id}/messages` | 发送消息（SSE streaming） |
| POST | `/sessions/{id}/messages/{msg_id}/retry-structured` | 重新整理结构化结论 |
| POST | `/sessions/{id}/tasks/{task_id}/cancel` | 取消 AI 任务 |

#### 结构化结论

| 方法 | 路径（概念） | 说明 |
|------|------------|------|
| GET | `/sessions/{id}/conclusions` | 获取当前结论 |
| POST | `/sessions/{id}/conclusions/{item_id}/confirm` | 确认 |
| PATCH | `/sessions/{id}/conclusions/{item_id}` | 编辑 |
| DELETE | `/sessions/{id}/conclusions/{item_id}` | 删除 |

#### User Story

| 方法 | 路径（概念） | 说明 |
|------|------------|------|
| POST | `/sessions/{id}/stories/generate` | 生成 User Story |
| POST | `/sessions/{id}/stories/regenerate-batch` | 重新生成全部 |
| POST | `/sessions/{id}/stories/regenerate-selected` | 重新生成选定 |
| GET | `/sessions/{id}/stories` | 列出 Story |
| GET | `/sessions/{id}/stories/{story_id}/versions` | 获取版本列表 |
| PATCH | `/sessions/{id}/stories/{story_id}` | 人工编辑 |
| POST | `/sessions/{id}/stories/{story_id}/refine` | AI 调整 |
| POST | `/sessions/{id}/stories/{story_id}/versions/{version_id}/adopt` | 采用版本 |
| POST | `/sessions/{id}/stories/{story_id}/discard` | 废弃 |

#### 导出

| 方法 | 路径（概念） | 说明 |
|------|------------|------|
| POST | `/sessions/{id}/export/md` | 导出 Markdown |
| POST | `/sessions/{id}/export/txt` | 导出 TXT |
| POST | `/sessions/{id}/export/xlsx` | 导出 XLSX |

导出 API 支持 `story_ids[]` 参数指定导出范围，未传时默认导出会话全部 Story 当前采用版本。

#### WorkOrder

| 方法 | 路径（概念） | 说明 |
|------|------------|------|
| POST | `/sessions/{id}/stories/analyze-grouping` | AI 分析分组 |
| POST | `/sessions/{id}/work-orders` | 创建 WorkOrder |

### 22.2 必须设计的机制

**幂等**：

- `request_id`（客户端生成 UUID v4）随消息发送请求传入；
- `generation_intent_id`（客户端生成 UUID v4）随生成/调整请求传入；
- 服务端基于 `request_id` / `generation_intent_id` 去重；
- PostgreSQL 唯一约束作为最后防线。

**乐观并发**：

- 结构化结论编辑使用 `updated_at` 作为乐观锁版本；
- Story 版本采用使用 `adopted_version_id` 作为乐观锁基准。

**Streaming**：

- 消息发送使用 SSE（Server-Sent Events）；
- 事件类型：`thinking` / `reply_token` / `reply_complete` / `structured_update` / `error`；
- `reply_complete` 后发送 `structured_update` 事件（如果结构化整理成功）。

**取消**：

- 前端取消请求后，服务端设置 CancellationToken；
- 迟到结果通过 `generation_intent_id` 判断是否仍有效。

**任务状态**：

- AI 任务异步执行时返回 `task_id`；
- 前端通过 SSE 或轮询获知任务状态。

**Stale Result Rejection**：

- 每条 AI 回复关联 `generation_intent_id`；
- 前端在收到结果时比对自己的 `generation_intent_id`；
- 不匹配时丢弃结果并记录日志。

**与 Phase 10A 语义区分**：

- Phase 10A WorkOrder 使用的 `submission_id`（人工审核提交幂等）是 WorkOrder 内部机制；
- Phase 10B1 使用 `request_id`（消息幂等）和 `generation_intent_id`（生成幂等），语义独立；
- 不直接复用 Phase 10A WorkOrder `submission_id` 语义。

---

## 23. 架构选择与取舍

### 23.1 方案 A：Chat + JSON 大对象快速实现

**描述**：将结构化结论和 User Story 全部存储为 BrainstormSession 的 JSONB 字段，AI 输出直接写入 JSON，不建立独立版本实体。

**优点**：

- 实现最快，少量 API 和一张表即可；
- 前端直接消费 JSON，不需要复杂的版本管理。

**缺点**：

- JSONB 内部字段不可查询、不可索引、不可追溯；
- 版本管理依赖 JSON diff，不可靠；
- 修改历史不可审计；
- WorkOrder 快照不可靠；
- 扩展性差（添加字段需要解析整个 JSON）；
- 与现有 Phase 10A 的领域实体风格不一致；
- 导出时需解析不可靠的 JSON 结构。

**结论**：不推荐。

### 23.2 方案 B：版本化领域实体 + Skill Orchestration + Model Gateway

**描述**：为 BrainstormSession、StructuredConclusionItem、UserStory、UserStoryVersion 等建立独立的领域实体和数据库表，通过 Skill 编排 LLM 调用，复用现有 Model Gateway。

**优点**：

- 每类数据有独立的 Schema、约束和索引；
- 版本和修订历史完整可追溯；
- WorkOrder 快照可靠（从 PostgreSQL 权威数据生成）；
- 复用现有 Model Gateway、Pydantic 校验和审计机制；
- 符合项目现有架构风格（Domain Entity + Repository + ORM）；
- 便于后续扩展（项目初始化、影响分析）；
- 满足 MVP 和 YAGNI 原则，不过度设计。

**缺点**：

- 表数量较多（约 10 张新表）；
- 实现周期比方案 A 长；
- 需要更多的 Repository 和 Service 代码。

**结论**：推荐。

### 23.3 方案 C：事件驱动、多 Agent、完整 RAG 平台

**描述**：引入事件总线、多个独立 Agent（分析 Agent、生成 Agent、审查 Agent 等）、全项目 RAG 索引，构建完整的需求分析平台。

**优点**：

- 高度灵活，可支持复杂协作场景；
- 全项目知识库提供更丰富的上下文。

**缺点**：

- 远超 MVP 范围；
- 引入大量基础设施复杂度（事件总线、多 Agent 协调、RAG 管道）；
- 开发周期长，风险高；
- 大量非功能需求（Agent 间通信、一致性、错误恢复）；
- 不符合 YAGNI 原则。

**结论**：不推荐。Phase 10B 后续批次或更高版本可重新评估。

### 23.4 推荐方案

**方案 B**：版本化领域实体 + Skill Orchestration + Model Gateway。

理由：

- 足够稳定，支持追溯和审计；
- 不把全部状态塞进 JSON；
- 复用现有 Model Gateway，降低集成风险；
- 便于后续项目初始化和影响分析扩展；
- 不提前建设完整多 Agent 或 RAG 平台；
- 符合 MVP 和 YAGNI。

---

## 24. 测试策略

### 24.1 原则

定义测试策略，不编写测试。

- 直接契约测试优先；
- 关键领域状态测试；
- Skill Schema 测试；
- 幂等和迟到结果测试；
- 项目隔离测试；
- WorkOrder 快照测试；
- 前端核心交互测试；
- 最少量联合 UAT。

### 24.2 禁止

- 大量端到端测试；
- 每个文案组合测试；
- 多模型矩阵测试；
- 视觉快照泛滥；
- 无关 Phase 10A 回归重复执行。

### 24.3 建议测试分层

**单元测试**：

- Domain Entity 生命周期和状态转换；
- StructuredConclusionItem 状态变更规则（confirmed 不可被覆盖等）；
- UserStory 版本自增和 adopted_version 更新规则；
- Skill 输入输出 Schema 校验；
- 导出字段映射和状态中文化；
- WorkOrder 快照构建逻辑。

**集成测试**：

- Repository CRUD（每张新表）；
- Skill + Model Gateway（使用 FakeModelGateway）；
- 幂等（request_id、generation_intent_id 重复提交）；
- 迟到结果 rejection（generation_intent_id 不匹配）；
- 项目隔离（跨项目访问拒绝）；
- WorkOrder 快照与源数据一致性；
- 同一 Story 多次创建 WorkOrder 且快照独立。

**联合 UAT（最小范围）**：

- 创建临时会话 → 对话 → 确认结论 → 生成 Story → 导出；
- 绑定项目 → 选择上下文 → 对话 → 生成 → 创建 WorkOrder；
- 12 个核心验收标准（见下一节）。

---

## 25. 第一批正式验收边界

本批次 30 项验收标准：

1. 不使用 AI 助手时，现有项目和 WorkOrder 流程完全不受影响；
2. 所有 AI 请求必须经过对应 Skill 和 Model Gateway；
3. Skill 提供稳定基线，同时保留 LLM 合理发挥空间；
4. 已确认结论不能被 AI 静默覆盖；
5. AI 重新生成和调整不能覆盖旧 Story 版本；
6. User Story 由用户显式点击生成；
7. 存在未确认项时采用软门槛；
8. 未确认信息必须进入 assumptions；
9. 未采用版本不能创建 WorkOrder；
10. WorkOrder 保存权威 StoryVersion 快照；
11. Story 后续变化不会修改既有 WorkOrder；
12. 临时会话不能读取项目资产；
13. 临时会话不能创建正式 WorkOrder；
14. 项目绑定后不能静默切换项目；
15. 受控上下文只能读取用户选择且有权限的资料；
16. 结构化结论必须校验后原子更新；
17. streaming 失败不破坏上一版结论；
18. 自动重试不重复消息、批次或版本；
19. 同一会话同时只运行一个 AI 任务；
20. 迟到结果不能覆盖较新的任务状态；
21. 导出使用中文字段和中文状态；
22. Markdown、TXT、XLSX 都能正常导出；
23. AI 分组只提供建议；
24. 用户最终决定 WorkOrder 分组；
25. AI 服务不可用时，Phase 10A 主流程仍正常；
26. 一个会话可以持续产生多个批次和多张 WorkOrder；
27. 同一 Story 可以多次用于创建 WorkOrder，但必须二次确认；
28. 会话删除不影响既有 WorkOrder 和 Requirement；
29. 项目隔离由后端强制执行；
30. 第一批不进入任何 non-goal。

---

## 26. 实施拆分建议

### 26.0 执行规则

Phase 10B1 采用**逐批设计、逐批实现、逐批验收**。

当前下一份实施计划只允许覆盖：

> **10B1-A：领域模型、会话与 Skill 运行基础**

不得在同一实施计划中同时开发 10B1-B～F。

必须遵守：

1. 设计文档描述完整产品边界，实施计划按批次拆分；
2. 每批完成后需要独立验收（测试通过 + 停止条件满足）；
3. 后一批不得在前一批未验收时提前实现；
4. 不因为数据模型已经设计，就提前实现后续业务接口；
5. 不为后续批次提前开发完整 UI；
6. 共用基础设施只能实现当前批次真实需要的最小部分；
7. 禁止一次创建覆盖六批的超大开发任务；
8. 每批 Migration 只包含该批真实需要的表和字段。

### 26.1 10B1-A：领域模型、会话与 Skill 运行基础

**目标**：建立可供后续批次使用的基础骨架——会话存在、消息可存、Skill 可注册、审计可记录。

#### 26.1.1 10B1-A 应包含

**领域与持久化**：

- BrainstormSession 实体、ORM Model、Repository、Migration；
- BrainstormMessage 实体、ORM Model、Repository、Migration；
- SkillRun 实体、ORM Model、Repository、Migration；
- 临时模式（`project_id=null`）与项目模式（`project_id` 非空）；
- 最小项目隔离（`project_id` 服务端校验）。

**会话生命周期**：

- 创建会话（自动持久化，临时或项目模式）；
- 读取会话（单个 + 列表）；
- 修改会话标题；
- 归档会话（归档后只读）；
- 恢复会话（从归档恢复）；
- 一次性项目绑定（临时 → 项目，不可逆，需用户确认）。

**Skill 基础设施**：

- Skill 定义与注册（接口/抽象类，三个 Skill 的骨架）；
- Skill 通过 Model Gateway 调用适配接口（不包含具体 Prompt 和业务逻辑）；
- Fake/stub Skill 执行（用于验证调用链和审计记录）；
- SkillRun 基础审计写入。

**执行控制**：

- 单会话单运行任务约束（同一会话同时只允许一个 AI 任务）；
- `request_id` 基础幂等（消息发送去重）；
- `generation_intent_id` 基础幂等（生成操作去重）；
- 任务状态与迟到结果拒绝基础。

**API**：

- 会话 CRUD API（create/list/get/update/archive/restore/delete）；
- 项目绑定 API（bind-project）；
- 后续批次需要的 API 契约骨架（路由注册，返回 501 Not Implemented，明确标注属于哪一批）。

**测试**：

- Domain Entity 测试；
- Repository 测试（真实 PostgreSQL）；
- API 测试（会话 CRUD + 生命周期）；
- 项目隔离测试；
- Fake/stub Skill 执行 + SkillRun 审计写入测试；
- `request_id` / `generation_intent_id` 幂等测试。

**停止条件**：

- 会话 CRUD 完整可用；
- 临时会话和项目会话创建、绑定、归档、恢复、删除均可用；
- SkillRun 审计记录写入可验证；
- Fake/stub Skill 调用链（AI Assistant → Skill → Model Gateway stub → 审计）完整可运行；
- 单会话任务互斥（409 Conflict）可验证；
- 幂等去重可验证。

#### 26.1.2 10B1-A 不应包含

- 完整聊天 streaming UI（只需 API 级别的 SSE 骨架）；
- 真实头脑风暴业务输出（只用 fake/stub）；
- 结构化结论完整编辑流程；
- StructuredConclusionItem / StructuredConclusionRevision 表；
- SessionContextSelection 表（可在 B 批消息发送时引入）；
- User Story Generation Batch；
- User Story Version；
- 版本比较和采用；
- MD/TXT/XLSX 导出；
- AI 分组建议；
- WorkOrder Story 快照创建；
- 完整 AI 助手 React 页面（只需最小会话列表页面验证 API）；
- 真实模型联合测试；
- Phase 10B1-B～F 的业务功能。

### 26.2 10B1-B：头脑风暴消息与结构化结论

**目标**：实现 requirement_brainstorm Skill 和结构化结论管理。

**后端范围**：

- `requirement_brainstorm` Skill 实现（Prompt + 结构化输出 Schema）；
- StructuredConclusionItem、StructuredConclusionRevision 实体和 Repository；
- 消息发送 API（SSE streaming）；
- 结构化结论 API（list/confirm/edit/delete）；
- 结构化增量生成和原子更新；
- 结论状态变更规则（confirmed 不可静默覆盖等）；
- 结构化整理失败处理和单独重试。

**前端范围**：

- 对话工作区（消息列表、输入框、streaming 展示）；
- 结构化结论面板（维度分组、状态标识、操作按钮）；
- 软门槛提示；
- 整理失败提示和重试。

**直接测试**：Skill Schema 测试、结构化结论 CRUD 测试、状态变更规则测试、streaming 失败恢复测试。

**停止条件**：完整一轮对话流程（发送消息 → streaming 回复 → 结构化结论更新 → 用户确认/编辑/删除）可用。

**不包含**：上下文选择、User Story。

### 26.3 10B1-C：User Story 批次、版本与采用

**目标**：实现 User Story 的完整生命周期（生成、版本管理、采用、人工编辑、AI 调整）。

**后端范围**：

- UserStory、UserStoryVersion、GenerationBatch 实体和 Repository；
- UserStorySourceRef、UserStoryWorkOrderLink 关联实体；
- `user_story_generation` Skill 实现；
- `user_story_refinement` Skill 实现；
- User Story CRUD API；
- 版本管理 API；
- 采用版本 API；
- 人工编辑 API；
- AI 调整 API；
- 重新生成全部/选定 API。

**前端范围**：

- User Story 工作区（列表、详情面板）；
- 生成按钮和软门槛弹窗；
- Story 标准展示；
- 版本选择器和版本对比；
- 采用版本操作；
- 人工编辑表单；
- AI 调整入口；
- 重新生成操作。

**直接测试**：Skill Schema 测试、版本自增测试、采用版本更新测试、重新生成不覆盖旧版本测试、人工编辑创建版本测试。

**停止条件**：完整的 Story 生成 → 版本管理 → 采用 → 编辑 → AI 调整闭环可用。

**不包含**：导出、WorkOrder 创建。

### 26.4 10B1-D：中文导出

**目标**：实现三种格式的中文导出。

**后端范围**：

- Markdown 导出服务；
- TXT 导出服务；
- XLSX 导出服务；
- 字段映射和中文化；
- 导出 API（md/txt/xlsx）。

**前端范围**：

- 导出触发按钮；
- 导出范围选择（勾选/当前批次/全部）；
- 来源引用附带选项；
- 文件下载。

**直接测试**：字段映射测试、状态中文化测试、XLSX 单元格换行测试、导出范围过滤测试。

**停止条件**：三种格式导出文件内容正确、编码正确、可在本地打开。

**不包含**：导出模板管理、PDF/Word 导出。

### 26.5 10B1-E：WorkOrder 分组建议与快照创建

**目标**：实现 AI 分组建议和 WorkOrder 创建。

**后端范围**：

- WorkOrderUserStorySnapshot 实体和持久化；
- AI 分组分析（不创建新 Skill，作为 `user_story_generation` 的扩展或独立分析逻辑）；
- WorkOrder 创建 API（从 session 创建，构建 Story 快照）；
- 二次确认逻辑（同一 Story 重复使用时提示已有 WorkOrder）；
- WorkOrder 快照不可变校验。

**前端范围**：

- 分组建议展示（关联性分析结果、推荐分组）；
- 用户调整分组；
- 创建 WorkOrder 确认弹窗（Story 摘要预览）；
- 重复创建提示和二次确认。

**直接测试**：快照构建测试、分组建议输出 Schema 测试、重复创建阻止测试、快照与源数据一致性测试。

**停止条件**：从 Story 到 WorkOrder 的创建链路完整可用。

**不包含**：WorkOrder 页面修改、WorkOrder 后续流程。

### 26.6 10B1-F：React AI 助手体验与联合 UAT

**目标**：实现前端完整体验，执行联合 UAT。

**前端范围**：

- 完整页面布局（双区域）；
- 会话列表完整交互；
- 对话 streaming 完整体验；
- 上下文选择面板；
- 结构化结论完整交互；
- User Story 工作区完整交互；
- 导出交互；
- 分组建议交互；
- 创建 WorkOrder 交互；
- 错误状态、空状态、加载状态；
- 取消操作。

**后端范围**：

- 上下文选择 API（文档/Requirement 搜索）；
- 单轮临时上下文支持；
- SessionContextSelection 的 CRUD；
- 项目隔离最后收口。

**直接测试**：

- 13 项关键验收标准的人工 UAT（验收标准 1～15 中除第 25 项外的用户可见项）；
- 第 25 项（AI 服务不可用时主流程正常）通过模拟测试验证。

**停止条件**：浏览器 UAT 通过，所有验收标准可逐项确认。

**不包含**：性能优化、视觉精调、Phase 10A 回归重跑。

---

## 27. 文档自检

### 27.1 TBD / TODO / 占位符检查

本文档不含 TBD、TODO 或未填充占位符。所有设计决策已明确。

### 27.2 术语统一检查

全文使用统一术语：

- AI 需求助手（AI 助手为简称）；
- 头脑风暴会话 / 会话；
- 结构化结论；
- User Story / Story；
- Generation Batch（生成批次）；
- User Story Version（版本）；
- 当前采用版本（adopted version）；
- 候选版本（candidate version）；
- WorkOrder（需求工作单）；
- Skill（不称 Agent、Plugin 或 Tool）；
- Model Gateway（统一模型访问层）；
- 服务端配置的模型（不称 GLM-5.2、特定供应商模型）；
- 受控生成（Controlled Generation）。

### 27.3 关键概念区分检查

| 概念 A | 概念 B | 是否混淆 | 说明 |
|--------|--------|---------|------|
| AI 助手 | 主流程 | 否 | AI 助手是辅助工作区，不是 WorkOrder 必经阶段 |
| 临时会话 | 项目会话 | 否 | 权限和资产访问已分开定义 |
| 采用版本 | 候选版本 | 否 | 采用版本由用户显式选择，候选版本是 AI 或编辑产生的待选版本 |
| Generation Batch | User Story Version | 否 | Batch 是一次生成的整体记录，Version 是单条 Story 的一次版本 |
| request_id | generation_intent_id | 否 | request_id 用于消息幂等，generation_intent_id 用于生成操作幂等和 stale rejection |
| request_id / generation_intent_id | submission_id | 否 | submission_id 是 Phase 10A WorkOrder 人工审核提交幂等，语义独立 |
| current Story | WorkOrder snapshot | 否 | Story 可变（通过版本），WorkOrder 快照不可变 |
| ai_suggested | needs_clarification | 否 | 前者是建议可确认，后者是待用户澄清 |
| confirmed | adopted | 否 | confirmed 是 Story 状态，adopted 是版本采用关系 |
| Skill 边界 | LLM 发挥空间 | 否 | Skill 固定输入输出契约和禁止行为，LLM 可在边界内灵活调整 |
| 默认模型示例 | 固定架构依赖 | 否 | GLM-5.2 仅作为当前开发环境默认配置示例，不进入领域模型、数据库结构或 Skill 契约 |
| 服务端配置 | 用户选择 | 否 | 模型参数由服务端配置控制，普通用户不能切换模型 |

### 27.4 Phase 10B 后续能力泄漏检查

本文档未引入以下 Phase 10B 后续批次或 Phase 10C 能力：

- 应用到当前字段 / 添加为新条目 / 替换选中内容（属于 Phase 10C AI 建议安全应用）；
- 全局悬浮助手（属于 Phase 10B 后续批次）；
- 既存项目文档批量导入（明确列为 non-goal）；
- 全项目 RAG（明确列为 non-goal）；
- 影响分析（明确列为 non-goal）。

### 27.5 模型绑定检查

- 全文不以 GLM-5.2 作为固定架构依赖；
- GLM-5.2 仅在第 17.1 节作为「当前开发环境默认模型（示例配置）」出现一次；
- 调用链图示使用「服务端配置的模型」；
- Skill 契约不依赖具体模型 ID；
- SkillRun 审计记录包含 `model_provider` 和 `model_id`，模型可替换；
- 测试策略明确使用 FakeModelGateway/stub，不依赖真实模型。

### 27.6 实施计划边界检查

- 下一份实施计划只覆盖 10B1-A；
- 10B1-A 不包含 B～F 的功能；
- 10B1-A 只创建 3 张表（BrainstormSession、BrainstormMessage、SkillRun）；
- 每个候选实体都有明确引入批次（19.1 节）；
- 没有一次性创建所有表的要求；
- 没有提前实现后续业务接口的要求；
- 没有提前开发完整 UI 的要求。

### 27.7 Migration 检查

本文档不包含 Migration 语句或 DDL，仅定义候选实体和关系。本轮不修改数据库结构。10B1-A 实施时仅创建 3 张必需的数据库表，后续批次按需扩展。

### 27.8 验收标准可验证性检查

30 项验收标准均为可观察、可测试的行为表述。每一项都可以在实施完成后逐条确认。

### 27.9 范围适合性检查

本文档覆盖的范围适合作为一个独立实施计划的基础：

- 每个模块有明确的输入输出契约；
- 每个 API 有明确的概念路径和职责；
- 每个实体有明确的字段、关系和引入批次；
- 实施拆分为 6 个独立验证的批次；
- 每个批次有清晰的目标、范围、测试和停止条件；
- 10B1-A 的应包含/不应包含边界明确，可直接转化为实施计划；
- 执行规则明确：逐批设计、逐批实现、逐批验收。

### 27.10 产品规则不变性检查

- AI 助手仍是辅助流程；
- 三个 Skill 定义保持不变；
- 中文 MD/TXT/XLSX 导出仍属于 10B1-D；
- WorkOrder 快照仍属于 10B1-E；
- 已确认结论不能被 AI 静默覆盖；
- User Story 由用户显式点击生成；
- 临时会话不能读取项目资产；
- 项目绑定后不能静默切换项目。

---

## 28. 附录：与 Phase 10A 文档的关系

本文档是 Phase 10A 设计规格（`docs/product/ReqPilot_Phase10_Requirement_Work_Order_AI_Assistant_Design_v1.md`）的续篇。

**Phase 10A 文档定义**：

- 需求工作单模型与流程（文档准备 → AI 需求评审 → 人工审核 → 需求登记）；
- 版本族、工作流版本、用户业务版本、需求登记版本；
- 重新评审、作废、自动保存、编辑锁；
- 独立阶段页面规则；
- AI 需求助手的主页面位置和悬浮助手概念。

**本文档（10B1）定义**：

- AI 需求助手的完整会话模型和交互设计；
- 三个固定 Skill 的输入输出契约；
- 结构化结论和 User Story 的完整数据模型和生命周期；
- User Story 的版本管理、显式采用和导出；
- WorkOrder 快照创建和 AI 分组建议；
- Model Gateway 统一调用链和执行控制。

本文档未修改 Phase 10A 的核心定义，两个文档互补。Phase 10B1 实施时，WorkOrder 创建路径从 AI 助手会话中发起，创建的 WorkOrder 进入 Phase 10A 已建立的流程（文档准备 → AI 需求评审 → 人工审核 → 需求登记）。

---

## 29. 附录：关键设计决策记录

| 决策 | 结论 | 理由 |
|------|------|------|
| Skill 不完全限制 LLM | 固定边界 + 内部灵活 | 需要自然语言理解和追问灵活性，但不能偏离需求 |
| 双区域交互 | 左侧对话 + 右侧结构化工作区 | 自然语言和结构化数据各有不同的展示和交互需求 |
| 结构化结论不随 token 流变化 | 原子更新 | 逐 token 变化的结论破坏信任、不可用于决策 |
| 软门槛而非硬阻断 | 展示未确认项后允许继续 | 用户可能在信息不完整时仍需要生成草稿 Story |
| 版本化领域实体 | 方案 B | 可追溯、可审计、与 Phase 10A 风格一致 |
| 三个固定 Skill | requirement_brainstorm / user_story_generation / user_story_refinement | 足够覆盖核心场景，不引入 Skill 膨胀 |
| 显式采用版本 | 用户点击「采用此版本」 | AI 不应自动决定哪个版本是最终版本 |
| WorkOrder 不可变快照 | 创建时从 PostgreSQL 读取权威数据 | 保护 WorkOrder 不受后续 Story 修改影响 |
| 临时会话不能创建 WorkOrder | 硬限制 | 安全边界：未绑定项目时不产生正式资产 |
| 中文导出 | MD/TXT/XLSX | 覆盖最常见的文档分享场景 |
| 第一批不进入 non-goal | 严格自检 | 防止需求蔓延 |

---

## 30. 文档变更历史

| 日期 | 版本 | 变更 |
|------|------|------|
| 2026-07-31 | v1.0 | Phase 10B1 AI 需求助手与 User Story Draft 完整设计规格 |
| 2026-07-31 | v1.1 | 聚焦修订：解耦 GLM-5.2 固定依赖、增加逐批实施执行规则、锁定 10B1-A 范围边界、标注各实体引入批次、扩展自检清单 |
