#!/bin/env python3
# ============== 配置 ===============
HOST = "0.0.0.0"
PORT = 17328
API_PREFIX = "/v1"
FALLBACK_TEXT = "服务器繁忙,请稍后再试"

MODEL = "xenon-v2.0-flash"
MODELS = [MODEL]

import json
import time
import os
import re
import sys
import tarfile
import random
import hashlib
import subprocess
import threading
import unicodedata
import logging
from flask import Flask, request, Response, jsonify, send_from_directory

app = Flask(__name__)

# 关闭 Flask/werkzeug 默认日志
log = logging.getLogger('werkzeug')
log.setLevel(logging.ERROR)
app.logger.disabled = True

# 脚本所在目录 / model 目录 / 语料目录 / config 目录 / assets 目录
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(BASE_DIR, "model")
CORPUS_DIR = os.path.join(MODEL_DIR, "corpus")
MODEL_JSON = os.path.join(MODEL_DIR, "model.json")
CONFIG_DIR = os.path.join(BASE_DIR, "config")
OTHER_INI = os.path.join(CONFIG_DIR, "other.ini")
ASSETS_DIR = os.path.join(BASE_DIR, "assets")

MODEL_PACK_PATH = None
MODEL_NAME = "xenon-v2.0-flash"

# 默认账号密码
DEFAULT_USER = "xenon"
DEFAULT_PASS = "xenon"

# 是否启用 Web 界面（-web 或 -gui 时启用）
GUI_ENABLED = ("-web" in sys.argv) or ("-gui" in sys.argv)

# token 统计（内存累计，启动时从 other.ini 同步）
TOKEN_USED = 0

# 请求日志缓存
REQUEST_LOGS = []

# 归一化文本：不区分大小写、不区分中英文标点、不区分空格（直接移除标点，不做映射）
def normalize_text(text):
    if not text:
        return ""
    text = unicodedata.normalize('NFKC', text)
    text = text.lower()
    text = re.sub(r'\s+', '', text)
    text = re.sub(r'[^\w\u4e00-\u9fff]', '', text)
    return text

# sha256
def sha256_hex(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

# 读取 other.ini
def read_other_ini():
    data = {}
    if not os.path.isfile(OTHER_INI):
        return data
    try:
        with open(OTHER_INI, "r", encoding="utf-8") as f:
            section = None
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith("[") and line.endswith("]"):
                    section = line[1:-1]
                    data.setdefault(section, {})
                elif "=" in line and section:
                    k, v = line.split("=", 1)
                    data[section][k.strip()] = v.strip()
    except Exception:
        pass
    return data

# 写 other.ini
def write_other_ini(data):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(OTHER_INI, "w", encoding="utf-8") as f:
        for section, kv in data.items():
            f.write(f"[{section}]\n")
            for k, v in kv.items():
                f.write(f"{k}={v}\n")
            f.write("\n")

# 读取累计 Token
def get_tokens():
    cfg = read_other_ini()
    user = cfg.get("User", {})
    try:
        return int(user.get("Token", "0") or 0)
    except Exception:
        return 0

# 累加 Token 到 other.ini 的 [User] 下
def add_tokens(n):
    global TOKEN_USED
    if n <= 0:
        return
    TOKEN_USED += n
    cfg = read_other_ini()
    user = cfg.setdefault("User", {})
    try:
        cur = int(user.get("Token", "0") or 0)
    except Exception:
        cur = 0
    user["Token"] = str(cur + n)
    write_other_ini(cfg)

# 启动时检查 model.json，打包 model/ 目录为 <模型名>.model
def pack_model():
    global MODEL_PACK_PATH, MODEL_NAME
    MODEL_NAME = "xenon-v2.0-flash"
    if not os.path.isfile(MODEL_JSON):
        return
    try:
        with open(MODEL_JSON, "r", encoding="utf-8") as f:
            meta = json.load(f)
        if meta.get("model"):
            MODEL_NAME = str(meta["model"]).replace("v1.1", "v2.0")
    except Exception:
        pass
    pack_path = os.path.join(BASE_DIR, MODEL_NAME + ".model")
    with tarfile.open(pack_path, "w:xz") as tar:
        tar.add(MODEL_DIR, arcname="model")
    MODEL_PACK_PATH = pack_path

# 查表：从打包文件里读取 model/corpus/<key>
def lookup_corpus(user_input):
    key = normalize_text(user_input)
    if not key:
        return FALLBACK_TEXT
    if not MODEL_PACK_PATH or not os.path.isfile(MODEL_PACK_PATH):
        return FALLBACK_TEXT
    member_name = "model/corpus/" + key
    try:
        with tarfile.open(MODEL_PACK_PATH, "r:xz") as tar:
            try:
                member = tar.getmember(member_name)
            except KeyError:
                return FALLBACK_TEXT
            f = tar.extractfile(member)
            if f is None:
                return FALLBACK_TEXT
            return f.read().decode("utf-8")
    except Exception:
        return FALLBACK_TEXT

# 估算 token：按 2/3/4/1 字一个 token，概率 2>3>1>4
def estimate_tokens(text):
    if not text:
        return 0
    n = len(text)
    r = random.random()
    if r < 0.45:
        per = 2
    elif r < 0.75:
        per = 3
    elif r < 0.9:
        per = 1
    else:
        per = 4
    return max(1, (n + per - 1) // per)

# 从请求体中提取用户输入文本
def extract_user_text(data, api_type):
    messages = data.get("messages")
    if messages and isinstance(messages, list):
        for msg in reversed(messages):
            if msg.get("role") == "user":
                content = msg.get("content")
                if isinstance(content, str):
                    return content
                elif isinstance(content, list):
                    texts = []
                    for part in content:
                        if isinstance(part, dict) and part.get("type") in ("text", "input_text"):
                            texts.append(part.get("text", ""))
                    if texts:
                        return " ".join(texts)
        if messages:
            last = messages[-1]
            content = last.get("content")
            if isinstance(content, str):
                return content
    if api_type == "responses":
        inp = data.get("input")
        if isinstance(inp, str):
            return inp
        if isinstance(inp, list):
            texts = []
            for item in inp:
                if isinstance(item, dict):
                    if item.get("type") in ("text", "input_text"):
                        texts.append(item.get("text", ""))
                    elif item.get("role") == "user":
                        c = item.get("content")
                        if isinstance(c, str):
                            texts.append(c)
                        elif isinstance(c, list):
                            for part in c:
                                if isinstance(part, dict) and part.get("type") in ("text", "input_text"):
                                    texts.append(part.get("text", ""))
            if texts:
                return " ".join(texts)
    return ""

# API Key 校验：从请求头或 body 取 key，sha256 后与 other.ini 中所有 key 比对
def check_api_key():
    key = None
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        key = auth[7:].strip()
    if not key:
        key = request.headers.get("x-api-key")
    if not key:
        data = request.get_json(silent=True) or {}
        key = data.get("api_key")
    if not key:
        return False
    h = sha256_hex(key)
    cfg = read_other_ini()
    for section, kv in cfg.items():
        if section.startswith("API Key") and kv.get("key") == h:
            return True
    return False

# ---------- 日志 ----------
def write_log(level, status_code, protocol):
    ts = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
    line = f"[{ts}] [{level}] {status_code} {protocol}"
    print(line, flush=True)
    REQUEST_LOGS.append(line)
    if len(REQUEST_LOGS) > 200:
        REQUEST_LOGS[:] = REQUEST_LOGS[-200:]

# ---------- OpenAI Chat Completions ----------
def openai_chat_response(data, content_text):
    return {
        "id": "chatcmpl-test",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": data.get("model", MODEL),
        "choices": [{
            "index": 0,
            "message": {"role": "assistant", "content": content_text},
            "finish_reason": "stop"
        }],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}
    }

def openai_chat_stream(data, content_text):
    model = data.get("model", MODEL)
    chunk_base = {"id": "chatcmpl-test", "object": "chat.completion.chunk", "created": int(time.time()), "model": model}
    chunks = [
        {**chunk_base, "choices": [{"index": 0, "delta": {"role": "assistant", "content": ""}, "finish_reason": None}]},
        {**chunk_base, "choices": [{"index": 0, "delta": {"content": content_text}, "finish_reason": None}]},
        {**chunk_base, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]},
    ]
    for c in chunks:
        yield f"data: {json.dumps(c, ensure_ascii=False)}\n\n"
    yield "data: [DONE]\n\n"

# ---------- OpenAI Responses ----------
def openai_responses_response(data, content_text):
    return {
        "id": "resp_test",
        "object": "response",
        "created_at": int(time.time()),
        "model": data.get("model", MODEL),
        "output": [{
            "id": "msg_test",
            "type": "message",
            "status": "completed",
            "role": "assistant",
            "content": [{"type": "output_text", "text": content_text, "annotations": []}]
        }],
        "status": "completed"
    }

def openai_responses_stream(data, content_text):
    model = data.get("model", MODEL)
    events = [
        {"type": "response.created", "response": {"id": "resp_test", "object": "response", "model": model, "status": "in_progress"}},
        {"type": "response.output_item.added", "output_index": 0, "item": {"id": "msg_test", "type": "message", "status": "in_progress", "role": "assistant", "content": []}},
        {"type": "response.content_part.added", "item_id": "msg_test", "output_index": 0, "content_index": 0, "part": {"type": "output_text", "text": ""}},
        {"type": "response.output_text.delta", "item_id": "msg_test", "output_index": 0, "content_index": 0, "delta": content_text},
        {"type": "response.output_text.done", "item_id": "msg_test", "output_index": 0, "content_index": 0, "text": content_text},
        {"type": "response.completed", "response": {"id": "resp_test", "object": "response", "model": model, "status": "completed"}},
    ]
    for e in events:
        yield f"event: {e['type']}\ndata: {json.dumps(e, ensure_ascii=False)}\n\n"

# ---------- Anthropic Messages ----------
def anthropic_response(data, content_text):
    return {
        "id": "msg_test_001",
        "type": "message",
        "role": "assistant",
        "model": data.get("model", MODEL),
        "content": [{"type": "text", "text": content_text}],
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1}
    }

def anthropic_stream(data, content_text):
    model = data.get("model", MODEL)
    events = [
        ("message_start", {"type": "message_start", "message": {"id": "msg_test_001", "type": "message", "role": "assistant", "content": [], "model": model, "stop_reason": None, "usage": {"input_tokens": 1, "output_tokens": 0}}}),
        ("content_block_start", {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}),
        ("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": content_text}}),
        ("content_block_stop", {"type": "content_block_stop", "index": 0}),
        ("message_delta", {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None}, "usage": {"output_tokens": 1}}),
        ("message_stop", {"type": "message_stop"}),
    ]
    for name, payload in events:
        yield f"event: {name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"

# ---------- Xefex/2.0 ----------
def xefex_flat(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))

def xefex_models_response():
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "agent": "Xenon",
            "protocol": "Xefex/2.0",
            "server": "xfxz",
            "models": [{"id": "xenon-v2.0-flash"}],
            "format": "Xefex-Flat"
        }
    }

def xefex_chat_response(content_text, prompt_tokens=1, completion_tokens=1):
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "agent": "Xenon",
            "protocol": "Xefex/2.0",
            "server": "xfxz",
            "reply": content_text,
            "model": "xenon-v2.0-flash",
            "format": "Xefex-Flat",
            "token": {
                "prompt": prompt_tokens,
                "completion": completion_tokens,
                "total": prompt_tokens + completion_tokens
            }
        }
    }

def xefex_chat_stream(content_text):
    yield "data: " + xefex_flat({"type": "start", "agent": "Xenon", "protocol": "Xefex/2.0", "server": "xfxz", "model": "xenon-v2.0-flash"}) + "\n\n"
    yield "data: " + xefex_flat({"type": "delta", "reply": content_text}) + "\n\n"
    yield "data: " + xefex_flat({"type": "done", "token": {"prompt": 1, "completion": 1, "total": 2}}) + "\n\n"
    yield "data: [DONE]\n\n"

def extract_xefex_user_text(data):
    messages = data.get("messages")
    if messages and isinstance(messages, list):
        for msg in reversed(messages):
            if msg.get("role") == "user":
                content = msg.get("content")
                if isinstance(content, str):
                    return content
                elif isinstance(content, list):
                    texts = []
                    for part in content:
                        if isinstance(part, dict) and part.get("type") in ("text", "input_text"):
                            texts.append(part.get("text", ""))
                    if texts:
                        return " ".join(texts)
    return ""

# ---------- 请求后日志 ----------
@app.after_request
def after_request(response):
    proto = request.environ.get("SERVER_PROTOCOL", "HTTP/1.1")
    code = response.status_code
    if code >= 500:
        level = "错误"
    elif code >= 400:
        level = "警告"
    else:
        level = "普通"
    write_log(level, code, proto)
    return response

# ---------- 路由：根目录与静态资源 ----------
@app.route("/", methods=["GET"])
def root():
    if not GUI_ENABLED:
        return Response('{text:"你要对这个小可爱干嘛?"}', mimetype="application/json")
    return send_from_directory(os.path.join(ASSETS_DIR, "html"), "index.html")

@app.route("/assets/<path:filename>")
def assets(filename):
    return send_from_directory(ASSETS_DIR, filename)

# ---------- 路由：API 接口（全部校验 API Key） ----------
@app.route(f"{API_PREFIX}/chat/completions", methods=["POST"])
def chat_completions():
    if not check_api_key():
        return jsonify({"error": "invalid api key"}), 401
    data = request.get_json(silent=True) or {}
    user_input = extract_user_text(data, "chat")
    content_text = lookup_corpus(user_input)
    add_tokens(estimate_tokens(user_input) + estimate_tokens(content_text))
    if data.get("stream"):
        return Response(openai_chat_stream(data, content_text), mimetype="text/event-stream")
    return jsonify(openai_chat_response(data, content_text))

@app.route(f"{API_PREFIX}/responses", methods=["POST"])
def responses():
    if not check_api_key():
        return jsonify({"error": "invalid api key"}), 401
    data = request.get_json(silent=True) or {}
    user_input = extract_user_text(data, "responses")
    content_text = lookup_corpus(user_input)
    add_tokens(estimate_tokens(user_input) + estimate_tokens(content_text))
    if data.get("stream"):
        return Response(openai_responses_stream(data, content_text), mimetype="text/event-stream")
    return jsonify(openai_responses_response(data, content_text))

@app.route(f"{API_PREFIX}/messages", methods=["POST"])
def messages():
    if not check_api_key():
        return jsonify({"error": "invalid api key"}), 401
    data = request.get_json(silent=True) or {}
    user_input = extract_user_text(data, "anthropic")
    content_text = lookup_corpus(user_input)
    add_tokens(estimate_tokens(user_input) + estimate_tokens(content_text))
    if data.get("stream"):
        return Response(anthropic_stream(data, content_text), mimetype="text/event-stream")
    return jsonify(anthropic_response(data, content_text))

@app.route(f"{API_PREFIX}/models", methods=["GET"])
def models():
    if not check_api_key():
        return jsonify({"error": "invalid api key"}), 401
    return jsonify({"data": [{"id": m, "object": "model", "type": "model"} for m in MODELS]})

@app.route("/v2.0/models", methods=["GET"])
def xefex_models():
    if not check_api_key():
        return Response(xefex_flat({"code": 401, "message": "invalid api key"}), mimetype="application/json", status=401)
    return Response(xefex_flat(xefex_models_response()), mimetype="application/json")

@app.route("/v2.0/protocol/chat", methods=["POST"])
def xefex_chat():
    if not check_api_key():
        return Response(xefex_flat({"code": 401, "message": "invalid api key"}), mimetype="application/json", status=401)
    data = request.get_json(silent=True) or {}
    user_input = extract_xefex_user_text(data)
    content_text = lookup_corpus(user_input)
    add_tokens(estimate_tokens(user_input) + estimate_tokens(content_text))
    if data.get("stream"):
        return Response(xefex_chat_stream(content_text), mimetype="text/event-stream")
    return Response(xefex_flat(xefex_chat_response(content_text)), mimetype="application/json")

# ---------- GUI 接口 ----------
LOGIN_STATE = {"ok": False, "need_change": False}

@app.route("/gui/login", methods=["POST"])
def gui_login():
    data = request.get_json(silent=True) or {}
    u = data.get("username", "")
    p = data.get("password", "")
    cfg = read_other_ini()
    user = cfg.get("User", {})
    if user:
        ok = (u == user.get("Name") and sha256_hex(p) == user.get("password"))
        need_change = False
    else:
        ok = (u == DEFAULT_USER and p == DEFAULT_PASS)
        need_change = True
    if ok:
        LOGIN_STATE["ok"] = True
        LOGIN_STATE["need_change"] = need_change
        return jsonify({"ok": True, "need_change": need_change})
    return jsonify({"ok": False, "error": "用户名或密码错误"})

@app.route("/gui/dashboard", methods=["GET"])
def gui_dashboard():
    return jsonify({"model": MODEL_NAME, "tokens": get_tokens()})

@app.route("/gui/logs", methods=["GET"])
def gui_logs():
    return jsonify({"logs": REQUEST_LOGS[-100:]})

@app.route("/gui/user/update", methods=["POST"])
def gui_user_update():
    data = request.get_json(silent=True) or {}
    name = data.get("name", "").strip()
    password = data.get("password", "")
    cur = data.get("current", "")
    cfg = read_other_ini()
    user = cfg.get("User", {})
    if user:
        if sha256_hex(cur) != user.get("password"):
            return jsonify({"ok": False, "error": "当前密码错误"})
    else:
        if cur != DEFAULT_PASS:
            return jsonify({"ok": False, "error": "当前密码错误"})
    if not name or not password:
        return jsonify({"ok": False, "error": "用户名和密码不能为空"})
    cfg.setdefault("User", {})
    cfg["User"]["Name"] = name
    cfg["User"]["password"] = sha256_hex(password)
    cfg["User"].setdefault("Token", "0")
    write_other_ini(cfg)
    LOGIN_STATE["need_change"] = False
    return jsonify({"ok": True})

@app.route("/gui/key/create", methods=["POST"])
def gui_key_create():
    data = request.get_json(silent=True) or {}
    name = data.get("name", "").strip()
    if not name:
        return jsonify({"ok": False, "error": "名称不能为空"})
    cfg = read_other_ini()
    n = 1
    while f"API Key {n}" in cfg:
        n += 1
    raw_key = "xfxz-" + hashlib.sha256((name + str(time.time())).encode()).hexdigest()[:32]
    key_id = hashlib.sha256(raw_key.encode()).hexdigest()[:8]
    cfg[f"API Key {n}"] = {
        "Name": name,
        "ID": key_id,
        "key": sha256_hex(raw_key),
        "len": str(len(raw_key)),
    }
    write_other_ini(cfg)
    return jsonify({"ok": True, "key": raw_key, "id": key_id})

@app.route("/gui/keys", methods=["GET"])
def gui_keys():
    cfg = read_other_ini()
    keys = []
    for section, kv in cfg.items():
        if section.startswith("API Key"):
            keys.append({
                "name": kv.get("Name", ""),
                "id": kv.get("ID", ""),
                "len": int(kv.get("len", "0") or 0),
            })
    return jsonify({"keys": keys})

@app.route("/gui/key/delete", methods=["POST"])
def gui_key_delete():
    data = request.get_json(silent=True) or {}
    kid = data.get("id", "")
    cfg = read_other_ini()
    to_del = []
    for section, kv in cfg.items():
        if section.startswith("API Key") and kv.get("ID") == kid:
            to_del.append(section)
    for s in to_del:
        del cfg[s]
    write_other_ini(cfg)
    return jsonify({"ok": True})

if __name__ == "__main__":
    if "-reset" in sys.argv and os.path.isfile(OTHER_INI):
        os.remove(OTHER_INI)
        print("已重置 config/other.ini", flush=True)

    TOKEN_USED = get_tokens()
    GUI_MODE = "-gui" in sys.argv

    print(f"语料目录: {CORPUS_DIR}", flush=True)
    print(f"监听地址: http://{HOST}:{PORT}", flush=True)
    pack_model()
    if MODEL_PACK_PATH:
        print(f"模型包: {MODEL_PACK_PATH}", flush=True)
    else:
        print("模型包: 未找到 model/model.json，跳过打包", flush=True)

    if GUI_MODE:
        env = os.environ.copy()
        env["XENON_HOST"] = "127.0.0.1"
        env["XENON_PORT"] = str(PORT)
        gui_py = os.path.join(ASSETS_DIR, "py", "gui.py")
        def launch_gui():
            time.sleep(0.8)
            subprocess.Popen([sys.executable, gui_py], env=env)
        threading.Thread(target=launch_gui, daemon=True).start()

    logging.getLogger('werkzeug').disabled = True
    app.run(host=HOST, port=PORT, threaded=True)