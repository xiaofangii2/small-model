#!/bin/env python3
# ============== 配置 ===============
HOST = "0.0.0.0"
PORT = 17328
API_PREFIX = "/v1"
FALLBACK_TEXT = "服务器繁忙,请稍后再试"

MODEL1 = "xenon-v2.0-flash"

ENABLED_MODELS = [MODEL1]

# ============== 代码 ===============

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

log = logging.getLogger('werkzeug')
log.setLevel(logging.ERROR)
app.logger.disabled = True

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_SRC_DIR = os.path.join(BASE_DIR, "model")
BUILD_MODEL_DIR = os.path.join(BASE_DIR, "build", "model")
CONFIG_DIR = os.path.join(BASE_DIR, "config")
OTHER_INI = os.path.join(CONFIG_DIR, "other.ini")
ASSETS_DIR = os.path.join(BASE_DIR, "assets")

DEFAULT_USER = "xenon"
DEFAULT_PASS = "xenon"

GUI_ENABLED = ("-web" in sys.argv) or ("-gui" in sys.argv)
TOKEN_USED = 0
REQUEST_LOGS = []

LOADED_MODELS = {}
MODEL_ORDER = []

def normalize_text(text):
    if not text:
        return ""
    text = unicodedata.normalize('NFKC', text)
    text = text.lower()
    text = re.sub(r'\s+', '', text)
    text = re.sub(r'[^\w\u4e00-\u9fff]', '', text)
    return text

def sha256_hex(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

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

def write_other_ini(data):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(OTHER_INI, "w", encoding="utf-8") as f:
        for section, kv in data.items():
            f.write(f"[{section}]\n")
            for k, v in kv.items():
                f.write(f"{k}={v}\n")
            f.write("\n")

def get_tokens():
    cfg = read_other_ini()
    user = cfg.get("User", {})
    try:
        return int(user.get("Token", "0") or 0)
    except Exception:
        return 0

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

def spin_line(text, stop_event):
    frames = "|/-\\"
    i = 0
    while not stop_event.is_set():
        sys.stdout.write(f"\r{text} {frames[i % 4]}")
        sys.stdout.flush()
        i += 1
        time.sleep(0.12)

def clear_line():
    sys.stdout.write("\r" + " " * 80 + "\r")
    sys.stdout.flush()

def read_config_entry(model_dir):
    cfg_json = os.path.join(model_dir, "config.json")
    if not os.path.isfile(cfg_json):
        return None
    try:
        with open(cfg_json, "r", encoding="utf-8") as f:
            cfg = json.load(f)
    except Exception:
        return None
    arr = cfg.get("model")
    if isinstance(arr, list) and arr:
        return arr[0]
    return None

def pack_model_dir(model_dir, pack_path):
    os.makedirs(os.path.dirname(pack_path), exist_ok=True)
    with tarfile.open(pack_path, "w:xz") as tar:
        cfg_json = os.path.join(model_dir, "config.json")
        mod_json = os.path.join(model_dir, "model.json")
        if os.path.isfile(cfg_json):
            tar.add(cfg_json, arcname="config.json")
        if os.path.isfile(mod_json):
            tar.add(mod_json, arcname="model.json")
        corpus_dir = os.path.join(model_dir, "corpus")
        if os.path.isdir(corpus_dir):
            for fn in sorted(os.listdir(corpus_dir)):
                full = os.path.join(corpus_dir, fn)
                if os.path.isfile(full):
                    tar.add(full, arcname="corpus/" + fn)

def build_all_models():
    os.makedirs(BUILD_MODEL_DIR, exist_ok=True)
    if not os.path.isdir(MODEL_SRC_DIR):
        return []
    built = []
    for dirname in sorted(os.listdir(MODEL_SRC_DIR)):
        model_dir = os.path.join(MODEL_SRC_DIR, dirname)
        if not os.path.isdir(model_dir):
            continue
        entry = read_config_entry(model_dir)
        if not entry:
            continue
        cid = entry.get("id", dirname)
        if cid not in ENABLED_MODELS:
            continue
        pack_path = os.path.join(BUILD_MODEL_DIR, f"{cid}.model")
        pack_model_dir(model_dir, pack_path)
        built.append((cid, entry, pack_path))
    return built

def load_model_from_pack(model_id, entry, pack_path):
    name = entry.get("name", model_id)
    parameters = entry.get("parameters", "0B")
    moe = entry.get("MoE", False)
    activate = entry.get("activate", "0B")

    corpus_mem = {}
    with tarfile.open(pack_path, "r:xz") as tar:
        for m in tar.getmembers():
            if not m.isfile():
                continue
            if not m.name.startswith("corpus/"):
                continue
            raw_key = m.name[len("corpus/"):]
            if "/" in raw_key:
                continue
            norm_key = normalize_text(raw_key)
            if not norm_key:
                continue
            f = tar.extractfile(m)
            if f is None:
                continue
            corpus_mem[norm_key] = f.read().decode("utf-8")

    LOADED_MODELS[model_id] = {
        "name": name,
        "id": model_id,
        "parameters": parameters,
        "MoE": moe,
        "activate": activate,
        "corpus": corpus_mem,
        "pack_path": pack_path,
    }
    MODEL_ORDER.append(model_id)

def load_all_models():
    os.makedirs(BUILD_MODEL_DIR, exist_ok=True)
    if not os.path.isdir(MODEL_SRC_DIR):
        return
    for dirname in sorted(os.listdir(MODEL_SRC_DIR)):
        model_dir = os.path.join(MODEL_SRC_DIR, dirname)
        if not os.path.isdir(model_dir):
            continue
        entry = read_config_entry(model_dir)
        if not entry:
            continue
        cid = entry.get("id", dirname)
        if cid not in ENABLED_MODELS:
            continue
        pack_path = os.path.join(BUILD_MODEL_DIR, f"{cid}.model")
        if not os.path.isfile(pack_path):
            pack_model_dir(model_dir, pack_path)
        load_model_from_pack(cid, entry, pack_path)

def lookup_corpus(model_id, user_input):
    m = LOADED_MODELS.get(model_id)
    if not m and LOADED_MODELS:
        m = LOADED_MODELS[MODEL_ORDER[0]]
    if not m:
        return FALLBACK_TEXT
    key = normalize_text(user_input)
    if not key:
        return FALLBACK_TEXT
    if key in m["corpus"]:
        return m["corpus"][key]
    for k, v in m["corpus"].items():
        if normalize_text(k) == key:
            return v
    return FALLBACK_TEXT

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

def _skip_tool_obj(obj):
    if not isinstance(obj, dict):
        return False
    if obj.get("role") in ("tool", "function"):
        return True
    if "tool_calls" in obj or "function_call" in obj:
        return True
    if obj.get("type") in ("tool_use", "tool_result", "function_call", "function_response"):
        return True
    return False

def _collect_text(obj):
    texts = []
    if isinstance(obj, str):
        texts.append(obj)
    elif isinstance(obj, dict):
        if _skip_tool_obj(obj):
            return texts
        if obj.get("type") in ("text", "input_text", "output_text") and isinstance(obj.get("text"), str):
            texts.append(obj["text"])
        for k in ("content", "input", "text"):
            if k in obj:
                texts.extend(_collect_text(obj[k]))
        if "messages" in obj:
            texts.extend(_collect_text(obj["messages"]))
    elif isinstance(obj, list):
        for item in obj:
            if isinstance(item, dict):
                if item.get("role") in ("assistant", "tool", "function"):
                    continue
                if _skip_tool_obj(item):
                    continue
            texts.extend(_collect_text(item))
    return texts

def extract_user_text(data, api_type):
    messages = data.get("messages")
    if isinstance(messages, list):
        for msg in reversed(messages):
            if isinstance(msg, dict) and msg.get("role") == "user" and not _skip_tool_obj(msg):
                t = _collect_text(msg)
                if t:
                    return t[-1]
    contents = data.get("contents")
    if isinstance(contents, list):
        for item in reversed(contents):
            if isinstance(item, dict) and item.get("role") == "user":
                t = _collect_text(item)
                if t:
                    return t[-1]
    inp = data.get("input")
    if inp is not None:
        if isinstance(inp, list):
            for item in reversed(inp):
                if isinstance(item, dict) and item.get("role") == "user":
                    t = _collect_text(item)
                    if t:
                        return t[-1]
        t = _collect_text(inp)
        if t:
            return t[-1]
    t = _collect_text(data)
    return t[-1] if t else ""

def extract_xefex_user_text(data):
    return extract_user_text(data, "xefex")

def check_api_key():
    key = None
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        key = auth[7:].strip()
    if not key:
        key = request.headers.get("x-api-key")
    if not key:
        key = request.headers.get("x-goog-api-key")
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

def write_log(level, status_code, ai_proto):
    ts = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())
    line = f"[{ts}] [{level}] {status_code} {ai_proto}"
    print(line, flush=True)
    REQUEST_LOGS.append(line)
    if len(REQUEST_LOGS) > 200:
        REQUEST_LOGS[:] = REQUEST_LOGS[-200:]

def first_model():
    if MODEL_ORDER:
        return MODEL_ORDER[0]
    if ENABLED_MODELS:
        return ENABLED_MODELS[0]
    return "xenon-v2.0-flash"

def openai_chat_response(data, content_text):
    return {
        "id": "chatcmpl-test",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": data.get("model", first_model()),
        "choices": [{
            "index": 0,
            "message": {"role": "assistant", "content": content_text},
            "finish_reason": "stop"
        }],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}
    }

def openai_chat_stream(data, content_text):
    model = data.get("model", first_model())
    chunk_base = {"id": "chatcmpl-test", "object": "chat.completion.chunk", "created": int(time.time()), "model": model}
    chunks = [
        {**chunk_base, "choices": [{"index": 0, "delta": {"role": "assistant", "content": ""}, "finish_reason": None}]},
        {**chunk_base, "choices": [{"index": 0, "delta": {"content": content_text}, "finish_reason": None}]},
        {**chunk_base, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]},
    ]
    for c in chunks:
        yield f"data: {json.dumps(c, ensure_ascii=False)}\n\n"
    yield "data: [DONE]\n\n"

def openai_responses_response(data, content_text):
    return {
        "id": "resp_test",
        "object": "response",
        "created_at": int(time.time()),
        "model": data.get("model", first_model()),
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
    model = data.get("model", first_model())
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

def anthropic_response(data, content_text):
    return {
        "id": "msg_test_001",
        "type": "message",
        "role": "assistant",
        "model": data.get("model", first_model()),
        "content": [{"type": "text", "text": content_text}],
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1}
    }

def anthropic_stream(data, content_text):
    model = data.get("model", first_model())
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

def xefex_flat(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))

def xefex_models_response():
    models = []
    for mid in MODEL_ORDER:
        models.append({"id": mid, "name": LOADED_MODELS[mid]["name"]})
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "agent": "Xenon",
            "protocol": "Xefex/2.0",
            "server": "xfxz",
            "models": models,
            "format": "Xefex-Flat"
        }
    }

def xefex_chat_response(model_id, content_text, prompt_tokens=1, completion_tokens=1):
    return {
        "code": 0,
        "message": "ok",
        "data": {
            "agent": "Xenon",
            "protocol": "Xefex/2.0",
            "server": "xfxz",
            "reply": content_text,
            "model": model_id,
            "format": "Xefex-Flat",
            "token": {
                "prompt": prompt_tokens,
                "completion": completion_tokens,
                "total": prompt_tokens + completion_tokens
            }
        }
    }

def xefex_chat_stream(model_id, content_text):
    yield "data: " + xefex_flat({"type": "start", "agent": "Xenon", "protocol": "Xefex/2.0", "server": "xfxz", "model": model_id}) + "\n\n"
    yield "data: " + xefex_flat({"type": "delta", "reply": content_text}) + "\n\n"
    yield "data: " + xefex_flat({"type": "done", "token": {"prompt": 1, "completion": 1, "total": 2}}) + "\n\n"
    yield "data: [DONE]\n\n"

def gemini_response(model_id, content_text):
    return {
        "candidates": [{
            "content": {"role": "model", "parts": [{"text": content_text}]},
            "finishReason": "STOP",
            "index": 0
        }],
        "usageMetadata": {"promptTokenCount": 1, "candidatesTokenCount": 1, "totalTokenCount": 2},
        "modelVersion": model_id
    }

def gemini_stream(model_id, content_text):
    payload = {
        "candidates": [{
            "content": {"role": "model", "parts": [{"text": content_text}]},
            "finishReason": "STOP",
            "index": 0
        }],
        "usageMetadata": {"promptTokenCount": 1, "candidatesTokenCount": 1, "totalTokenCount": 2},
        "modelVersion": model_id
    }
    yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

@app.after_request
def after_request(response):
    path = request.path
    if path.startswith("/v2.0"):
        ai_proto = "Xefex/2.0"
    elif path.startswith("/v1/messages"):
        ai_proto = "Anthropic Messages"
    elif path.startswith("/v1/responses"):
        ai_proto = "OpenAI Responses"
    elif path.startswith("/v1/chat/completions"):
        ai_proto = "OpenAI Components"
    elif path.startswith("/v1beta") or path.startswith("/v1/models/gemini"):
        ai_proto = "Google Gemini"
    elif path.startswith("/v1"):
        ai_proto = "OpenAI Models"
    else:
        ai_proto = "Web"
    code = response.status_code
    if code >= 500:
        level = "错误"
    elif code >= 400:
        level = "警告"
    else:
        level = "普通"
    write_log(level, code, ai_proto)
    return response

@app.route("/", methods=["GET"])
def root():
    if not GUI_ENABLED:
        return Response('{text:"你要对这个小可爱干嘛?"}', mimetype="application/json")
    return send_from_directory(os.path.join(ASSETS_DIR, "html"), "index.html")

@app.route("/assets/<path:filename>")
def assets(filename):
    return send_from_directory(ASSETS_DIR, filename)

@app.route(f"{API_PREFIX}/chat/completions", methods=["POST"])
def chat_completions():
    if not check_api_key():
        return jsonify({"error": "invalid api key"}), 401
    data = request.get_json(silent=True) or {}
    mid = data.get("model", first_model())
    user_input = extract_user_text(data, "chat")
    content_text = lookup_corpus(mid, user_input)
    add_tokens(estimate_tokens(user_input) + estimate_tokens(content_text))
    if data.get("stream"):
        return Response(openai_chat_stream(data, content_text), mimetype="text/event-stream")
    return jsonify(openai_chat_response(data, content_text))

@app.route(f"{API_PREFIX}/responses", methods=["POST"])
def responses():
    if not check_api_key():
        return jsonify({"error": "invalid api key"}), 401
    data = request.get_json(silent=True) or {}
    mid = data.get("model", first_model())
    user_input = extract_user_text(data, "responses")
    content_text = lookup_corpus(mid, user_input)
    add_tokens(estimate_tokens(user_input) + estimate_tokens(content_text))
    if data.get("stream"):
        return Response(openai_responses_stream(data, content_text), mimetype="text/event-stream")
    return jsonify(openai_responses_response(data, content_text))

@app.route(f"{API_PREFIX}/messages", methods=["POST"])
def messages():
    if not check_api_key():
        return jsonify({"error": "invalid api key"}), 401
    data = request.get_json(silent=True) or {}
    mid = data.get("model", first_model())
    user_input = extract_user_text(data, "anthropic")
    content_text = lookup_corpus(mid, user_input)
    add_tokens(estimate_tokens(user_input) + estimate_tokens(content_text))
    if data.get("stream"):
        return Response(anthropic_stream(data, content_text), mimetype="text/event-stream")
    return jsonify(anthropic_response(data, content_text))

@app.route(f"{API_PREFIX}/models", methods=["GET"])
def models():
    if not check_api_key():
        return jsonify({"error": "invalid api key"}), 401
    data = []
    for mid in MODEL_ORDER:
        data.append({"id": mid, "object": "model", "type": "model", "name": LOADED_MODELS[mid]["name"]})
    return jsonify({"data": data})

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
    mid = data.get("model", first_model())
    user_input = extract_xefex_user_text(data)
    content_text = lookup_corpus(mid, user_input)
    add_tokens(estimate_tokens(user_input) + estimate_tokens(content_text))
    if data.get("stream"):
        return Response(xefex_chat_stream(mid, content_text), mimetype="text/event-stream")
    return Response(xefex_flat(xefex_chat_response(mid, content_text)), mimetype="application/json")

@app.route("/v1beta/models/<path:model_action>", methods=["POST"])
def gemini_generate(model_action):
    if not check_api_key():
        return jsonify({"error": "invalid api key"}), 401
    parts = model_action.split(":")
    model_id = parts[0]
    action = parts[1] if len(parts) > 1 else "generateContent"
    data = request.get_json(silent=True) or {}
    user_input = extract_user_text(data, "gemini")
    content_text = lookup_corpus(model_id, user_input)
    add_tokens(estimate_tokens(user_input) + estimate_tokens(content_text))
    if action.startswith("streamGenerateContent"):
        return Response(gemini_stream(model_id, content_text), mimetype="text/event-stream")
    return jsonify(gemini_response(model_id, content_text))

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
    if MODEL_ORDER:
        default_name = LOADED_MODELS[MODEL_ORDER[0]]["name"]
    else:
        default_name = first_model()
    models = [{"id": mid, "name": LOADED_MODELS[mid]["name"]} for mid in MODEL_ORDER]
    return jsonify({"model": default_name, "tokens": get_tokens(), "models": models})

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

    stop_event = threading.Event()
    t = threading.Thread(target=spin_line, args=("Building model...", stop_event), daemon=True)
    t.start()
    build_all_models()
    time.sleep(3.0)
    stop_event.set()
    t.join(timeout=1)
    clear_line()

    stop_event = threading.Event()
    t = threading.Thread(target=spin_line, args=("Loading model...", stop_event), daemon=True)
    t.start()
    load_all_models()
    time.sleep(3.0)
    stop_event.set()
    t.join(timeout=1)
    sys.stdout.write("\rLoading model...      ok\n")
    sys.stdout.flush()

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