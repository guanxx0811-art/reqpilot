# ReqPilot 模型策略

## 1. 决策结论

ReqPilot 采用单一生成模型策略：

> Claude Code 编码和 ReqPilot 运行时文本生成统一使用 GLM-5.2。

这样做的目标是减少：

- 多供应商 SDK 和鉴权差异。
- Prompt 在不同模型间的行为差异。
- Structured Output 兼容问题。
- Fallback 路由和错误归因复杂度。
- 模型切换造成的调试时间。
- Evaluation 中难以区分模型差异和代码错误的问题。

需要明确：

- Claude Code 中使用的模型 ID：`glm-5.2[1m]`。
- ReqPilot API 运行时使用的文本模型 ID：`glm-5.2`。
- Embedding 使用：`embedding-3`。
- Rerank 使用：`rerank-pro`。

`embedding-3` 和 `rerank-pro` 是专用检索模型，不属于生成模型。GLM-5.2 的输入和输出模态是文本，不能代替向量模型或专用 Rerank 模型。

## 2. Claude Code 编码模型

### 2.1 模型配置

Claude Code 使用：

```text
glm-5.2[1m]
```

原因：

- 1M 上下文适合读取完整项目、架构文档、测试和历史决策。
- 更适合跨文件修改和长程工程任务。
- 支持工具调用、结构化输出和长任务执行。
- 可以在同一上下文中保持项目规则和模块边界。

建议：

- Claude Code 使用最新稳定版本。
- 启动后通过 `/model` 检查实际模型。
- 使用 `/effort` 将 Coding 任务设置为 `max`。
- 如果 `glm-5.2[1m]` 无法识别，先升级 Claude Code，不要静默退回其他模型。

### 2.2 Windows 配置原则

Claude Code 的模型配置位于：

```text
用户目录/.claude/settings.json
```

本项目选择将 Haiku、Sonnet 和 Opus 三个映射都统一为 `glm-5.2[1m]`，避免 Claude Code 在内部任务中切换到其他生成模型。

示例：

```json
{
  "env": {
    "ANTHROPIC_AUTH_TOKEN": "YOUR_API_KEY",
    "ANTHROPIC_BASE_URL": "https://open.bigmodel.cn/api/anthropic",
    "ANTHROPIC_DEFAULT_HAIKU_MODEL": "glm-5.2[1m]",
    "ANTHROPIC_DEFAULT_SONNET_MODEL": "glm-5.2[1m]",
    "ANTHROPIC_DEFAULT_OPUS_MODEL": "glm-5.2[1m]",
    "CLAUDE_CODE_AUTO_COMPACT_WINDOW": "1000000",
    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": 1,
    "API_TIMEOUT_MS": "3000000"
  }
}
```

注意：

- 不把真实 API Key 写进项目仓库。
- 修改全局 `settings.json` 属于系统级配置，必须由用户明确执行或授权。
- 官方示例通常将 Haiku 保留为较轻模型；本项目为了坚持单一生成模型策略，主动将三档都映射为 GLM-5.2。
- 修改后关闭所有 Claude Code 窗口，重新打开终端，再使用 `/model` 验证。

## 3. ReqPilot 运行时模型角色

虽然生成模型只有一个，仍保留逻辑角色，以便控制 Prompt、思考强度、Token、超时和成本。

| 逻辑角色 | 实际模型 | 主要任务 | 建议配置 |
|---|---|---|---|
| `fast` | `glm-5.2` | 文档分类、Query Rewrite、Metadata、标题 | 较短 Prompt 和输出，较低推理预算（`low`） |
| `standard` | `glm-5.2` | 需求提取、歧义分析、澄清问题、报告 | Thinking 开启，`high` |
| `reasoning` | `glm-5.2` | 跨文档冲突、权限、隐私、复杂版本判断 | Thinking 开启，`max` |
| `embedding` | `embedding-3` | 文档和查询向量化 | 建议 1024 维作为精度和存储平衡 |
| `rerank` | `rerank-pro` | 候选 Evidence 重排 | 只处理检索 Top-N |

本项目不设置第二个生成模型 Fallback。

当 GLM-5.2 不可用时：

1. 对网络、限流和暂时性错误进行有限重试。
2. 重试失败后将 ReviewRun 标记为失败或待恢复。
3. 保留 Checkpoint。
4. 向用户展示明确错误。
5. 不自动切换到其他生成模型。

## 4. 为什么仍保留逻辑角色

以下角色都使用 `glm-5.2`，但运行参数不同：

```text
fast
→ 短 Prompt
→ 短输出
→ 较低推理预算（`low`）

standard
→ 标准业务 Prompt
→ Structured Output
→ high reasoning effort

reasoning
→ 完整 Evidence 和冲突上下文
→ max reasoning effort
→ 更长超时和输出预算
```

这样既保持单模型策略，又避免所有简单任务都使用最高推理预算。

## 5. Model Gateway

已实现接口（Phase 4 P4-B1/P4-B2）：

```python
ModelOutputT = TypeVar("ModelOutputT", bound=BaseModel)

class ModelGateway(Protocol):
    def generate_structured(
        self,
        *,
        role: ModelRole,
        messages: Sequence[ModelMessage],
        output_schema: type[ModelOutputT],
        context: ModelCallContext,
    ) -> ModelOutputT:
        ...
```

实际实现：`ZhipuModelGateway`（`src/reqpilot/infrastructure/model/zhipu_model_gateway.py`）。

Model Gateway 负责：

- 将逻辑角色映射到 `glm-5.2`。
- 根据角色配置 Thinking 和 reasoning effort。
- 设置超时、最大输出和有限重试。
- 执行 Structured Output。
- 统一 Provider 错误。
- 记录 Token、延迟、Prompt 版本和实际模型版本。
- 执行成本预算检查。

LangGraph Node 不得直接创建 `ZhipuAiClient`，也不得硬编码模型 ID。

## 6. 环境配置建议

`.env.example` 只提供占位符：

```dotenv
ZAI_API_KEY=

MODEL_FAST=glm-5.2
MODEL_STANDARD=glm-5.2
MODEL_REASONING=glm-5.2
MODEL_EMBEDDING=embedding-3
MODEL_RERANK=rerank-pro

MODEL_FAST_REASONING_EFFORT=low
MODEL_STANDARD_REASONING_EFFORT=high
MODEL_REASONING_REASONING_EFFORT=max
MODEL_TIMEOUT_SECONDS=180
MODEL_MAX_RETRIES=2
```

`fast` 角色使用较低推理预算（`low`）。具体 API 参数（如 Thinking 开关、reasoning effort 取值）要在 Phase 4 接入官方 SDK 时核实；Phase 0 不实现模型参数。

## 7. Structured Output

- 所有分析节点使用 Pydantic Schema。
- 优先使用 GLM-5.2 支持的 JSON 或结构化输出能力。
- API 返回后仍必须执行本地 Pydantic 校验。
- 结构修复只能有限重试。
- 修复 Prompt 只修复格式，不创造新业务事实。
- Schema 变更必须同步更新 Prompt、测试和 Evaluation Dataset。
- 业务证据不足不能通过重复调用 GLM-5.2 掩盖。

## 8. Embedding 和 Rerank

### 8.1 Embedding

使用：

```text
embedding-3
```

建议：

- MVP 使用 1024 维，平衡精度、Qdrant 存储和查询成本。
- Collection 配置记录模型名和向量维度。
- 更换维度或模型后必须重建索引。
- 文档和查询必须使用相同维度。
- 单条超长 Chunk 在调用前切分，不能依赖 Embedding 模型处理完整长文档。

### 8.2 Rerank

使用独立 `/paas/v4/rerank` API，模型代码：

```text
rerank
```

注意：`.env.example` 中 `MODEL_RERANK=rerank-pro` 为早期占位值；
当前独立 rerank API 的模型代码为 `rerank`（非 `rerank-pro`）。
`rerank-pro` 属于智谱托管知识库检索配置，不能直接用于独立 endpoint。

原则：

- 只重排 Hybrid Search 返回的 Top-N。
- 不对整个语料库执行 Rerank。
- Rerank 结果仍需经过 Evidence Selector。
- Rerank 失败时可以降级为融合后的排序结果，但必须记录降级状态。

## 9. 文档模态边界

GLM-5.2 是文本模型。

因此 MVP 的 PDF、PPTX、DOCX 和 XLSX 支持，依赖文件解析器提取文本和结构，而不是由 GLM-5.2 直接理解图片页面。

处理规则：

- 可提取文本的文档：进入正常解析和 RAG 流程。
- 扫描 PDF 或纯图片页面：标记为 `needs_ocr`。
- OCR 可以作为后续可选服务，但不引入第二个生成模型。
- 没有可靠文本或 OCR 结果的页面不得生成正式需求结论。
- MVP 不承诺复杂图表、流程图和截图的视觉语义理解。

## 10. 成本和稳定性控制

- 简单任务使用 `fast` 配置，而不是切换模型。
- 复杂任务才使用 `reasoning` 的 max effort。
- 缓存文档解析和 Embedding。
- 模型只接收 Evidence Selector 选择后的内容。
- 设置节点和 ReviewRun 两级 Token 或成本预算。
- 记录每次调用的实际模型版本、Thinking 配置和耗时。
- 重试必须有上限。
- 不因输出质量不佳无限增加上下文或重复调用。

## 11. Evaluation 策略

不再比较不同生成模型，而是比较 GLM-5.2 的不同运行策略：

- `fast` 与 `standard` 配置。
- `high` 与 `max` reasoning effort。
- 不同 Prompt 版本。
- 不同 Evidence 数量。
- 不同 Chunk 和 Rerank 参数。
- Structured Output 修复前后。

指标：

- Requirement Extraction Accuracy。
- Evidence Precision。
- Conflict Recall。
- Unsupported Claim Rate。
- Schema Validity。
- HITL Trigger Accuracy。
- Latency。
- Token Usage。
- Cost per Review。

模型策略变更只有在固定数据集回归通过后才能进入主链路。

## 12. 官方参考

- GLM-5.2：https://docs.bigmodel.cn/cn/guide/models/text/glm-5.2
- Claude Code 接入：https://docs.bigmodel.cn/cn/guide/develop/claude
- Embedding-3：https://docs.bigmodel.cn/cn/guide/models/embedding/embedding-3
- 文本 Embedding API：https://docs.bigmodel.cn/api-reference/模型-api/文本嵌入
- Rerank API：https://docs.bigmodel.cn/api-reference/模型-api/文本重排序
