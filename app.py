#!/bin/env python3
# ============== 配置 ===============
HOST = "0.0.0.0"
PORT = 17328
API_PREFIX = "/v1"
FALLBACK_TEXT = "服务器繁忙,请稍后再试"

MODEL = "xiaofangii2/xenon-v1.1-flash:1214"
MODELS = [MODEL]

import json
import time
import os
import re
import tarfile
import unicodedata
import logging
from flask import Flask, request, Response, jsonify

app = Flask(__name__)

# 关闭 Flask/werkzeug 默认日志
log = logging.getLogger('werkzeug')
log.setLevel(logging.ERROR)
app.logger.disabled = True

# 脚本所在目录 / model 目录 / 语料目录
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(BASE_DIR, "model")
CORPUS_DIR = os.path.join(MODEL_DIR, "corpus")
MODEL_JSON = os.path.join(MODEL_DIR, "model.json")

# 打包后的模型文件路径（启动后确定）
MODEL_PACK_PATH = None
# 从 model.json 读出的模型名
MODEL_NAME = "xenon-v1.1-flash"

# 归一化文本：不区分大小写、不区分中英文标点、不区分空格（直接移除标点，不做映射）
def normalize_text(text):
    if not text:
        return ""
    text = unicodedata.normalize('NFKC', text)
    text = text.lower()
    text = re.sub(r'\s+', '', text)
    text = re.sub(r'[^\w\u4e00-\u9fff]', '', text)
    return text

# 启动时检查 model.json，打包 model/ 目录为 <模型名>.model
def pack_model():
    global MODEL_PACK_PATH, MODEL_NAME
    if not os.path.isfile(MODEL_JSON):
        return
    try:
        with open(MODEL_JSON, "r", encoding="utf-8") as f:
            meta = json.load(f)
    except Exception:
        return
    name = meta.get("model") or "xenon-v1.1-flash"
    MODEL_NAME = name
    pack_path = os.path.join(BASE_DIR, name + ".model")
    # tar.xz 格式，后缀 .model
    with tarfile.open(pack_path, "w:xz") as tar:
        tar.add(MODEL_DIR, arcname="model")
    MODEL_PACK_PATH = pack_path

# 查表：优先从打包文件 xenon-v1.1-flash.model 里的 model/corpus/<key> 读取
# 找不到返回兜底文本，不创建不写入文件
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

# 从请求体中提取用户输入文本（OpenAI / Anthropic 格式）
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

# ---------- 日志 ----------
def write_log(level, status_code, protocol):
    ts = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
    print(f"[{ts}] [{level}] {status_code} {protocol}", flush=True)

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

# ---------- Xefex/1.1 ----------
# 压缩形态：去掉所有缩进和换行，一行传输
def xefex_flat(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))

def xefex_models_response():
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "agent": "Xenon",
            "protocol": "Xefex/1.1",
            "server": "xfxz",
            "models": [{"id": "xenon-v1.1-flash:1214b"}],
            "format": "Xefex-Flat"
        }
    }

def xefex_chat_response(content_text, prompt_tokens=1, completion_tokens=1):
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "agent": "Xenon",
            "protocol": "Xefex/1.1",
            "server": "xfxz",
            "reply": content_text,
            "model": "xenon-v1.1-flash:1214b",
            "format": "Xefex-Flat",
            "token": {
                "prompt": prompt_tokens,
                "completion": completion_tokens,
                "total": prompt_tokens + completion_tokens
            }
        }
    }

def xefex_chat_stream(content_text):
    # 流式：逐块输出 Xefex-Flat 一行一个 JSON，最后 [DONE]
    yield "data: " + xefex_flat({"type": "start", "agent": "Xenon", "protocol": "Xefex/1.1", "server": "xfxz", "model": "xenon-v1.1-flash:1214b"}) + "\n\n"
    yield "data: " + xefex_flat({"type": "delta", "reply": content_text}) + "\n\n"
    yield "data: " + xefex_flat({"type": "done", "token": {"prompt": 1, "completion": 1, "total": 2}}) + "\n\n"
    yield "data: [DONE]\n\n"

# 从 Xefex 请求中提取用户输入：取 messages 中最后一条 role=user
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

# ---------- 路由：根目录 ----------
@app.route("/", methods=["GET"])
def root():
    return Response('{text:"你要对这个小可爱干嘛?"}', mimetype="application/json")

# ---------- 路由：原有三协议 ----------
@app.route(f"{API_PREFIX}/chat/completions", methods=["POST"])
def chat_completions():
    data = request.get_json(silent=True) or {}
    user_input = extract_user_text(data, "chat")
    content_text = lookup_corpus(user_input)
    if data.get("stream"):
        return Response(openai_chat_stream(data, content_text), mimetype="text/event-stream")
    return jsonify(openai_chat_response(data, content_text))

@app.route(f"{API_PREFIX}/responses", methods=["POST"])
def responses():
    data = request.get_json(silent=True) or {}
    user_input = extract_user_text(data, "responses")
    content_text = lookup_corpus(user_input)
    if data.get("stream"):
        return Response(openai_responses_stream(data, content_text), mimetype="text/event-stream")
    return jsonify(openai_responses_response(data, content_text))

@app.route(f"{API_PREFIX}/messages", methods=["POST"])
def messages():
    data = request.get_json(silent=True) or {}
    user_input = extract_user_text(data, "anthropic")
    content_text = lookup_corpus(user_input)
    if data.get("stream"):
        return Response(anthropic_stream(data, content_text), mimetype="text/event-stream")
    return jsonify(anthropic_response(data, content_text))

@app.route(f"{API_PREFIX}/models", methods=["GET"])
def models():
    return jsonify({"data": [{"id": m, "object": "model", "type": "model"} for m in MODELS]})

# ---------- 路由：Xefex/1.1 ----------
@app.route("/v1.1/models", methods=["GET"])
def xefex_models():
    return Response(xefex_flat(xefex_models_response()), mimetype="application/json")

@app.route("/v1.1/protocol/chat", methods=["POST"])
def xefex_chat():
    data = request.get_json(silent=True) or {}
    user_input = extract_xefex_user_text(data)
    content_text = lookup_corpus(user_input)
    if data.get("stream"):
        return Response(xefex_chat_stream(content_text), mimetype="text/event-stream")
    return Response(xefex_flat(xefex_chat_response(content_text)), mimetype="application/json")

if __name__ == "__main__":
    print(f"语料目录: {CORPUS_DIR}", flush=True)
    print(f"监听地址: http://{HOST}:{PORT}", flush=True)
    # 检查 model.json 并打包
    pack_model()
    if MODEL_PACK_PATH:
        print(f"模型包: {MODEL_PACK_PATH}", flush=True)
    else:
        print("模型包: 未找到 model/model.json，跳过打包", flush=True)
    logging.getLogger('werkzeug').disabled = True
    app.run(host=HOST, port=PORT, threaded=True)