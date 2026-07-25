# ReqPilot MVP 产品需求

## 1. 目标

构建一个可以在本地运行的需求分析与评审 Copilot Demo，完整展示文档处理、RAG、结构化需求提取、跨文档比较、风险路由、Human-in-the-loop、需求和决策追踪，以及 AI Evaluation。

## 2. 用户角色

### 2.1 Product Manager / Business Analyst

可以创建项目、上传和管理文档、发起 AI 评审、查看需求和证据、处理人工确认、查看版本历史并导出报告。

### 2.2 Reviewer

MVP 中可与核心用户使用同一权限模型。逻辑上负责复核高风险内容和人工决策。

### 2.3 System

负责文档处理、检索、模型调用、路由、持久化、评估和审计记录。

## 3. 核心业务对象

- Project
- Document
- DocumentChunk
- ReviewRun
- RequirementCandidate
- Requirement
- RequirementVersion
- Evidence
- Conflict
- Clarification
- Decision
- ActionItem
- EvaluationCase
- EvaluationResult

## 4. 功能需求

### FR-01 项目管理

- 创建和查看项目。
- 项目获得唯一 ID。
- Document、ReviewRun 和 Requirement 必须关联 Project。
- 项目数据不得相互混用。

### FR-02 文档上传与管理

支持可提取文本的 PDF、DOCX、PPTX、XLSX、TXT 和粘贴文本。扫描 PDF 或纯图片页面标记为 `needs_ocr`，不在 MVP 中承诺视觉语义理解。

系统保存原始文件，记录文件名、类型、上传时间、文档类型、版本、日期和解析状态。删除文档前确认，并同步清理检索索引。

### FR-03 文档解析与索引

系统按文件类型提取文本和结构，保留页码、Slide、Sheet 和章节信息，生成 Chunk 和 Metadata，调用 `embedding-3` 并写入 Qdrant。没有可靠文本或 OCR 结果的页面不得进入正式需求提取。

关键 Metadata：

- `project_id`
- `document_id`
- `document_type`
- `version`
- `document_date`
- `section`
- `page_number`
- `chunk_id`

验收：

- 每个 Chunk 能定位到原文。
- 索引失败时文档不能标记为 Ready。
- Qdrant 状态与 PostgreSQL Document 状态一致。

### FR-04 发起需求评审

用户选择项目、文档和评审目标，创建唯一 ReviewRun，查看工作流状态、失败原因和允许的重试。

评审必须记录使用的文档版本，重试不得创建重复正式需求。

### FR-05 候选需求提取

候选需求至少包含：

- 标题和描述。
- 需求类型。
- 用户角色和使用场景。
- 预期行为和业务规则。
- 验收条件草稿。
- Evidence。
- 置信信息。
- 当前状态。

需求类型至少包括 Functional、Business Rule、Permission、Non-functional、Data 和 Integration。

所有输出通过 Pydantic。没有证据的内容不得标记为已确认事实。

### FR-06 证据展示

显示来源文档、原文片段、页码或章节、文档版本和证据关系。

每条候选需求至少有一个 Evidence，或明确标记 `insufficient_evidence`。禁止跨项目展示证据。

### FR-07 版本比较和重复识别

系统查找历史 Requirement，建议新增、修改、重复、废弃候选或无法判断，并展示字段变化和证据。

正式版本关系和 Supersede 必须由用户确认。

### FR-08 冲突、歧义和遗漏分析

检测：

- Direct Conflict。
- Version Conflict。
- Permission Conflict。
- Data / Privacy Conflict。
- Ambiguity。
- Missing Exception。
- Missing Acceptance Criteria。
- Insufficient Evidence。

每个问题包含类型、说明、关联需求、Evidence、建议和风险级别。模型建议不得自动成为正式决策。

### FR-09 风险分级和 HITL

风险级别：Low、Medium、High、Critical。

强制人工确认：

- 权限变更。
- 个人信息和敏感数据。
- 数据删除。
- 正式版本冲突。
- 证据不足但准备形成正式结论。
- 外部系统写操作。
- 模型输出未通过规则校验。

用户可 Approve、Edit、Reject、Request More Evidence 或 Mark as Pending。

High 和 Critical 不得绕过人工确认。Decision 必须记录操作者、时间、原值、新值和理由。LangGraph 必须可以恢复。

### FR-10 Requirement Registry

用户查看正式 Requirement、状态、类型、风险、Evidence、Decision、版本和 ActionItem。

状态至少包括 Draft、Needs Clarification、Confirmed、Rejected、Superseded 和 Implemented。

### FR-11 报告和行动项

生成需求摘要、新增和变化清单、冲突、待澄清问题、人工决定、ActionItem 和 Evidence 附录。

MVP 导出 Markdown 和 CSV。Jira 写入不在 MVP 范围。

### FR-12 Evaluation

支持固定测试 Case、模型和 Prompt 版本记录、任务级指标、延迟和 Token 使用。

Evaluation 与生产 ReviewRun 分开。不能只使用 LLM 主观评分，至少包含确定性规则或人工标注。

## 5. 非功能需求

### 可解释性

每条结论保留证据；模型调用、Prompt 版本、路由和错误可追踪。

### 可维护性

Model Gateway 解耦供应商；Domain 不依赖外部框架；Prompt、Schema 和业务规则分开。

### 安全

API Key 使用环境变量；Demo 数据虚构或脱敏；日志不保存完整敏感文档；文档内容不能改变系统规则；外部写操作默认关闭。

### 可靠性

模型和检索调用有超时和有限重试；Schema 失败进入修复或人工路径；工作流支持 Checkpoint；重试具有幂等保护。

### 性能

MVP 不定义生产 SLA，但必须展示阶段状态，并记录节点耗时、Token 和失败信息。

## 6. 明确不做

- 自动需求优先级决策。
- 自动商业或法律判断。
- 自动发送客户邮件。
- 自动修改 Jira。
- Multi-Agent。
- Fine-tuning。
- Computer Use。
- 生产级 RBAC。
- 移动端。
- Kubernetes。
- 公网生产部署。
- GitHub 发布文案；发布阶段再处理。

## 7. 端到端验收场景

输入一份旧版 PRD、一份新版需求和一份 UAT Observation。

期望：

1. 完成解析和索引。
2. 提取候选需求并展示证据。
3. 识别至少一个新增、一个版本变化和一个冲突。
4. 高风险冲突进入人工确认。
5. 用户修改并批准。
6. 保存正式 Requirement 和 Decision。
7. 导出 Markdown 报告。
8. Evaluation 页面显示测试结果。
