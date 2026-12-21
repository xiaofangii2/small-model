# Small Model (小模型)

**Small Model** 是一个专为测试与开发调试设计的轻量级 Mock 服务。它基于 Flask 实现，原生兼容主流大模型 API 协议，并新增自制 **Xefex/1.1** 协议，可在本地提供一个稳定、可控、零成本的模型替身，让你无需真实 API 额度即可联调、压测与自动化测试。

---

## 核心特性

- **多协议支持**：原生支持 **OpenAI Chat Completions**、**OpenAI Responses**、**Anthropic Messages** 三套主流协议，以及自制 **Xefex/1.1** 协议
- **流式与非流式**：每个协议端点均同时支持普通 JSON 响应与 SSE 流式输出
- **语料查表**：按用户输入归一化后查表，不区分大小写、不区分中英文标点、不区分空格，返回对应语料内容
- **模型打包**：启动时检查 `model/model.json`，将 `model/` 目录打包为 `xenon-v1.1-flash.model`（tar.xz 格式），查表从包内读取语料
- **兜底文本**：语料不存在时返回 `服务器繁忙,请稍后再试`
- **零成本测试**：完全本地运行，不消耗任何真实 Token，无网络依赖，适合 CI/CD 与离线开发
- **开箱即用**：单文件实现，`python app.py` 即可拉起一个符合主流标准的 Mock Server

---

## 快速开始

### 环境要求

- Python 3.x
- 第三方依赖：详见 `requirements.txt`

### 安装

    pip install -r requirements.txt

### 启动服务

    python app.py

服务默认监听 `0.0.0.0:17328`，路由前缀为 `/v1`。

启动时会输出：

    语料目录: <脚本目录>/model/corpus
    监听地址: http://0.0.0.0:17328
    模型包: <脚本目录>/xenon-v1.1-flash.model

---

## 配置说明

所有配置集中在源码开头的配置区：

| 配置项 | 说明 | 默认值 |
| :--- | :--- | :--- |
| `HOST` | 服务监听地址 | `0.0.0.0` |
| `PORT` | 服务监听端口 | `17328` |
| `API_PREFIX` | API 路由前缀 | `/v1` |
| `FALLBACK_TEXT` | 语料不存在时的兜底文本 | `服务器繁忙,请稍后再试` |
| `MODEL` | OpenAI/Anthropic 协议使用的模型 | `xiaofangii2/xenon-v1.1-flash:1214` |
| `MODELS` | `/v1/models` 返回的模型列表 | `[MODEL]` |

Xefex/1.1 协议中的 `agent`、`protocol`、`server`、`format`、模型名等常量直接写在对应函数里，不放在配置区。

---

## 语料与模型包

### 目录结构

    <脚本目录>/
    ├── app.py
    ├── model/
    │   ├── model.json          # 模型元数据
    │   └── corpus/             # 语料目录，文件名即归一化后的用户输入，无后缀
    │       ├── 你好
    │       └── 今天服务器好热闹啊
    └── xenon-v1.1-flash.model  # 启动时打包生成（tar.xz 格式，后缀 .model）

### model.json 示例

    {
        "vocab_size": 512,
        "dim": 256,
        "inter_dim": 512,
        "moe_inter_dim": 256,
        "n_layers": 8,
        "n_dense_layers": 4,
        "dense_layer_stride": 2,
        "n_heads": 8,
        "n_kv_heads": 4,
        "head_dim": 32,
        "n_routed_experts": 64,
        "n_shared_experts": 1,
        "n_activated_experts": 1,
        "route_scale": 1.0,
        "score_func": "sigmoid",
        "norm_topk_prob": false,
        "rope_theta": 500000,
        "use_qk_norm": false,
        "use_mla": false,
        "q_lora_rank": null,
        "kv_lora_rank": null,
        "qk_nope_head_dim": null,
        "qk_rope_head_dim": null,
        "v_head_dim": null,
        "expert_ffn_ratio": 0.5,
        "dtype": "bf16",
        "model": "xenon-v1.1-flash",
        "parameters": "1214"
    }

### 查表规则

1. 从请求中提取用户输入文本
2. 归一化：全角转半角 → 转小写 → 去除所有空白 → 去除所有标点（只保留字母、数字、下划线和中文）
3. 在模型包 `xenon-v1.1-flash.model` 中查找 `model/corpus/<归一化后的文本>`
4. 找到则返回文件内容；找不到返回 `服务器繁忙,请稍后再试`
5. 不创建文件、不写入文件，但启动时会确保 `model/corpus` 目录存在

> 修改 `model/corpus` 里的语料后需**重启脚本**才会重新打包进 `xenon-v1.1-flash.model`。

---

## 协议支持

| 协议类型 | 端点 | 说明 |
| :--- | :--- | :--- |
| **OpenAI Chat Completions** | `POST /v1/chat/completions` | 流式 / 非流式 |
| **OpenAI Responses** | `POST /v1/responses` | 流式 / 非流式 |
| **Anthropic Messages** | `POST /v1/messages` | 流式 / 非流式 |
| **模型列表** | `GET /v1/models` | OpenAI 风格模型列表 |
| **Xefex/1.1 模型列表** | `GET /v1.1/models` | Xefex 风格模型列表 |
| **Xefex/1.1 聊天** | `POST /v1.1/protocol/chat` | 流式 / 非流式 |
| **根目录** | `GET /` | 返回提示文本 |

---

### 1. OpenAI Chat Completions

非流式调用：

    curl -X POST http://localhost:17328/v1/chat/completions \
      -H "Content-Type: application/json" \
      -H "Authorization: Bearer test-key" \
      -d '{
        "model": "xiaofangii2/xenon-v1.1-flash:1214",
        "messages": [{"role": "user", "content": "你好"}],
        "stream": false
      }'

流式调用（SSE）：

    curl -N -X POST http://localhost:17328/v1/chat/completions \
      -H "Content-Type: application/json" \
      -H "Authorization: Bearer test-key" \
      -d '{
        "model": "xiaofangii2/xenon-v1.1-flash:1214",
        "messages": [{"role": "user", "content": "你好"}],
        "stream": true
      }'

返回示例（`corpus/你好` 文件内容为 `你好呀` 时）：

    {
      "id": "chatcmpl-test",
      "object": "chat.completion",
      "created": 1700000000,
      "model": "xiaofangii2/xenon-v1.1-flash:1214",
      "choices": [{
        "index": 0,
        "message": {"role": "assistant", "content": "你好呀"},
        "finish_reason": "stop"
      }],
      "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}
    }

---

### 2. OpenAI Responses

非流式调用：

    curl -X POST http://localhost:17328/v1/responses \
      -H "Content-Type: application/json" \
      -H "Authorization: Bearer test-key" \
      -d '{
        "model": "xiaofangii2/xenon-v1.1-flash:1214",
        "input": [{"role": "user", "content": "你好"}],
        "stream": false
      }'

流式调用（SSE）：

    curl -N -X POST http://localhost:17328/v1/responses \
      -H "Content-Type: application/json" \
      -H "Authorization: Bearer test-key" \
      -d '{
        "model": "xiaofangii2/xenon-v1.1-flash:1214",
        "input": [{"role": "user", "content": "你好"}],
        "stream": true
      }'

返回示例：

    {
      "id": "resp_test",
      "object": "response",
      "created_at": 1700000000,
      "model": "xiaofangii2/xenon-v1.1-flash:1214",
      "output": [{
        "id": "msg_test",
        "type": "message",
        "status": "completed",
        "role": "assistant",
        "content": [{"type": "output_text", "text": "你好呀", "annotations": []}]
      }],
      "status": "completed"
    }

---

### 3. Anthropic Messages

非流式调用：

    curl -X POST http://localhost:17328/v1/messages \
      -H "Content-Type: application/json" \
      -H "x-api-key: test-key" \
      -H "anthropic-version: 2023-06-01" \
      -d '{
        "model": "xiaofangii2/xenon-v1.1-flash:1214",
        "max_tokens": 1024,
        "messages": [{"role": "user", "content": "你好"}],
        "stream": false
      }'

流式调用（SSE）：

    curl -N -X POST http://localhost:17328/v1/messages \
      -H "Content-Type: application/json" \
      -H "x-api-key: test-key" \
      -H "anthropic-version: 2023-06-01" \
      -d '{
        "model": "xiaofangii2/xenon-v1.1-flash:1214",
        "max_tokens": 1024,
        "messages": [{"role": "user", "content": "你好"}],
        "stream": true
      }'

返回示例：

    {
      "id": "msg_test_001",
      "type": "message",
      "role": "assistant",
      "model": "xiaofangii2/xenon-v1.1-flash:1214",
      "content": [{"type": "text", "text": "你好呀"}],
      "stop_reason": "end_turn",
      "stop_sequence": null,
      "usage": {"input_tokens": 1, "output_tokens": 1}
    }

---

### 4. 模型列表（Model List）

    curl -X GET http://localhost:17328/v1/models \
      -H "Authorization: Bearer test-key"

返回示例：

    {
      "data": [
        {"id": "xiaofangii2/xenon-v1.1-flash:1214", "object": "model", "type": "model"}
      ]
    }

---

### 5. Xefex/1.1

协议名 `Xefex/1.1` 出现在 `protocol` 字段，压缩形态 `Xefex-Flat` 出现在 `format` 字段，路径只写版本号 `/v1.1/...`。

模型列表：

    curl -s http://localhost:17328/v1.1/models

返回示例（压缩形态，无缩进无换行）：

    {"code":0,"message":"ok","data":{"agent":"Xenon","protocol":"Xefex/1.1","server":"xfxz","models":[{"id":"xenon-v1.1-flash:1214b"}],"format":"Xefex-Flat"}}

聊天（非流式）：

    curl -s -X POST http://localhost:17328/v1.1/protocol/chat \
      -H "Content-Type: application/json" \
      -d '{
        "model": "xenon-v1.1-flash:1214b",
        "messages": [
          {"role": "system", "content": "你是 xfxz 服务器的聊天 AI Xenon。"},
          {"role": "user", "content": "今天服务器好热闹啊"}
        ],
        "stream": false,
        "temperature": 0.7,
        "max_tokens": 512,
        "player": "Steve",
        "session_id": "xfxz-001"
      }'

返回示例：

    {"code":0,"message":"ok","data":{"agent":"Xenon","protocol":"Xefex/1.1","server":"xfxz","reply":"我在，xfxz 的聊天 AI Xenon。","model":"xenon-v1.1-flash:1214b","format":"Xefex-Flat","token":{"prompt":1,"completion":1,"total":2}}}

聊天（流式）：

    curl -sN -X POST http://localhost:17328/v1.1/protocol/chat \
      -H "Content-Type: application/json" \
      -d '{
        "model": "xenon-v1.1-flash:1214b",
        "messages": [{"role": "user", "content": "今天服务器好热闹啊"}],
        "stream": true
      }'

流式返回依次为 `start`、`delta`、`done` 三个 `data: <压缩JSON>`，最后 `data: [DONE]`。

---

### 6. 根目录

    curl -s http://localhost:17328/

返回：

    {text:"你要对这个小可爱干嘛?"}

---

## 流式（SSE）输出说明

开启 `"stream": true` 后，服务以 `text/event-stream` 返回：

- **OpenAI Chat Completions**：标准 `chat.completion.chunk` 分片，以 `data: [DONE]` 结束
- **OpenAI Responses**：事件流 `response.created` → `response.output_text.delta` → `response.completed`
- **Anthropic Messages**：事件流 `message_start` → `content_block_delta` → `message_stop`
- **Xefex/1.1**：`data: <压缩JSON>` 依次 `start` → `delta` → `done`，以 `data: [DONE]` 结束

> curl 流式请求请加 `-N` 参数关闭缓冲，以实时观察 SSE 输出。

---

## 日志

启动时只输出一次提示：语料目录、监听地址、模型包路径。

之后每次请求输出一行：

    [时间] [类型] HTTP状态码 协议

例如：

    [2026-12-16 12:00:00] [普通] 200 HTTP/1.1
    [2026-12-16 12:00:01] [警告] 404 HTTP/1.1

类型规则：状态码 ≥500 为 `错误`，≥400 为 `警告`，其余为 `普通`。Flask/werkzeug 默认日志已关闭。

---

## 开发

从源码运行或参与贡献：

    git clone https://github.com/xiaofangii2/small-model.git
    cd small-model
    pip install -r requirements.txt
    python app.py

服务以 `threaded=True` 启动，可并发处理多个测试请求。

---

## License

本项目基于 **CC BY-NC-SA 4.0**（署名 - 非商业性使用 - 相同方式共享）协议开源。

> **注意**：Small Model 仅用于测试与开发目的，不具备真实 AI 推理能力，固定返回配置文本或语料查表结果。请勿在生产环境中作为真实模型使用。