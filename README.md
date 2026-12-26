# Small Model (小模型)

**Small Model** 是一个专为测试与开发调试设计的轻量级 Mock 服务。它基于 Flask 实现，兼容 **OpenAI Components**、**OpenAI Responses**、**Anthropic Messages**，并内置自制 **Xefex/2.0** 协议。支持多模型加载、语料查表、模型打包、API Key 鉴权、Token 统计以及 Web 控制台。

---

## 核心特性

- **多协议支持**：OpenAI Components、OpenAI Responses、Anthropic Messages、Xefex/2.0
- **流式与非流式**：所有聊天端点同时支持 JSON 与 SSE 流式输出
- **多模型加载**：配置区逐个声明模型，启动时自动打包为 `.model`（tar.xz）并解压到内存
- **语料查表**：输入归一化后查表，不区分大小写、不区分中英文标点、不区分空格
- **兜底文本**：语料不存在时返回 `服务器繁忙,请稍后再试`
- **API Key 鉴权**：所有模型与聊天接口均校验 API Key，Key 以 SHA-256 存储在 `config/other.ini`
- **Web 控制台**：`-web` 启动，默认账号密码 `xenon / xenon`，首次登录强制改密
- **桌面窗口**：`-gui` 通过 `assets/py/gui.py` 以窗口形式加载控制台
- **仪表盘与日志**：显示模型、累计 Token、实时请求日志
- **零成本**：完全本地运行，无网络依赖

---

## 快速安装

### 一键安装脚本

项目根目录提供 `install.sh`，支持选择 Gitee 镜像或 GitHub 源站，自动克隆到 `~/.local/projects/small-model`，创建虚拟环境、安装依赖、配置 PATH，并把 `xenon` 命令安装到 `~/.local/bin`。

执行：

    bash install.sh

安装完成后重新打开终端，即可使用：

    xenon start
    xenon start -web
    xenon start -gui
    xenon stop
    xenon -help

### 手动安装

环境要求：Python 3.x、git、Flask、pywebview（`-gui` 可选）。

安装依赖：

    pip install flask pywebview

启动服务：

    python3 app.py

Web 控制台：

    python3 app.py -web

桌面窗口：

    python3 app.py -gui

重置配置：

    python3 app.py -reset -web

默认端口 `17328`，可在源码配置区修改 `PORT`。

---

## 配置说明

配置位于源码开头，模型逐个声明，全大写无下划线，用 `# ============== 代码 ===============` 与逻辑代码分隔：

    HOST = "0.0.0.0"
    PORT = 17328
    API_PREFIX = "/v1"
    FALLBACK_TEXT = "服务器繁忙,请稍后再试"

    MODEL1 = "xenon-v2.0-flash"

    ENABLED_MODELS = [MODEL1]

增加模型时：

    MODEL1 = "xenon-v2.0-flash"
    MODEL2 = "xenon-v2.0-pro"

    ENABLED_MODELS = [MODEL1, MODEL2]

| 配置项 | 说明 | 默认值 |
| :--- | :--- | :--- |
| `HOST` | 监听地址 | `0.0.0.0` |
| `PORT` | 监听端口 | `17328` |
| `API_PREFIX` | OpenAI/Anthropic 路由前缀 | `/v1` |
| `FALLBACK_TEXT` | 查表兜底文本 | `服务器繁忙,请稍后再试` |
| `MODEL1`... | 模型 id 声明 | `xenon-v2.0-flash` |
| `ENABLED_MODELS` | 启用的模型列表 | `[MODEL1]` |

---

## 目录结构

    small-model/
    ├── app.py
    ├── install.sh
    ├── xenon
    ├── requirements.txt
    ├── assets/
    │   ├── html/index.html
    │   ├── css/index.css
    │   ├── js/index.js
    │   └── py/gui.py
    ├── config/
    │   └── other.ini
    ├── build/
    │   └── model/
    │       └── xenon-v2.0-flash.model
    └── model/
        └── xenon-v2.0-flash/
            ├── config.json
            ├── model.json
            └── corpus/
                ├── 你好
                └── 资源包在哪下载

- `model/<目录>/` 是源模型目录，需手动放入 `config.json`、`model.json` 和 `corpus/`。
- `build/model/<id>.model` 启动时自动生成，内部为 `tar.xz` 格式，根目录直接是 `config.json`、`model.json`、`corpus/`。
- `config/other.ini` 运行时自动生成，保存用户、Token、API Key。
- `assets/` 为 Web 控制台静态资源及桌面窗口脚本。

---

## 模型配置

### `model/<模型目录>/config.json`

    {
      "model": [
        {
          "name": "Xenon 2.0 Flash",
          "id": "xenon-v2.0-flash",
          "parameters": "7B",
          "MoE": false,
          "activate": "7B"
        }
      ]
    }

字段说明：

- `name`：显示名称，可含中文和空格
- `id`：模型 ID，仅英文、数字、`-`，必须与 `ENABLED_MODELS` 中声明的一致
- `parameters`：模型总参数量，单位 `B`
- `MoE`：`true` / `false`
- `activate`：每次激活参数量，单位 `B`

### `model/<模型目录>/model.json`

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

### 语料规则

1. 语料放在 `model/<模型目录>/corpus/` 下，无后缀，文件名即归一化后的输入
2. 归一化：NFKC → 小写 → 去空白 → 去标点（保留字母数字下划线和中文）
3. 启动时打包进 `.model` 并解压到内存，查表只查归一化后的 key
4. 找不到返回 `服务器繁忙,请稍后再试`

---

## 启动流程

每次启动依次执行：

1. `Building model... |` 转圈，重新打包所有启用模型到 `build/model/<id>.model`，完成后清掉该行
2. `Loading model... |` 转圈，解压 `.model` 到内存，完成后该行保留并补 `ok`
3. 等待后启动 Flask 服务

`-gui` 时额外调用 `assets/py/gui.py` 打开桌面窗口。

---

## Web 控制台

启动 `python3 app.py -web` 或 `xenon start -web`，访问：

    http://<服务器IP>:17328/

- 默认账号密码：`xenon` / `xenon`
- 首次登录跳转用户页，要求修改用户名和密码
- 侧边栏包含：仪表盘、用户、API Key、关于（跳转 GitHub）
- 仪表盘显示模型、累计 Token、深色终端风格请求日志
- API Key 页支持弹窗创建、自定义弹窗展示明文 Key（仅显示一次）、一键复制、列表打码、删除

### `config/other.ini` 格式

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

| 协议 | 端点 | 日志名 |
| :--- | :--- | :--- |
| OpenAI Components | `POST /v1/chat/completions` | `OpenAI Components` |
| OpenAI Responses | `POST /v1/responses` | `OpenAI Responses` |
| Anthropic Messages | `POST /v1/messages` | `Anthropic Messages` |
| OpenAI 模型列表 | `GET /v1/models` | `OpenAI Models` |
| Xefex/2.0 模型列表 | `GET /v2.0/models` | `Xefex/2.0` |
| Xefex/2.0 聊天 | `POST /v2.0/protocol/chat` | `Xefex/2.0` |
| 根目录 | `GET /` | `Web` |

API Key 传递方式（任选其一）：

    Authorization: Bearer <明文Key>
    x-api-key: <明文Key>
    body 中 "api_key": "<明文Key>"

后端对明文做 SHA-256，与 `other.ini` 中所有 `API Key N` 的 `key` 比对。

---

### OpenAI Components

    curl -X POST http://localhost:17328/v1/chat/completions \
      -H "Content-Type: application/json" \
      -H "Authorization: Bearer <你的Key>" \
      -d '{
        "model": "xenon-v2.0-flash",
        "messages": [{"role": "user", "content": "资源包在哪下载"}],
        "stream": false
      }'

`stream: true` 时返回 SSE `chat.completion.chunk`，以 `data: [DONE]` 结束。

### OpenAI Responses

    curl -X POST http://localhost:17328/v1/responses \
      -H "Content-Type: application/json" \
      -H "Authorization: Bearer <你的Key>" \
      -d '{
        "model": "xenon-v2.0-flash",
        "input": [{"role": "user", "content": "资源包在哪下载"}],
        "stream": false
      }'

流式事件：`response.created` → `response.output_text.delta` → `response.completed`。

### Anthropic Messages

    curl -X POST http://localhost:17328/v1/messages \
      -H "Content-Type: application/json" \
      -H "x-api-key: <你的Key>" \
      -H "anthropic-version: 2023-06-01" \
      -d '{
        "model": "xenon-v2.0-flash",
        "max_tokens": 1024,
        "messages": [{"role": "user", "content": "资源包在哪下载"}],
        "stream": false
      }'

流式事件：`message_start` → `content_block_delta` → `message_stop`。

### 模型列表

    curl -X GET http://localhost:17328/v1/models \
      -H "Authorization: Bearer <你的Key>"

### Xefex/2.0

协议名 `Xefex/2.0` 在 `protocol` 字段，压缩形态 `Xefex-Flat` 在 `format` 字段，路径 `/v2.0/...`。

模型列表：

    curl -s http://localhost:17328/v2.0/models \
      -H "Authorization: Bearer <你的Key>"

返回：

    {"code":0,"message":"ok","data":{"agent":"Xenon","protocol":"Xefex/2.0","server":"xfxz","models":[{"id":"xenon-v2.0-flash","name":"Xenon 2.0 Flash"}],"format":"Xefex-Flat"}}

聊天：

    curl -s -X POST http://localhost:17328/v2.0/protocol/chat \
      -H "Content-Type: application/json" \
      -H "Authorization: Bearer <你的Key>" \
      -d '{
        "model": "xenon-v2.0-flash",
        "messages": [{"role": "user", "content": "资源包在哪下载"}],
        "stream": false
      }'

返回：

    {"code":0,"message":"ok","data":{"agent":"Xenon","protocol":"Xefex/2.0","server":"xfxz","reply":"...","model":"xenon-v2.0-flash","format":"Xefex-Flat","token":{"prompt":1,"completion":1,"total":2}}}

流式依次输出 `start`、`delta`、`done`，最后 `data: [DONE]`。

### 根目录

非 `-web` 模式：

    curl -s http://localhost:17328/

返回：

    {text:"你要对这个小可爱干嘛?"}

---

## Token 统计

- 每收到一次聊天请求，估算输入与输出 Token 并累加
- 估算规则：按 1/2/3/4 字一个 Token 随机取（概率 2 > 3 > 1 > 4），向上取整
- 累加值持久化到 `config/other.ini` 的 `[User]` 下 `Token=`，十进制整数
- 仪表盘从该字段读取显示

---

## 日志

每次请求输出一行并存入内存日志：

    [时间] [类型] 状态码 AI协议

例如：

    [2026-12-26 09:04:02] [普通] 200 OpenAI Responses
    [2026-12-26 09:03:09] [警告] 404 OpenAI Components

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