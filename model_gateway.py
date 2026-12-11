"""Text-model transports and safe diagnostics for the local studio."""

import http.client
import json
import re
import socket
import ssl
import threading
from dataclasses import dataclass, field
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


PROVIDERS = {
    "chat": ("OpenAI Chat Completions", "https://api.openai.com/v1"),
    "responses": ("OpenAI Responses", "https://api.openai.com/v1"),
    "anthropic": ("Anthropic Messages", "https://api.anthropic.com/v1"),
    "gemini": ("Gemini generateContent", "https://generativelanguage.googleapis.com/v1beta"),
}
STAGES = {"scene_plan": "拟构图卡 · 请求模型", "scene_detail": "生成场景正文 · 请求模型",
          "model_test": "测试网络连接", "character_proposal": "拟选人物特征"}
LOOPBACK = {"localhost", "127.0.0.1", "::1"}
MAX_REPLY = 2 * 1024 * 1024
SAFE_ID = re.compile(r"^[a-zA-Z0-9_.-]{1,96}$")


class ModelProblem(RuntimeError):
    def __init__(self, code, message, *, stage="", hint="", details=(), status=502, source="", actions=()):
        super().__init__(message)
        self.status = status
        self.diagnostic = {"code": code, "stage": stage, "hint": hint, "details": list(details), "source": source}
        if actions:
            self.diagnostic["actions"] = list(actions)

    def body(self):
        return {"error": str(self), "diagnostic": self.diagnostic}


@dataclass(frozen=True)
class RemoteProfile:
    protocol: str
    base_url: str
    model: str
    api_key: str = field(repr=False)
    structured: bool = True
    max_output: int = 0

    def public(self):
        return {"protocol": self.protocol, "base_url": self.base_url, "model": self.model,
                "has_key": bool(self.api_key), "structured": self.structured, "max_output": self.max_output}


def clean_url(value):
    try:
        url = urlsplit(value.strip())
        port = url.port
    except (AttributeError, ValueError):
        raise ValueError("请填写有效的 API 地址。") from None
    if (not url.hostname or url.username is not None or url.password is not None or url.query or url.fragment
            or re.search(r"\s|\\", url.geturl()) or re.search(r"\s|\\", unquote(url.path))):
        raise ValueError("API 地址应包含域名和路径，API Key 请填在单独的输入框。")
    if not (url.scheme == "https" or (url.scheme == "http" and url.hostname in LOOPBACK)):
        raise ValueError("网络 API 需要 HTTPS。本机 127.0.0.1 或 localhost 可用 HTTP。")
    if port == 0:
        raise ValueError("API 端口必须在 1 到 65535 之间。")
    return url.geturl().rstrip("/")


def wire_schema(schema, protocol):
    result = {}
    for key, value in schema.items():
        if protocol == "anthropic" and key in ("minimum", "maximum"):
            continue
        if key == "properties":
            result[key] = {name: wire_schema(child, protocol) for name, child in value.items()}
        elif key == "items":
            result[key] = wire_schema(value, protocol)
        else:
            result[key] = value
    if "type" not in result and result.get("enum") and all(isinstance(item, str) for item in result["enum"]):
        result["type"] = "string"
    return result


def schema_problems(value, schema, path="$"):
    if "enum" in schema and value not in schema["enum"]:
        yield f"{path} 不在允许值列表内"
        return
    kind = schema.get("type")
    types = {"object": dict, "array": list, "string": str, "boolean": bool, "integer": int, "number": (int, float)}
    if kind in types and not (type(value) in (int, float) if kind == "number" else type(value) is types[kind]):
        names = {"object": "对象", "array": "列表", "string": "文字", "boolean": "布尔值", "integer": "整数", "number": "数字"}
        yield f"{path} 应为{names[kind]}"
        return
    if kind == "object":
        properties = schema.get("properties", {})
        for key in schema.get("required", ()):
            if key not in value:
                yield f"缺少字段 {path}.{key}"
        if schema.get("additionalProperties") is False and any(key not in properties for key in value):
            yield f"{path} 含有未定义字段"
        for key, child in properties.items():
            if key in value:
                yield from schema_problems(value[key], child, f"{path}.{key}")
    elif kind == "array":
        for index, item in enumerate(value):
            yield from schema_problems(item, schema.get("items", {}), f"{path}[{index + 1}]")
    elif kind in ("number", "integer") and (value < schema.get("minimum", value) or value > schema.get("maximum", value)):
        yield f"{path} 超出数值范围"


def request_for(profile, messages, schema, name, tokens):
    endpoint = profile.base_url
    protocol = profile.protocol
    deepseek = urlsplit(endpoint).hostname == "api.deepseek.com"
    limit = profile.max_output or tokens
    offered = wire_schema(schema, protocol)
    system = "\n".join(msg["content"] for msg in messages if msg["role"] == "system")
    turns = [msg for msg in messages if msg["role"] != "system"]
    if not profile.structured or (deepseek and protocol in ("chat", "anthropic")):
        system += "\nReturn only a JSON object matching this JSON Schema, without explanatory text: " + json.dumps(offered, ensure_ascii=False)
    chat_messages = ([{"role": "system", "content": system.strip()}] if system.strip() else []) + turns
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if protocol in ("chat", "responses"):
        if profile.api_key:
            headers["Authorization"] = "Bearer " + profile.api_key
        suffix = "/chat/completions" if protocol == "chat" else "/responses"
        path = urlsplit(endpoint).path
        if not path and urlsplit(endpoint).hostname == "api.openai.com":
            endpoint += "/v1"
        endpoint += suffix if not endpoint.endswith(suffix) else ""
        fmt = {"type": "json_schema", "name": name, "strict": True, "schema": offered}
        if protocol == "chat":
            opt = "max_completion_tokens" if urlsplit(endpoint).hostname == "api.openai.com" else "max_tokens"
            payload = {"model": profile.model, "messages": chat_messages, "stream": False, opt: limit}
            if deepseek:
                payload["thinking"] = {"type": "disabled"}
                if profile.structured:
                    payload["response_format"] = {"type": "json_object"}
            elif profile.structured:
                payload["response_format"] = {"type": "json_schema", "json_schema": {k: v for k, v in fmt.items() if k != "type"}}
            return endpoint, headers, payload
        payload = {"model": profile.model, "input": turns, "max_output_tokens": max(limit, 16), "store": False}
        if deepseek:
            payload["reasoning"] = {"effort": "none"}
        if system.strip():
            payload["instructions"] = system.strip()
        if profile.structured:
            payload["text"] = {"format": fmt}
        return endpoint, headers, payload
    if protocol == "anthropic":
        if profile.api_key:
            headers["x-api-key"] = profile.api_key
        headers["anthropic-version"] = "2023-06-01"
        path = urlsplit(endpoint).path
        if not path or (deepseek and path == "/anthropic"):
            endpoint += "/v1"
        endpoint += "/messages" if not endpoint.endswith("/messages") else ""
        payload = {"model": profile.model, "messages": turns, "max_tokens": limit}
        if system.strip():
            payload["system"] = system.strip()
        if deepseek:
            payload["thinking"] = {"type": "disabled"}
        elif profile.structured:
            payload["output_config"] = {"format": {"type": "json_schema", "schema": offered}}
        return endpoint, headers, payload

    if profile.api_key:
        headers["x-goog-api-key"] = profile.api_key
    if not urlsplit(endpoint).path:
        endpoint += "/v1beta"
    if not endpoint.endswith(":generateContent"):
        model = quote(profile.model.removeprefix("models/"), safe="-._")
        endpoint += ("" if endpoint.endswith("/models") else "/models") + "/" + model + ":generateContent"
    options = {"maxOutputTokens": limit}
    if profile.structured:
        options.update(responseMimeType="application/json", responseJsonSchema=offered)
    payload = {"contents": [{"role": "model" if msg["role"] == "assistant" else "user",
                              "parts": [{"text": msg["content"]}]} for msg in turns], "generationConfig": options}
    if system.strip():
        payload["systemInstruction"] = {"parts": [{"text": system.strip()}]}
    return endpoint, headers, payload


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def transport(url, headers, payload, timeout=155):
    handlers = [NoRedirect()]
    if urlsplit(url).hostname in LOOPBACK:
        handlers.append(ProxyHandler({}))
    request = Request(url, json.dumps(payload, ensure_ascii=False).encode(), headers=headers, method="POST")
    try:
        response = build_opener(*handlers).open(request, timeout=timeout)
    except HTTPError as error:
        response = error
    with response:
        return response.status if hasattr(response, "status") else response.code, response.headers, response.read(MAX_REPLY + 1)


def upstream_problem(status, headers, data, profile, context):
    provider_error = data.get("error", {})
    if not isinstance(provider_error, dict):
        provider_error = {}
    token = provider_error.get("code") or provider_error.get("type") or provider_error.get("status") or ""
    marker = str(token).lower() + " " + str(provider_error.get("message", "")).lower()[:1000]
    code, message, hint = "upstream_http", "模型服务拒绝了请求。", "检查协议、API 地址和模型 ID 是否对应。"
    if 300 <= status < 400:
        code, message, hint = "redirect", "API 地址返回了重定向。", "填写提供方给出的最终 API 地址。"
    elif status in (401, 403):
        code, message, hint = "authentication", "模型服务拒绝鉴权或账号权限不足。", "检查 API Key、项目权限或模型授权。"
    elif status == 402 or any(term in marker for term in ("insufficient_quota", "billing", "quota_exceeded", "credit balance")):
        code, message, hint = "quota", "模型 API 额度或余额不足。", "检查服务商账号的 API 额度、付费状态或配额。"
    elif status == 429:
        code, message, hint = "rate_limit", "模型 API 请求受到限流。", "稍后重试，或在服务商处检查并发和速率限制。"
    elif status == 404 or "model_not_found" in marker:
        code, message, hint = "endpoint_or_model", "API 路径或模型未找到。", "核对接口协议、Base URL 和模型 ID。"
    elif status == 413 or any(term in marker for term in ("context_length", "context window", "too many tokens", "prompt is too long")):
        code, message, hint = "context_length", "模型请求超过输入或上下文限制。", "缩短这次场景描述，或改用上下文更大的模型。"
    elif status in (400, 422) and any(term in marker for term in ("json_schema", "response_format", "structured output", "responsejsonschema", "output_config")):
        code, message, hint = "schema_unsupported", "服务不接受当前结构化输出参数。", "在模型设置中取消勾选「启用服务商的 JSON 输出模式」，然后再试一次。"
    elif status in (408, 504):
        code, message, hint = "upstream_timeout", "模型服务处理超时。", "缩短本次输入或输出预算，稍等后重试。"
    elif status >= 500:
        code, message, hint = "upstream_unavailable", "模型服务暂时不可用。", "稍后再试，或手动切回本地 Qwen。"
    details = [f"服务返回 HTTP {status}"]
    request_id = headers.get("x-request-id") or headers.get("request-id") or ""
    for label, value in (("服务代码", token), ("请求 ID", request_id)):
        if (isinstance(value, str) and SAFE_ID.fullmatch(value)
                and not (profile.api_key and profile.api_key in value)
                and not value.lower().startswith(("sk-", "AIza".lower(), "bearer"))):
            details.append(f"{label} {value}")
    return ModelProblem(code, message, hint=hint, details=details, **context)


def model_text(data, protocol, context):
    reason = ""
    text = ""
    if protocol == "chat":
        choices = data.get("choices", [])
        if isinstance(choices, list) and choices and isinstance(choices[0], dict):
            first = choices[0]
            reason = first.get("finish_reason", "")
            message = first.get("message") or {}
            if isinstance(message, dict):
                refusal = message.get("refusal")
                if refusal:
                    reason = "refusal"
                text = message.get("content")
    elif protocol == "anthropic":
        reason = data.get("stop_reason", "")
        blocks = data.get("content") or []
        text = "\n".join(block["text"] for block in blocks if isinstance(block, dict)
                         and block.get("type") == "text" and isinstance(block.get("text"), str))
    elif protocol == "responses":
        reason = (data.get("incomplete_details") or {}).get("reason", "") if data.get("status") == "incomplete" else ""
        if data.get("status") in ("failed", "cancelled"):
            raise ModelProblem("response_failed", "模型服务返回了失败状态。", hint="检查服务商控制台，或换同协议的模型。", **context)
        blocks = [block for item in data.get("output", []) if isinstance(item, dict) and item.get("type") == "message"
                  for block in item.get("content", []) if isinstance(block, dict)]
        if any(block.get("type") == "refusal" for block in blocks):
            reason = "refusal"
        text = "\n".join(block["text"] for block in blocks if block.get("type") == "output_text" and isinstance(block.get("text"), str))
    else:
        candidates = data.get("candidates") or []
        if candidates and isinstance(candidates[0], dict):
            first = candidates[0]
            reason = first.get("finishReason", "")
            parts = (first.get("content") or {}).get("parts", [])
            text = "\n".join(part["text"] for part in parts if isinstance(part, dict)
                             and not part.get("thought") and isinstance(part.get("text"), str))
        else:
            reason = (data.get("promptFeedback") or {}).get("blockReason", "")
    if str(reason).lower() in ("length", "max_tokens", "max_output_tokens"):
        raise ModelProblem("output_truncated", "模型输出达到 token 上限，返回内容被截断。",
                           hint="尝试缩短说明或提高网络模型设置里的输出预算。", **context)
    if str(reason).lower() in ("refusal", "content_filter", "safety", "blocklist", "prohibited_content", "recitation", "spii", "other"):
        raise ModelProblem("output_blocked", "模型服务未提供可用内容。",
                           hint="检查服务商返回的安全或输出规则，调整场景描述后重试。", **context)
    if not isinstance(text, str) or not text.strip():
        raise ModelProblem("empty_output", "模型服务返回了空正文或不匹配的响应格式。",
                           hint="检查模型是否为文本生成模型、协议是否正确，或先运行连接测试。", **context)
    return text.strip()


def complete(profile, messages, name, schema, tokens, *, local=False, sender=transport):
    endpoint, headers, payload = request_for(profile, messages, schema, name, tokens)
    if local:
        payload["temperature"] = 0.22
    context = {"stage": STAGES.get(name, "生成提示词 · 请求模型"),
               "source": "本机 Qwen" if local else PROVIDERS[profile.protocol][0]}
    try:
        status, reply_headers, body = sender(endpoint, headers, payload)
    except (OSError, http.client.HTTPException, ValueError) as error:
        reason = error.reason if isinstance(error, URLError) else error
        if isinstance(reason, (TimeoutError, socket.timeout)):
            raise ModelProblem("connection_timeout", "等待模型响应超时。", hint="重试或缩短本次描述。", status=504, **context) from None
        if isinstance(reason, ssl.SSLError):
            raise ModelProblem("tls", "连接的 HTTPS 证书或 TLS 验证失败。", hint="核对 API 域名与证书。", **context) from None
        if isinstance(reason, socket.gaierror):
            raise ModelProblem("dns", "无法解析模型 API 域名。", hint="检查 Base URL 和网络连接。", **context) from None
        raise ModelProblem("connection", "连接不到模型服务。", status=503,
                           hint="本机模式下检查 Qwen 是否就绪；网络模式下检查地址、网络或代理。", **context) from None
    if len(body) > MAX_REPLY:
        raise ModelProblem("response_size", "模型服务的响应超过可处理大小。", **context)
    try:
        data = json.loads(body)
    except (ValueError, UnicodeError):
        data = None
    if not 200 <= status < 300:
        raise upstream_problem(status, reply_headers, data if isinstance(data, dict) else {}, profile, context)
    if not isinstance(data, dict):
        raise ModelProblem("response_format", "API 响应不是预期的 JSON 对象。",
                           hint="检查是否填成了网页地址，或所选协议与实际接口不同。", **context)
    try:
        text = model_text(data, profile.protocol, context)
    except (AttributeError, KeyError, TypeError):
        raise ModelProblem("response_format", "API 响应结构与所选协议不符。",
                           hint="核对 Chat Completions、Responses、Messages 或 Gemini 协议。", **context) from None
    fenced = re.fullmatch(r"\x60{3}(?:json)?\s*\n(.*?)\n?\x60{3}", text, re.S | re.I)
    try:
        value = json.loads(fenced[1] if fenced else text)
    except json.JSONDecodeError as error:
        raise ModelProblem("invalid_model_json", "模型正文不是有效的 JSON。",
                           details=[f"解析失败位置：第 {error.lineno} 行，第 {error.colno} 列"],
                           hint="可先测试连接。若服务支持，启用原生 JSON Schema；否则可换更擅长结构化输出的模型。", **context) from None
    errors = []
    for issue in schema_problems(value, schema):
        errors.append(issue)
        if len(errors) == 8:
            break
    if errors:
        raise ModelProblem("model_fields", "模型输出缺少必需字段或字段格式不符。",
                           details=errors, hint="重试，或改用支持结构化输出的模型。", **context)
    return value


class ModelSettings:
    def __init__(self):
        self.lock = threading.Lock()
        self.profile = None
        self.mode = "local"

    def status(self):
        with self.lock:
            return {"mode": self.mode, "profile": self.profile.public() if self.profile else None}

    def active(self):
        with self.lock:
            return self.profile if self.mode == "remote" else None

    def candidate(self, data):
        protocol = data.get("protocol")
        if not isinstance(protocol, str) or protocol not in PROVIDERS:
            raise ValueError("请选择一种 API 协议。")
        endpoint = clean_url(data.get("base_url", ""))
        model = data.get("model", "")
        key = data.get("api_key", "")
        max_output = data.get("max_output", 0)
        if not isinstance(model, str) or not re.fullmatch(r"[\w./:@-]{1,180}", model.strip(), flags=re.ASCII):
            raise ValueError("请填写服务商提供的准确模型 ID。")
        if not isinstance(key, str) or len(key) > 4096 or re.search(r"[^\x20-\x7e]", key):
            raise ValueError("API Key 格式有误，请去除换行或不可见字符。")
        if type(max_output) is not int or not (max_output == 0 or 64 <= max_output <= 65536):
            raise ValueError("输出预算可留空，或填写 64 到 65536 之间的整数。")
        key = key.strip()
        with self.lock:
            if not key and self.profile and (self.profile.protocol, self.profile.base_url) == (protocol, endpoint):
                key = self.profile.api_key
        if not key and urlsplit(endpoint).hostname not in LOOPBACK:
            raise ValueError("请填写该网络服务的 API Key。更换地址或协议需要重新填写。")
        if len(key) >= 8 and key in unquote(endpoint):
            raise ValueError("API 地址里包含了 API Key，请只保留域名和接口路径。")
        return RemoteProfile(protocol, endpoint, model.strip(), key, data.get("structured") is not False, max_output)

    def configure(self, data):
        mode = data.get("mode")
        if mode == "remote":
            candidate = self.candidate(data)
            with self.lock:
                self.profile, self.mode = candidate, mode
        elif mode in ("local", "clear"):
            with self.lock:
                self.mode = "local"
                if mode == "clear":
                    self.profile = None
        else:
            raise ValueError("请选择本机或网络模型。")
        return self.status()
