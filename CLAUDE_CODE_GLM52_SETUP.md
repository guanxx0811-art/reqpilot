# Claude Code 使用 GLM-5.2 配置说明

## 1. 目标

本项目要求：

- Claude Code 编码：`glm-5.2[1m]`。
- Coding effort：`max`。
- 不自动切换到其他生成模型。
- ReqPilot 运行时文本生成：`glm-5.2`。
- Embedding：`embedding-3`。
- Rerank：`rerank-pro`。

## 2. Windows 配置位置

```text
用户目录/.claude/settings.json
```

修改全局配置前，遵守全局 `CLAUDE.md` 的系统配置授权规则。

建议配置：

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

不要把真实 Key 复制进项目目录、聊天记录截图或 Git。

## 3. 生效检查

1. 关闭全部 Claude Code 窗口。
2. 重新打开终端。
3. 进入 `D:/开发/reqpilot`。
4. 执行 `claude`。
5. 输入 `/model`，确认实际模型。
6. 输入 `/effort`，选择 `max`。

如果 `glm-5.2[1m]` 无法识别：

1. 检查 JSON 格式。
2. 检查 API Key 和 Base URL。
3. 升级 Claude Code。
4. 重新打开终端。
5. 不要静默改用其他模型。

## 4. 项目运行时配置

项目 `.env.example` 使用：

```dotenv
ZAI_API_KEY=

MODEL_FAST=glm-5.2
MODEL_STANDARD=glm-5.2
MODEL_REASONING=glm-5.2
MODEL_EMBEDDING=embedding-3
MODEL_RERANK=rerank-pro
```

所有文本生成请求通过 ModelGateway 进入 GLM-5.2。

## 5. 重要边界

GLM-5.2 是文本模型：

- 不能代替 Embedding 模型。
- 不能代替专用 Rerank 模型。
- 不能直接理解扫描 PDF、图片流程图或截图。
- 扫描文档需要 OCR；没有可靠文本时不得形成正式需求结论。
