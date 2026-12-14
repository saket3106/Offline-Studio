"""Opt-in local API for coding tools: chat-completions (/v1) and Ollama-style (/api) on 127.0.0.1 only.

Owner 2026-12-14: "Add a strictly OFF-by-default setting that binds a 127.0.0.1-only OpenAI (/v1/chat/completions) and
Ollama-compatible endpoint so external coding tools can use our engine safely when enabled."

Safety, in order:
- Off unless Settings > Desktop & startup > Local API is on (config local_api is True); nothing listens otherwise.
- The socket binds 127.0.0.1, never 0.0.0.0, so other devices on the network cannot connect.
- A request whose Host is not this PC's loopback name is refused (a web page using DNS rebinding sends its own name).
- A request that carries an Origin header is refused, and no CORS header is ever sent: a web page open in a browser
  cannot drive the model, while coding tools (which send no Origin) can.
- Answers come from the model the app already has (EngineManager.chat_completion), so they queue behind the app's own
  answers on the same GPU lease, with no tools: the API can only produce text. Chat content is never logged.
Only the Python standard library is used."""
from __future__ import annotations

import json
import logging
import socket
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

logger = logging.getLogger("offline_gpt.local_api")

HOST = "127.0.0.1"
DEFAULT_PORT = 11434          # where coding tools look for an Ollama-style server
FALLBACK_PORT = 11435         # used when 11434 is taken (Ollama itself running)
MAX_BODY = 8 * 1024 * 1024
MAX_WAITING = 3               # requests generating or queued at once; more get 503
MAX_TOKENS = 8192
LOOPBACK_NAMES = {"127.0.0.1", "localhost", "[::1]"}
OLLAMA_COMPAT_VERSION = "0.6.0"  # tools check /api/version before using an Ollama-style server


class ApiError(Exception):
    def __init__(self, status, message, kind="invalid_request_error"):
        super().__init__(message)
        self.status, self.message, self.kind = status, message, kind


def _text(content):
    """OpenAI content (a string or a list of parts) as plain text; pictures are refused."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict) and part.get("type") in ("text", "input_text"):
                parts.append(str(part.get("text") or ""))
            elif isinstance(part, dict) and part.get("type") in ("image_url", "input_image", "image"):
                raise ApiError(400, "Pictures are not supported on the local API; send text only.")
        return "".join(parts)
    raise ApiError(400, "Message content must be text.")


def chat_messages(raw, *, ollama=False):
    if not isinstance(raw, list) or not raw:
        raise ApiError(400, "messages must be a non-empty list.")
    out = []
    for item in raw[:400]:
        if not isinstance(item, dict):
            raise ApiError(400, "Each message must be an object with role and content.")
        role = str(item.get("role") or "")
        if role == "developer":
            role = "system"
        if role in ("tool", "function") or item.get("tool_calls"):
            raise ApiError(400, "Tool calling is not available on the local API; send plain chat messages.")
        if role not in ("system", "user", "assistant"):
            raise ApiError(400, f"Unsupported message role: {role[:20] or 'none'}.")
        if ollama and item.get("images"):
            raise ApiError(400, "Pictures are not supported on the local API; send text only.")
        out.append({"role": role, "content": _text(item.get("content"))})
    if not any(m["role"] == "user" and m["content"].strip() for m in out):
        raise ApiError(400, "Send at least one user message with text.")
    return out


def _number(value, default, low, high, kind=float):
    if value is None:
        return default
    try:
        number = kind(value)
    except (TypeError, ValueError):
        raise ApiError(400, "A sampling option is not a number.")
    return max(low, min(high, number))


def sampling(body, *, ollama=False):
    options = body.get("options") if ollama and isinstance(body.get("options"), dict) else {}
    source = options if ollama else body
    if body.get("tools") or body.get("functions"):
        raise ApiError(400, "Tool calling is not available on the local API; send plain chat messages.")
    limit = source.get("num_predict") if ollama else (body.get("max_completion_tokens") or body.get("max_tokens"))
    if ollama and limit is not None and _number(limit, 0, -1, MAX_TOKENS, int) < 0:
        limit = None  # Ollama's -1 means no limit; the app's cap applies
    return {"max_tokens": _number(limit, 2048, 1, MAX_TOKENS, int),
            "temperature": _number(source.get("temperature"), 0.6, 0.0, 2.0),
            "top_p": _number(source.get("top_p"), None, 0.0, 1.0) if source.get("top_p") is not None else None}


def _iso(ts=None):
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(ts or time.time())) + "Z"


class _Server(ThreadingHTTPServer):
    # HTTPServer sets SO_REUSEADDR, which on Windows lets a second program bind a port already in use and take its
    # connections. The API's port is held exclusively instead, so a taken port fails and the fallback is used.
    allow_reuse_address = False
    daemon_threads = True

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def __init__(self, *args, **kwargs):
        self._connections = set()
        self._connections_lock = threading.Lock()
        super().__init__(*args, **kwargs)

    # A tool keeps its connection open between requests; shutdown() only stops new connections, so those are tracked
    # and closed when the API is turned off (found on the installed app: a kept-alive connection was still answered).
    def process_request(self, request, client_address):
        with self._connections_lock:
            self._connections.add(request)
        super().process_request(request, client_address)

    def shutdown_request(self, request):
        with self._connections_lock:
            self._connections.discard(request)
        super().shutdown_request(request)

    def close_connections(self):
        with self._connections_lock:
            open_now = list(self._connections)
        for request in open_now:
            try:
                request.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def handle_error(self, request, client_address):
        # socketserver prints a full traceback to stderr for every tool that simply hangs up; that is normal here.
        error = sys.exc_info()[1]
        if isinstance(error, (ConnectionError, TimeoutError)):
            return
        logger.warning("Local API request failed", exc_info=True)


class LocalApi:
    """answer(messages, on_token, cancel_event, **sampling) -> dict(text, prompt_tokens, completion_tokens, finish).
    model() -> dict(id, context, architecture, size)."""

    def __init__(self, answer, model, port=DEFAULT_PORT):
        self.answer, self.model = answer, model
        self.port = DEFAULT_PORT if port is None else int(port)  # 0 = any free port (tests)
        self.server = None
        self.thread = None
        self.error = ""
        self.requests = 0
        self._slots = threading.BoundedSemaphore(MAX_WAITING)
        self._active = set()
        self._lock = threading.Lock()

    @property
    def running(self):
        return self.server is not None

    @property
    def url(self):
        return f"http://{HOST}:{self.server.server_address[1]}" if self.server else ""

    def start(self):
        if self.server is not None:
            return self
        self.error = ""
        tried = [self.port] + ([FALLBACK_PORT] if self.port == DEFAULT_PORT else [])
        for port in tried:
            try:
                server = _Server((HOST, port), _handler(self))
            except OSError as exc:
                self.error = f"Port {port} is in use" + (" (Ollama may be running)" if port == DEFAULT_PORT else "") + f": {exc.strerror or exc}."
                continue
            self.server, self.error = server, ""
            self.thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.25}, name="local-api", daemon=True)
            self.thread.start()
            logger.info("Local API listening on %s", self.url)
            return self
        logger.warning("Local API could not start: %s", self.error)
        return self

    def stop(self):
        server, self.server = self.server, None
        with self._lock:
            for event in list(self._active):
                event.set()
        if server is not None:
            try:
                server.shutdown()
                server.server_close()
                server.close_connections()
            except Exception:
                logger.debug("Local API stop", exc_info=True)
            logger.info("Local API stopped")

    def status(self):
        return {"running": self.running, "url": self.url, "error": self.error, "requests": self.requests}

    # One generation, shared by both styles. emit(text) streams visible text; it may be None.
    def generate(self, messages, options, emit=None):
        if not self._slots.acquire(blocking=False):
            raise ApiError(503, "The local model is busy with other requests; retry shortly.", "server_busy")
        cancel = threading.Event()
        with self._lock:
            self._active.add(cancel)
            self.requests += 1
        parts = []

        def on_token(text):
            if not text or cancel.is_set():
                return
            parts.append(text)
            if emit is not None:
                try:
                    emit(text)
                except OSError:  # the tool went away: stop generating for it
                    cancel.set()
        try:
            result = self.answer(messages, on_token, cancel, **options) or {}
        except Exception as exc:
            if cancel.is_set():
                raise ApiError(499, "Cancelled.", "cancelled")
            logger.warning("Local API answer failed: %s", type(exc).__name__)
            raise ApiError(500, str(exc)[:300] or "The local model could not answer.", "server_error")
        finally:
            with self._lock:
                self._active.discard(cancel)
            self._slots.release()
        text = "".join(parts) if parts else str(result.get("text") or "")
        return {"text": text, "prompt_tokens": int(result.get("prompt_tokens") or 0),
                "completion_tokens": int(result.get("completion_tokens") or 0),
                "finish": "length" if result.get("finish") == "length" else "stop"}


def _handler(api):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "OfflineStudioLocalAPI"
        sys_version = ""

        def log_message(self, *_args):  # requests are counted, never logged with content
            return

        # ---- plumbing
        def _guard(self):
            host = str(self.headers.get("Host") or "").strip().lower()
            name = host.rsplit(":", 1)[0] if not host.startswith("[") else host.split("]")[0] + "]"
            if name not in LOOPBACK_NAMES:
                raise ApiError(403, "The local API answers only requests addressed to 127.0.0.1 or localhost.", "forbidden")
            if self.headers.get("Origin") is not None:
                raise ApiError(403, "Web pages cannot use the local API; call it from an app on this PC.", "forbidden")

        def _send(self, status, payload, content_type="application/json"):
            data = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            if self.close_connection:
                self.send_header("Connection", "close")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        def _error(self, err):
            if err.status == 499:
                self.close_connection = True
                return
            self._drop_unread_body()
            self._send(err.status, {"error": {"message": err.message, "type": err.kind}} if not self.path.startswith("/api/")
                       else {"error": err.message})

        def _drop_unread_body(self):
            """A refusal can come before the body is read. Left on a kept-alive connection, that body would be read
            as the next request (found on the installed app: the tool's next call got 501), and closing a socket
            with unread data resets it on Windows, which can lose the reply. So a body of a sane size is read and
            dropped; anything else ends the connection."""
            if getattr(self, "_body_done", True):
                return
            self._body_done = True
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            if self.headers.get("Transfer-Encoding") or not 0 <= length <= MAX_BODY:
                self.close_connection = True
                return
            try:
                self.rfile.read(length)
            except OSError:
                self.close_connection = True

        def _body(self):
            self._body_done = True
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                raise ApiError(400, "Content-Length is not a number.")
            if self.headers.get("Transfer-Encoding"):
                raise ApiError(411, "Send the request body with a Content-Length.")
            if length > MAX_BODY:
                raise ApiError(413, "The request is too large.")
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
            except ValueError:
                raise ApiError(400, "The request body is not JSON.")
            if not isinstance(body, dict):
                raise ApiError(400, "The request body must be a JSON object.")
            return body

        def _start_stream(self, content_type):
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()

        def _chunk(self, data):
            raw = data.encode("utf-8")
            self.wfile.write(f"{len(raw):x}\r\n".encode() + raw + b"\r\n")
            self.wfile.flush()

        def _end_stream(self):
            try:
                self.wfile.write(b"0\r\n\r\n")
                self.wfile.flush()
            except OSError:
                self.close_connection = True

        def _dispatch(self, routes):
            self._body_done = False
            try:
                if not api.running:  # turned off while this connection was still open
                    self.close_connection = True
                    raise ApiError(503, "The local API is off.", "unavailable")
                self._guard()
                route = routes.get(self.path.split("?", 1)[0].rstrip("/") or "/")
                if route is None:
                    raise ApiError(404, f"No such endpoint: {self.path.split('?', 1)[0][:80]}", "not_found")
                route()
            except ApiError as err:
                self._error(err)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                self.close_connection = True
            except Exception:
                logger.warning("Local API request failed", exc_info=True)
                try:
                    self._error(ApiError(500, "The local API hit an internal error.", "server_error"))
                except OSError:
                    self.close_connection = True

        def do_GET(self):
            self._dispatch({"/": self._root, "/v1/models": self._models, "/api/tags": self._tags,
                            "/api/version": self._version, "/api/ps": self._ps})

        def do_HEAD(self):
            self._dispatch({"/": self._root})

        def do_POST(self):
            self._dispatch({"/v1/chat/completions": self._chat_completions, "/api/chat": self._ollama_chat,
                            "/api/generate": self._ollama_generate, "/api/show": self._show})

        def do_OPTIONS(self):  # no CORS preflight is ever approved
            self._dispatch({})

        do_PUT = do_DELETE = do_PATCH = do_OPTIONS

        # ---- model listings
        def _model(self):
            info = api.model() or {}
            if not info.get("id"):
                raise ApiError(503, "No chat model is chosen in Offline Studio yet.", "no_model")
            return info

        def _root(self):
            self._send(200, b"Offline Studio local API is running", "text/plain; charset=utf-8")

        def _version(self):
            self._send(200, {"version": OLLAMA_COMPAT_VERSION})

        def _models(self):
            info = self._model()
            self._send(200, {"object": "list", "data": [{"id": info["id"], "object": "model", "created": int(time.time()), "owned_by": "offline-studio"}]})

        def _ollama_entry(self, info):
            return {"name": info["id"], "model": info["id"], "modified_at": _iso(), "size": int(info.get("size") or 0),
                    "digest": "", "details": {"format": "gguf", "family": info.get("architecture") or "", "families": [info.get("architecture") or ""],
                                              "parameter_size": "", "quantization_level": ""}}

        def _tags(self):
            self._send(200, {"models": [self._ollama_entry(self._model())]})

        def _ps(self):
            info = api.model() or {}
            self._send(200, {"models": [self._ollama_entry(info)] if info.get("id") and info.get("loaded") else []})

        def _show(self):
            self._body()
            info = self._model()
            arch = info.get("architecture") or "llama"
            self._send(200, {"modelfile": "", "parameters": "", "template": "", "details": self._ollama_entry(info)["details"],
                             "model_info": {"general.architecture": arch, f"{arch}.context_length": int(info.get("context") or 0)},
                             "capabilities": ["completion"]})

        # ---- generation
        def _chat_completions(self):
            body = self._body()
            messages, options = chat_messages(body.get("messages")), sampling(body)
            model = self._model()["id"]
            ident, created = "chatcmpl-" + uuid.uuid4().hex[:24], int(time.time())
            if not body.get("stream"):
                out = api.generate(messages, options)
                self._send(200, {"id": ident, "object": "chat.completion", "created": created, "model": model,
                                 "choices": [{"index": 0, "message": {"role": "assistant", "content": out["text"]}, "finish_reason": out["finish"]}],
                                 "usage": {"prompt_tokens": out["prompt_tokens"], "completion_tokens": out["completion_tokens"],
                                           "total_tokens": out["prompt_tokens"] + out["completion_tokens"]}})
                return

            def event(delta, finish=None, **extra):
                return "data: " + json.dumps({"id": ident, "object": "chat.completion.chunk", "created": created, "model": model,
                                              "choices": [{"index": 0, "delta": delta, "finish_reason": finish}], **extra}) + "\n\n"
            self._start_stream("text/event-stream")
            self._chunk(event({"role": "assistant", "content": ""}))
            try:
                out = api.generate(messages, options, emit=lambda text: self._chunk(event({"content": text})))
            except ApiError as err:
                if err.status != 499:
                    self._chunk("data: " + json.dumps({"error": {"message": err.message, "type": err.kind}}) + "\n\n")
                    self._end_stream()
                else:
                    self.close_connection = True
                return
            usage = {"usage": {"prompt_tokens": out["prompt_tokens"], "completion_tokens": out["completion_tokens"],
                               "total_tokens": out["prompt_tokens"] + out["completion_tokens"]}} if (body.get("stream_options") or {}).get("include_usage") else {}
            self._chunk(event({}, out["finish"], **usage))
            self._chunk("data: [DONE]\n\n")
            self._end_stream()

        def _ollama(self, messages, body, field):
            options = sampling(body, ollama=True)
            model = self._model()["id"]
            started = time.monotonic()

            def line(text, done=False, out=None):
                row = {"model": model, "created_at": _iso(), "done": done}
                row.update({"message": {"role": "assistant", "content": text}} if field == "message" else {"response": text})
                if done:
                    row.update({"done_reason": out["finish"], "total_duration": int((time.monotonic() - started) * 1e9),
                                "prompt_eval_count": out["prompt_tokens"], "eval_count": out["completion_tokens"]})
                return json.dumps(row) + "\n"
            if body.get("stream") is False:
                out = api.generate(messages, options)
                self._send(200, json.loads(line(out["text"], True, out)))
                return
            self._start_stream("application/x-ndjson")
            try:
                out = api.generate(messages, options, emit=lambda text: self._chunk(line(text)))
            except ApiError as err:
                if err.status != 499:
                    self._chunk(json.dumps({"error": err.message}) + "\n")
                    self._end_stream()
                else:
                    self.close_connection = True
                return
            self._chunk(line("", True, out))
            self._end_stream()

        def _ollama_chat(self):
            body = self._body()
            self._ollama(chat_messages(body.get("messages"), ollama=True), body, "message")

        def _ollama_generate(self):
            body = self._body()
            if body.get("images"):
                raise ApiError(400, "Pictures are not supported on the local API; send text only.")
            prompt = str(body.get("prompt") or "")
            if not prompt.strip():
                raise ApiError(400, "prompt must be non-empty text.")
            messages = ([{"role": "system", "content": str(body["system"])}] if body.get("system") else []) + [{"role": "user", "content": prompt}]
            self._ollama(messages, body, "response")

    return Handler
