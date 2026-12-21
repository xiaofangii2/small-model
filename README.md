# Small Model (小模型)

**Small Model** 是一个专为测试与开发调试设计的轻量级 Mock 服务。它基于 Flask 实现，兼容 OpenAI Chat Completions、OpenAI Responses、Anthropic Messages，并内置自制 **Xefex/2.0** 协议。支持语料查表、模型打包、API Key 鉴权、Token 统计以及 Web 控制台。

---

## 核心特性

- **多协议支持**：OpenAI Chat Completions、OpenAI Responses、Anthropic Messages、Xefex/2.0
- **流式与非流式**：所有聊天端点同时支持 JSON 与 SSE 流式输出
- **语料查表**：输入归一化后查表，不区分大小写、不区分中英文标点、不区分空格
- **模型打包**：启动时检查 `model/model.json`，将 `model/` 打包为 `xenon-v2.0-flash.model`（tar.xz）
- **兜底文本**：语料不存在时返回 `服务器繁忙,请稍后再试`
- **API Key 鉴权**：所有模型与聊天接口均校验 API Key，Key 以 SHA-256 存储在 `config/other.ini`
- **Web 控制台**：`-web` 启动，默认账号密码 `xenon / xenon`，首次登录强制改密
- **仪表盘与日志**：显示模型、累计 Token（按 1/2/3/4 字估算，概率 2>3>1>4）、实时请求日志
- **零成本**：完全本地运行，无网络依赖

---

## 快速开始

### 环境要求

- Python 3.x
- 依赖：Flask

### 安装

    pip install -r requirements.txt

### 启动

普通模式（根目录返回提示 JSON）：

    python3 app.py

Web 控制台模式：

    python3 app.py -web

重置配置（清除 `config/other.ini`，恢复默认 `xenon/xenon`）：

    python3 app.py -reset -web

服务默认监听 `0.0.0.0:17328`，路由前缀 `/v1`。

启动输出示例：

    语料目录: <脚本目录>/model/corpus
    监听地址: http://0.0.0.0:17328
    模型包: <脚本目录>/xenon-v2.0-flash.model

---

## 配置说明

配置位于源码开头：

| 配置项 | 说明 | 默认值 |
| :--- | :--- | :--- |
| `HOST` | 监听地址 | `0.0.0.0` |
| `PORT` | 监听端口 | `17328` |
| `API_PREFIX` | OpenAI/Anthropic 路由前缀 | `/v1` |
| `FALLBACK_TEXT` | 查表兜底文本 | `服务器繁忙,请稍后再试` |
| `MODEL` | 模型列表中的模型 | `xenon-v2.0-flash` |
| `MODELS` | `/v1/models` 返回列表 | `[MODEL]` |

Xefex/2.0 的 `agent`、`protocol`、`server`、`format` 常量写在对应函数中。

---

## 语料与模型包

### 目录结构

    <脚本目录>/
    ├── app.py
    ├── requirements.txt
    ├── assets/
    │   ├── html/index.html
    │   ├── css/index.css
    │   └── js/index.js
    ├── config/
    │   └── other.ini            # 用户、Token、API Key（运行时生成）
    ├── model/
    │   ├── model.json           # 模型元数据
    │   └── corpus/              # 语料目录，文件名即归一化后的输入，无后缀
    └── xenon-v2.0-flash.model   # 启动时打包生成（tar.xz）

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
        "model": "xenon-v2.0-flash",
        "parameters": "1214"
    }

### 查表规则

1. 从请求中提取用户输入
2. 归一化：NFKC → 小写 → 去空白 → 去标点（保留字母数字下划线和中文）
3. 在 `xenon-v2.0-flash.model` 中查找 `model/corpus/<归一化文本>`
4. 找到返回内容，找不到返回兜底文本

修改 `model/corpus` 后需重启服务重新打包。

---

## Web 控制台

启动 `python3 app.py -web` 后访问：

    http://<服务器IP>:17328/

- 默认账号密码：`xenon` / `xenon`
- 首次登录跳转“用户”页，要求修改用户名和密码
- 修改成功后写入 `config/other.ini` 的 `[User]` 段，密码存 SHA-256
- 侧边栏包含：仪表盘、用户、API Key、关于（跳转 GitHub）
- 仪表盘显示模型、累计 Token、请求日志（深色终端风格）
- API Key 页面支持弹窗创建、自定义弹窗展示明文 Key（仅显示一次）、一键复制、列表打码显示、删除

### config/other.ini 格式

    [User]
    Name=用户名
    password=<sha256>
    Token=十进制累计值

    [API Key 1]
    Name=Key名称
    ID=8位ID
    key=<sha256>
    len=key长度

---

## 协议支持

| 协议 | 端点 | 鉴权 |
| :--- | :--- | :--- |
| OpenAI Chat Completions | `POST /v1/chat/completions` | API Key |
| OpenAI Responses | `POST /v1/responses` | API Key |
| Anthropic Messages | `POST /v1/messages` | API Key |
| OpenAI 模型列表 | `GET /v1/models` | API Key |
| Xefex/2.0 模型列表 | `GET /v2.0/models` | API Key |
| Xefex/2.0 聊天 | `POST /v2.0/protocol/chat` | API Key |
| 根目录 | `GET /` | 无 |

API Key 传递方式（任选其一）：

    Authorization: Bearer <明文Key>
    x-api-key: <明文Key>
    body 中 "api_key": "<明文Key>"

后端对明文做 SHA-256，与 `other.ini` 中所有 `API Key N` 的 `key` 比对。

---

### 1. OpenAI Chat Completions

    curl -X POST http://localhost:17328/v1/chat/completions \
      -H "Content-Type: application/json" \
      -H "Authorization: Bearer <你的Key>" \
      -d '{
        "model": "xenon-v2.0-flash",
        "messages": [{"role": "user", "content": "你好"}],
        "stream": false
      }'

`stream: true` 时返回 SSE `chat.completion.chunk`，以 `data: [DONE]` 结束。

---

### 2. OpenAI Responses

    curl -X POST http://localhost:17328/v1/responses \
      -H "Content-Type: application/json" \
      -H "Authorization: Bearer <你的Key>" \
      -d '{
        "model": "xenon-v2.0-flash",
        "input": [{"role": "user", "content": "你好"}],
        "stream": false
      }'

流式事件：`response.created` → `response.output_text.delta` → `response.completed`。

---

### 3. Anthropic Messages

    curl -X POST http://localhost:17328/v1/messages \
      -H "Content-Type: application/json" \
      -H "x-api-key: <你的Key>" \
      -H "anthropic-version: 2023-06-01" \
      -d '{
        "model": "xenon-v2.0-flash",
        "max_tokens": 1024,
        "messages": [{"role": "user", "content": "你好"}],
        "stream": false
      }'

流式事件：`message_start` → `content_block_delta` → `message_stop`。

---

### 4. 模型列表

    curl -X GET http://localhost:17328/v1/models \
      -H "Authorization: Bearer <你的Key>"

返回：

    {"data":[{"id":"xenon-v2.0-flash","object":"model","type":"model"}]}

---

### 5. Xefex/2.0

协议名 `Xefex/2.0` 在 `protocol` 字段，压缩形态 `Xefex-Flat` 在 `format` 字段，路径为 `/v2.0/...`。

模型列表：

    curl -s http://localhost:17328/v2.0/models \
      -H "Authorization: Bearer <你的Key>"

返回（一行压缩 JSON）：

    {"code":0,"message":"ok","data":{"agent":"Xenon","protocol":"Xefex/2.0","server":"xfxz","models":[{"id":"xenon-v2.0-flash"}],"format":"Xefex-Flat"}}

聊天（非流式）：

    curl -s -X POST http://localhost:17328/v2.0/protocol/chat \
      -H "Content-Type: application/json" \
      -H "Authorization: Bearer <你的Key>" \
      -d '{
        "model": "xenon-v2.0-flash",
        "messages": [{"role": "user", "content": "今天服务器好热闹啊"}],
        "stream": false,
        "temperature": 0.7,
        "max_tokens": 512,
        "player": "Steve",
        "session_id": "xfxz-001"
      }'

返回：

    {"code":0,"message":"ok","data":{"agent":"Xenon","protocol":"Xefex/2.0","server":"xfxz","reply":"...","model":"xenon-v2.0-flash","format":"Xefex-Flat","token":{"prompt":1,"completion":1,"total":2}}}

流式依次输出 `start`、`delta`、`done` 三个 `data: <压缩JSON>`，最后 `data: [DONE]`。

---

### 6. 根目录

非 `-web` 模式：

    curl -s http://localhost:17328/

返回：

    {text:"你要对这个小可爱干嘛?"}

`-web` 模式返回控制台 HTML。

---

## Token 统计

- 每收到一次聊天请求，估算输入与输出 Token 并累加
- 估算规则：按 1/2/3/4 字一个 Token 随机取（概率 2 > 3 > 1 > 4），向上取整
- 累加值持久化到 `config/other.ini` 的 `[User]` 下 `Token=`，十进制整数
- 仪表盘从该字段读取显示

---

## 日志

启动时输出一次语料目录、监听地址、模型包路径。

每次请求输出一行并存入内存日志（控制台仪表盘实时轮询显示）：

    [时间] [类型] 状态码 协议

例如：

    [2026-12-21 12:00:00] [普通] 200 HTTP/1.1
    [2026-12-21 12:00:01] [警告] 401 HTTP/1.1

状态码 ≥500 为 `错误`，≥400 为 `警告`，其余 `普通`。werkzeug 默认日志已关闭。

---

## 安全说明

- 默认密码和 API Key 均为本地测试用途，请勿直接暴露在公网
- 密码与 API Key 仅存 SHA-256 哈希，明文 Key 只在创建成功弹窗显示一次
- `config/other.ini` 含哈希信息，开源仓库中不应提交

---

## License

本项目基于 **CC BY-NC-SA 4.0** 协议开源。

> 仅用于测试与开发目的，不具备真实 AI 推理能力。