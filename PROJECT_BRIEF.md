# ReqPilot 项目简报

## 1. 产品定义

ReqPilot 是一款面向产品经理、Business Analyst 和软件交付团队的 AI 需求分析与评审 Copilot。

它从分散的项目材料中提取候选需求，查找原文证据，识别重复、版本变化、冲突、歧义和缺失信息，并协助用户形成澄清问题、决策记录和行动项。

ReqPilot 的产品承诺是：

> 降低需求评审的认知成本和返工风险，但不转移最终业务决策责任。

## 2. 为什么是 Copilot

ReqPilot 可以自主执行资料解析、检索、提取、比较、校验和风险提示，但关键决策默认由人完成。

AI 负责：

- 整理分散信息。
- 提取候选需求。
- 查找和展示证据。
- 识别潜在问题。
- 提供分析建议。
- 生成澄清问题和行动项草稿。

用户负责：

- 判断候选需求是否成立。
- 决定哪个版本有效。
- 确认权限、隐私、数据删除和正式变更。
- 决定是否将结果写入正式需求登记表。
- 批准任何对外或外部系统写操作。

因此，产品层是 Copilot；技术层使用受控的 Agentic Workflow。

## 3. 目标用户

核心用户：

- 产品经理。
- Business Analyst。

次级用户：

- Product Owner。
- Project Manager。
- Delivery Manager。
- QA 或 UAT 负责人。
- Solution Consultant。

MVP 优先服务负责整理、核验和维护软件需求的产品经理或 BA。

## 4. 核心业务问题

需求信息经常分散在客户邮件、PRD、会议纪要、UAT Observation、PPT、Excel、任务系统导出以及新旧版本文档中。

典型问题：

- 信息分散，人工阅读成本高。
- 邮件和会议中的要求没有进入正式需求。
- 新旧版本相互冲突。
- 建议、事实和正式需求混在一起。
- 需求缺少来源和证据。
- 历史决策无法追溯。
- 权限、隐私、异常和验收条件容易遗漏。

## 5. 核心价值

- 提高需求整理效率。
- 提前发现冲突和歧义。
- 为每条结论建立证据链。
- 保存人工决策和版本变化。
- 减少需求理解错误引发的返工。
- 将 AI 输出转化为可管理的 Requirement、Decision 和 Action Item，而不是停留在聊天文本。

## 6. MVP 用户旅程

当前已实现的 MVP 用户旅程：

1. 用户创建项目。
2. 上传旧版 PRD、新版需求和 UAT Observation。
3. 系统解析文档并建立检索索引。
4. 用户发起需求评审。
5. 系统提取候选需求并关联证据。
6. 系统识别重复、版本变化、冲突、歧义和缺失信息。
7. 系统为每项问题生成风险等级和澄清建议。
8. 高风险或证据不足的内容进入人工确认。
9. 用户批准、修改、拒绝或标记待确认。
10. 系统更新需求登记表和决策记录。
11. 系统生成评审报告和行动项。

Phase 10（Planned）将通过「需求工作单」串联上述步骤为单页分阶段工作流（文档准备 → AI 需求评审 → 人工审核 → 需求登记），并增加「AI 需求助手」对话式分析与辅助编辑。详见 `docs/product/ReqPilot_Phase10_Requirement_Work_Order_AI_Assistant_Design_v1.md`。

## 7. 产品边界

MVP 包含：

- 多文档项目工作区。
- 需求提取与结构化。
- 证据检索与引用。
- 版本比较。
- 冲突、歧义和遗漏分析。
- 风险分级。
- Human-in-the-loop。
- Requirement Registry。
- Decision Log。
- 报告和行动项。
- Evaluation。

MVP 不包含：

- 自动批准需求。
- 自动决定优先级。
- 自动作出法律或合规结论。
- 自动向客户发送邮件。
- 自动修改正式 Jira。
- Multi-Agent。
- Fine-tuning。
- 生产级企业权限平台。

## 8. 成功指标

业务指标：

- 单次需求评审耗时。
- 从收到材料到形成行动项的时间。
- 用户确认后发现的需求遗漏数量。
- 因需求理解错误产生的返工数量。

产品指标：

- 候选需求的用户接受率。
- 冲突提示的有效率。
- 每次评审生成的有效行动项数量。
- 历史决策被查询和复用的次数。

AI 质量指标：

- Requirement Extraction Accuracy。
- Evidence Precision。
- Conflict Recall。
- Unsupported Claim Rate。
- HITL Trigger Accuracy。
- Schema Validity。
- Latency。
- Cost per Review。

MVP 展示重点：

- 评审耗时。
- 证据准确率。
- 冲突召回率。
