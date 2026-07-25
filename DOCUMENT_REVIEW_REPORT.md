# ReqPilot 文档校对报告

## 校对结果

全部一致性检查通过。


## 本次模型策略调整

- Claude Code 编码模型统一为 `glm-5.2[1m]`。
- ReqPilot 运行时所有文本生成角色统一为 `glm-5.2`。
- `fast`、`standard` 和 `reasoning` 只表示不同参数配置，不再表示不同生成模型。
- 删除 Qwen、DeepSeek 和第二生成模型 Fallback 的设计。
- Embedding 改为智谱 `embedding-3`。
- Rerank 改为智谱 `rerank-pro`。
- 明确 GLM-5.2 是文本模型，扫描 PDF 和纯图片页面进入 `needs_ocr` 路径。
- Evaluation 改为比较 GLM-5.2 的 reasoning effort、Prompt 和检索参数，不再比较不同生成模型。
- Claude Code 启动前要求通过 `/model` 和 `/effort` 验证模型与推理强度。

## 已检查内容

- 通用 `CLAUDE.md` 模板是否完整保留。
- ReqPilot 项目补充规则是否存在。
- 旧模型和旧供应商名称是否清除。
- 模型角色、架构、Roadmap 和提示词是否一致。
- Embedding 与 Rerank 是否使用正确的专用模型。
- 扫描文档和视觉能力边界是否明确。
- 本地路径和 GitHub 发布延后约束是否保留。
- 基础密钥模式扫描。
