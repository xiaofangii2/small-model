# Small Model (小模型)

**Small Model** 是一个专为测试与开发调试设计的轻量级 Mock 服务。它基于 Flask 实现，原生兼容主流大模型 API 协议，可在本地提供一个稳定、可控、零成本的模型替身，让你无需真实 API 额度即可联调、压测与自动化测试。

---

##  核心特性

- **三大主流协议**：原生支持 **OpenAI Chat Completions**、**OpenAI Responses**、**Anthropic Messages** 三套协议。
- **流式与非流式**：每个协议端点均同时支持普通 JSON 响应与 SSE 流式输出。
- **模型列表发现**：内置 `/v1/models` 端点，返回可配置的模型清单，兼容客户端的模型探测逻辑。
- **配置前置集中**：监听地址、端口、路由前缀、返回文本、模型列表全部集中在源码开头，改一处即可生效。
- **零成本测试**：完全本地运行，不消耗任何真实 Token，无网络依赖，适合 CI/CD 与离线开发。
- **开箱即用**：单文件实现，`python app.py` 即可拉起一个符合主流标准的 Mock Server。

---

##  快速开始

### 环境要求

- Python 3.x
- 第三方依赖：详见requirements.txt

### 安装


`pip install -r requirements.txt
`

### 启动服务

`python app.py
`

服务默认监听 `0.0.0.0:8080`，路由前缀为 `/v1`。

---

##  配置说明

所有配置集中在源码开头的配置区，按需修改即可：



| 配置项 | 说明 | 默认值 |
| :--- | :--- | :--- |
| `HOST` | 服务监听地址 | `0.0.0.0` |
| `PORT` | 服务监听端口 | `8080` |
| `API_PREFIX` | API 路由前缀 | `/v1` |
| `FIXED_TEXT` | 所有请求的固定返回内容 | `测试` |
| `MODELS` | `/v1/models` 返回的模型列表 | 见上 |

---

##  协议支持

Small Model 目前支持以下三大主流协议，全部支持流式与非流式：

| 协议类型 | 端点示例 |
| :--- | :--- |
| **OpenAI Chat Completions** | `POST /v1/chat/completions` |
| **OpenAI Responses** | `POST /v1/responses` |
| **Anthropic Messages** | `POST /v1/messages` |
| **模型列表（Model List）** | `GET /v1/models` |

---

### 1. OpenAI Chat Completions

非流式调用：

`bash
curl -X POST http://localhost:8080/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer test-key" \
  -d '{
    "model": "gpt-5.5",
    "messages": [{"role": "user", "content": "Hello!"}],
    "stream": false
  }'
`

流式调用（SSE）：

`bash
curl -N -X POST http://localhost:8080/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer test-key" \
  -d '{
    "model": "gpt-5.5",
    "messages": [{"role": "user", "content": "Hello!"}],
    "stream": true
  }'
`

返回示例：

`{
  "id": "chatcmpl-test",
  "object": "chat.completion",
  "created": 1700000000,
  "model": "gpt-5.5",
  "choices": [{
    "index": 0,
    "message": {"role": "assistant", "content": "测试"},
    "finish_reason": "stop"
  }],
  "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}
}
`

---

### 2. OpenAI Responses

非流式调用：

`bash
curl -X POST http://localhost:8080/v1/responses \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer test-key" \
  -d '{
    "model": "gpt-5.5",
    "input": [{"role": "user", "content": "Hello!"}],
    "stream": false
  }'
`

流式调用（SSE）：

`bash
curl -N -X POST http://localhost:8080/v1/responses \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer test-key" \
  -d '{
    "model": "gpt-5.5",
    "input": [{"role": "user", "content": "Hello!"}],
    "stream": true
  }'
`

返回示例：

`{
  "id": "resp_test",
  "object": "response",
  "created_at": 1700000000,
  "model": "gpt-5.5",
  "output": [{
    "id": "msg_test",
    "type": "message",
    "status": "completed",
    "role": "assistant",
    "content": [{"type": "output_text", "text": "测试", "annotations": []}]
  }],
  "status": "completed"
}
`

---

### 3. Anthropic Messages

非流式调用：

`bash
curl -X POST http://localhost:8080/v1/messages \
  -H "Content-Type: application/json" \
  -H "x-api-key: test-key" \
  -H "anthropic-version: 2023-06-01" \
  -d '{
    "model": "claude-sonnet-5.5",
    "max_tokens": 1024,
    "messages": [{"role": "user", "content": "Hello!"}],
    "stream": false
  }'
`

流式调用（SSE）：

`bash
curl -N -X POST http://localhost:8080/v1/messages \
  -H "Content-Type: application/json" \
  -H "x-api-key: test-key" \
  -H "anthropic-version: 2023-06-01" \
  -d '{
    "model": "claude-sonnet-5.5",
    "max_tokens": 1024,
    "messages": [{"role": "user", "content": "Hello!"}],
    "stream": true
  }'
`

返回示例：

`{
  "id": "msg_test_001",
  "type": "message",
  "role": "assistant",
  "model": "claude-sonnet-5.5",
  "content": [{"type": "text", "text": "测试"}],
  "stop_reason": "end_turn",
  "stop_sequence": null,
  "usage": {"input_tokens": 1, "output_tokens": 1}
}
`

---

### 4. 模型列表（Model List）

`bash
curl -X GET http://localhost:8080/v1/models \
  -H "Authorization: Bearer test-key"
`

返回示例：

`{
  "data": [
    {"id": "claude-sonnet-5.5", "object": "model", "type": "model"},
    {"id": "claude-opus-5.5",   "object": "model", "type": "model"},
    {"id": "gpt-5.5",           "object": "model", "type": "model"}
  ]
}
`

---

##  流式（SSE）输出说明

开启 `"stream": true` 后，服务以 `text/event-stream` 返回：

- **OpenAI Chat Completions**：标准 `chat.completion.chunk` 分片，以 `data: [DONE]` 结束。
- **OpenAI Responses**：事件流 `response.created` → `response.output_text.delta` → `response.completed`。
- **Anthropic Messages**：事件流 `message_start` → `content_block_delta` → `message_stop`。

> curl 流式请求请加 `-N` 参数关闭缓冲，以实时观察 SSE 输出。

---

##  开发

从源码运行或参与贡献：

`bash
git clone https://github.com/yourname/small-model.git
cd small-model
pip install -r requirements.txt
python app.py
`

服务以 `threaded=True` 启动，可并发处理多个测试请求。

---

##  License

本项目基于 **CC BY-NC-SA 4.0**（署名 - 非商业性使用 - 相同方式共享）协议开源。

> **注意**：Small Model 仅用于测试与开发目的，不具备真实 AI 推理能力，固定返回配置文本。请勿在生产环境中作为真实模型使用。