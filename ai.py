#!/bin/env python3.14
# ============== 配置 ===============
HOST = "0.0.0.0"
PORT = 8080
API_PREFIX = "/v1"
FIXED_TEXT = "测试"

MODEL1 = "claude-sonnet-5.5"
MODEL2 = "claude-opus-5.5"
MODEL3 = "gpt-5.5"
MODELS = [MODEL1, MODEL2, MODEL3]

import json
import time
from flask import Flask, request, Response, jsonify

app = Flask(__name__)

# ---------- OpenAI Chat Completions ----------
def openai_chat_response(data):
    return {
        "id": "chatcmpl-test",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": data.get("model", MODEL1),
        "choices": [{
            "index": 0,
            "message": {"role": "assistant", "content": FIXED_TEXT},
            "finish_reason": "stop"
        }],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}
    }

def openai_chat_stream(data):
    model = data.get("model", MODEL1)
    chunk_base = {"id": "chatcmpl-test", "object": "chat.completion.chunk", "created": int(time.time()), "model": model}
    chunks = [
        {**chunk_base, "choices": [{"index": 0, "delta": {"role": "assistant", "content": ""}, "finish_reason": None}]},
        {**chunk_base, "choices": [{"index": 0, "delta": {"content": FIXED_TEXT}, "finish_reason": None}]},
        {**chunk_base, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]},
    ]
    for c in chunks:
        yield f"data: {json.dumps(c, ensure_ascii=False)}\n\n"
    yield "data: [DONE]\n\n"

# ---------- OpenAI Responses ----------
def openai_responses_response(data):
    return {
        "id": "resp_test",
        "object": "response",
        "created_at": int(time.time()),
        "model": data.get("model", MODEL1),
        "output": [{
            "id": "msg_test",
            "type": "message",
            "status": "completed",
            "role": "assistant",
            "content": [{"type": "output_text", "text": FIXED_TEXT, "annotations": []}]
        }],
        "status": "completed"
    }

def openai_responses_stream(data):
    model = data.get("model", MODEL1)
    events = [
        {"type": "response.created", "response": {"id": "resp_test", "object": "response", "model": model, "status": "in_progress"}},
        {"type": "response.output_item.added", "output_index": 0, "item": {"id": "msg_test", "type": "message", "status": "in_progress", "role": "assistant", "content": []}},
        {"type": "response.content_part.added", "item_id": "msg_test", "output_index": 0, "content_index": 0, "part": {"type": "output_text", "text": ""}},
        {"type": "response.output_text.delta", "item_id": "msg_test", "output_index": 0, "content_index": 0, "delta": FIXED_TEXT},
        {"type": "response.output_text.done", "item_id": "msg_test", "output_index": 0, "content_index": 0, "text": FIXED_TEXT},
        {"type": "response.completed", "response": {"id": "resp_test", "object": "response", "model": model, "status": "completed"}},
    ]
    for e in events:
        yield f"event: {e['type']}\ndata: {json.dumps(e, ensure_ascii=False)}\n\n"

# ---------- Anthropic Messages ----------
def anthropic_response(data):
    return {
        "id": "msg_test_001",
        "type": "message",
        "role": "assistant",
        "model": data.get("model", MODEL1),
        "content": [{"type": "text", "text": FIXED_TEXT}],
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1}
    }

def anthropic_stream(data):
    model = data.get("model", MODEL1)
    events = [
        ("message_start", {"type": "message_start", "message": {"id": "msg_test_001", "type": "message", "role": "assistant", "content": [], "model": model, "stop_reason": None, "usage": {"input_tokens": 1, "output_tokens": 0}}}),
        ("content_block_start", {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}),
        ("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": FIXED_TEXT}}),
        ("content_block_stop", {"type": "content_block_stop", "index": 0}),
        ("message_delta", {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None}, "usage": {"output_tokens": 1}}),
        ("message_stop", {"type": "message_stop"}),
    ]
    for name, payload in events:
        yield f"event: {name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"

# ---------- 路由 ----------
@app.route(f"{API_PREFIX}/chat/completions", methods=["POST"])
def chat_completions():
    data = request.get_json(silent=True) or {}
    if data.get("stream"):
        return Response(openai_chat_stream(data), mimetype="text/event-stream")
    return jsonify(openai_chat_response(data))

@app.route(f"{API_PREFIX}/responses", methods=["POST"])
def responses():
    data = request.get_json(silent=True) or {}
    if data.get("stream"):
        return Response(openai_responses_stream(data), mimetype="text/event-stream")
    return jsonify(openai_responses_response(data))

@app.route(f"{API_PREFIX}/messages", methods=["POST"])
def messages():
    data = request.get_json(silent=True) or {}
    if data.get("stream"):
        return Response(anthropic_stream(data), mimetype="text/event-stream")
    return jsonify(anthropic_response(data))

@app.route(f"{API_PREFIX}/models", methods=["GET"])
def models():
    return jsonify({"data": [{"id": m, "object": "model", "type": "model"} for m in MODELS]})

if __name__ == "__main__":
    app.run(host=HOST, port=PORT, threaded=True)