# GitHub 仓库元数据建议

> 当前仓库未配置 remote，以下为创建 GitHub 仓库后的手工配置建议。

## 推荐 Description

```
基于证据、由人主导决策的 AI 需求分析与评审 Copilot——从分散项目材料中提取需求、关联证据、识别冲突，并支持 Human-in-the-loop 决策管理。
```

## 推荐 Topics

```
ai, requirements-engineering, requirements-analysis, rag, hybrid-retrieval, human-in-the-loop, langgraph, pydantic, fastapi, streamlit, qdrant, postgresql, llm, evaluation, copilot
```

## 推荐 Website 字段

如果项目有文档站点或 Demo 页面，可在仓库 About 区域设置 Website 字段。当前无在线 Demo，建议留空或指向项目文档。

## 推荐 About 区域配置

在 GitHub 仓库首页右侧 "About" 区域（齿轮图标）中设置：

- **Description**：上述推荐 Description。
- **Website**：留空（当前无在线 Demo）。
- **Topics**：上述推荐 Topics。
- **Include in the home page**：勾选 Releases 和 Packages（如适用）。

## 手工设置步骤

1. 创建 GitHub 仓库后进入仓库首页。
2. 点击右侧 About 区域的齿轮图标。
3. 在 Description 字段填入推荐 Description。
4. 在 Topics 字段填入推荐 Topics（用逗号或空格分隔）。
5. 如需要设置 Website 字段。
6. 保存。

## 注意事项

- 仓库未创建前，以上配置无法生效。
- 不要虚构不存在的在线 Demo 或 Website 地址。
- Topics 最多 20 个，GitHub 会自动规范化大小写。
