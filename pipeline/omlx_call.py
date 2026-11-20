"""
omlx_call.py — Inference wrapper with OMLX + direct MLX backends.
==================================================================
Authority: CONSTITUTION.md C1, C8, C9, C21 (Swappable Infrastructure)

Features:
  - temp=0.0 ENFORCED on every call (R7)
  - Two backends: OMLX (HTTP) and MLX (direct, speculative decoding)
  - Auto JSON repair on output
  - Timeout handling + retry (OMLX), eager loading (MLX)
  - Dispatch controlled by MAXWELL_INFERENCE_BACKEND env var or config

Usage:
    from pipeline.omlx_call import call_omlx, call_omlx_json

    text = call_omlx("Extract principles from: ...", model="Qwen3-Coder-30B-A3B-Instruct-MLX-4bit")
    data = call_omlx_json("Return JSON: {...}", model="Qwen3-Coder-30B-A3B-Instruct-MLX-4bit")

Backend selection:
    MAXWELL_INFERENCE_BACKEND=mlx   → direct MLX with speculative decoding
    MAXWELL_INFERENCE_BACKEND=omlx  → OMLX HTTP server (default)

Generator ≠ Verifier (R5): Use Qwen3-Coder-30B for generation, gpt-oss-20b for classification/verification.
"""

import gzip
import http.client
import json
import os as _os
import socket
import threading
import time
import urllib.parse

import requests

from pipeline.json_fixer import parse_json_robust, repair_json
from pipeline.pipeline_paths import (
    GEN_MAX_TOKENS,
    GEN_MODEL,
    GEN_TEMPERATURE,
    OMLX_API_KEY,
    OMLX_CB_COOLDOWN_SECONDS,
    OMLX_CB_ENABLED,
    OMLX_CB_FAILURE_THRESHOLD,
    OMLX_CB_FAILURE_THRESHOLD_FLOOR,
    OMLX_COLD_RELOAD_DELAY,
    OMLX_DEFAULT_TIMEOUT,
    OMLX_JSON_RETRY_MAX_TOKENS,
    OMLX_MAX_RETRIES,
    OMLX_READ_TIMEOUT,
    OMLX_RETRY_DELAY,
    OMLX_URL,
    OMLX_WALL_CLOCK_DEADLINE,
    OMLX_WEDGE_RECOVERY_SLEEP,
    VERIFY_CHAT_TEMPLATE_KWARGS,
    VERIFY_MODEL,
    VERIFY_REASONING_OFF_MODELS,
    VERIFY_THINKING_BUDGET,
    VERIFY_THINKING_OFF_MODELS,
)

# ── Constants (T0.2: de-hardcoded — sourced from pipeline_config.yaml) ────
DEFAULT_TIMEOUT: int = OMLX_DEFAULT_TIMEOUT     # seconds (from config)
MAX_RETRIES: int = OMLX_MAX_RETRIES             # (from config)
RETRY_DELAY: int = OMLX_RETRY_DELAY             # seconds (from config)
COLD_RELOAD_DELAY: int = OMLX_COLD_RELOAD_DELAY  # D2301: reasoning-model cold reload wait (from config)
READ_TIMEOUT: int = OMLX_READ_TIMEOUT            # BUG-224: per-read socket timeout (from config)
WEDGE_RECOVERY_SLEEP: int = OMLX_WEDGE_RECOVERY_SLEEP  # BUG-224: recovery sleep after a mid-response wedge (from config)
WALL_CLOCK_DEADLINE: int = OMLX_WALL_CLOCK_DEADLINE  # BUG-658: TOTAL wall-clock deadline per request — SSE keepalive resets the per-read timer, so a (connect, read) tuple alone can hang forever

# temp=0.0 — NEVER override (R7)
TEMPERATURE: float = GEN_TEMPERATURE            # 0.0 from config
# R7 ASSERTED, NOT ASSUMED (R5 review 2026-11-20). The comment above has said "NEVER override" since the module
# was written and nothing enforced it: the value is READ from
# config/pipeline_config.yaml#models.generator.temperature, so a config edit — or a copied config — silently turns
# this module into a non-zero generator while every record it writes still carries R14 provenance that says it was
# a temp=0.0 generation. A stamped provenance that can be false is worse than no stamp. It is an IRON RULE, so it
# fails at import, before a single token is generated (C16).
if float(TEMPERATURE) != 0.0:
    raise RuntimeError(
        f"R7 VIOLATION: pipeline.omlx_call was configured with temperature={TEMPERATURE!r} "
        f"(config/pipeline_config.yaml#models.generator.temperature). Every generation in this repository runs at "
        f"temp=0.0; a non-zero value makes the stamped provenance false and the corpus unreproducible. "
        f"Refusing to import.")

# D2367/BUG-132: sentinel distinguishing "use global budget" (param omitted) from
# an explicit per-call budget (incl. explicit None = no cap). Lets the merged
# CRIBS call and focused-depth call set independent thinking_budget values.
_UNSET = object()

CHAT_ENDPOINT = f"{OMLX_URL}/v1/chat/completions"


class WallClockTimeout(RuntimeError):
    """BUG-658: total wall-clock deadline exceeded (SSE keepalive defeated the read timeout)."""


class _HTTPReply:
    """The four things a caller reads off a response, and nothing else (BUG-1609).

    This is NOT a ``requests.Response`` and that is deliberate: the cancel has to be able to
    reach the SOCKET, which means this module owns the connection instead of a pool that
    cannot see connections already checked out. The surface is exactly what the one call site
    uses (``raise_for_status``, ``json``, and — through the HTTPError the first of them raises —
    ``status_code`` and ``text``), so the transport can change without the caller noticing.
    """

    def __init__(self, status_code: int, body: bytes, headers: dict, url: str) -> None:
        self.status_code = status_code
        self.headers = headers
        self.url = url
        encoding = (headers.get("content-encoding") or "").lower()
        self._body = gzip.decompress(body) if "gzip" in encoding and body else body

    @property
    def text(self) -> str:
        """The body as text. ``replace`` because a truncated multibyte char is not a crash."""
        return self._body.decode("utf-8", "replace")

    def json(self) -> object:
        """Parse the body. Raises ``json.JSONDecodeError`` like requests does."""
        return json.loads(self.text)

    def raise_for_status(self) -> None:
        """Raise ``requests.exceptions.HTTPError`` on 4xx/5xx, carrying THIS object as ``.response``.

        The type is requests' even though the transport is not: ``call_omlx`` already branches on
        ``except requests.exceptions.HTTPError`` and reads ``e.response.status_code`` / ``.text``,
        and a transport swap must not change which retries happen (C21: swappable, not different).
        """
        if self.status_code >= 400:
            raise requests.exceptions.HTTPError(
                f"{self.status_code} response from {self.url}", response=self)  # type: ignore[arg-type]


def _post_once(
    payload: dict,
    headers: dict,
    connect_timeout: int,
    read_timeout: int,
    box: dict,
) -> _HTTPReply:
    """One POST over a connection THIS FUNCTION OWNS, with requests' exception vocabulary.

    ``box["conn"]`` is published before the connect so the wall-clock guard can reach the socket
    even if the request is wedged before the handshake completes.

    The exceptions are translated on purpose: ``call_omlx`` distinguishes a read stall (wait the
    long wedge-recovery sleep) from a refused connection (short backoff) from a 4xx (do not retry
    at all). Raising bare ``socket.timeout`` here would collapse three policies into one generic
    ``except Exception``, which is a behaviour change wearing a refactor's clothes.
    """
    parts = urllib.parse.urlsplit(CHAT_ENDPOINT)
    host = parts.hostname or "127.0.0.1"
    port = parts.port or (443 if parts.scheme == "https" else 80)
    path = parts.path or "/"
    conn_cls = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
    conn = conn_cls(host, port, timeout=connect_timeout)
    box["conn"] = conn
    connected = False
    try:
        conn.connect()
        connected = True
        if conn.sock is not None:
            conn.sock.settimeout(read_timeout)      # BUG-224: the READ bound, separate from connect
        body = json.dumps(payload).encode("utf-8")
        send_headers = {
            "Content-Type": "application/json",
            "Content-Length": str(len(body)),
            # BUG-1609: ask for identity so the stdlib never has to guess at a codec. gzip is
            # still handled in _HTTPReply because a server may ignore this, and a JSON parse
            # failure on a compressed body would look exactly like a model defect.
            "Accept-Encoding": "identity",
        }
        send_headers.update(headers or {})
        conn.request("POST", path, body=body, headers=send_headers)
        resp = conn.getresponse()
        raw = resp.read()
        reply = _HTTPReply(resp.status, raw, {k.lower(): v for k, v in resp.getheaders()}, CHAT_ENDPOINT)
        return reply
    except TimeoutError as exc:                     # socket.timeout is an alias since 3.10
        if connected:
            raise requests.exceptions.ReadTimeout(str(exc)) from exc
        raise requests.exceptions.ConnectTimeout(str(exc)) from exc
    except (OSError, http.client.HTTPException) as exc:
        raise requests.exceptions.ConnectionError(f"{type(exc).__name__}: {exc}") from exc
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001 - a close that fails must never mask the real error
            pass


def _cancel(box: dict) -> bool:
    """Close the socket that is generating. Returns True when a socket was actually reached.

    BUG-1609, MEASURED: ``requests.Session.close()`` clears the ADAPTER'S POOL, and a connection
    checked out for an in-flight request is not in the pool — so closing the session closed
    nothing and the engine kept decoding for a client that was gone (1,249 burn slices on the
    cancel path against 1,248 on the abandon path). ``shutdown(SHUT_RDWR)`` is what makes the
    peer see EOF, which is what makes it stop.
    """
    conn = box.get("conn")
    if conn is None:
        return False
    sock = getattr(conn, "sock", None)
    reached = False
    if sock is not None:
        try:
            sock.shutdown(socket.SHUT_RDWR)
            reached = True
        except OSError:
            reached = False
    try:
        conn.close()
    except Exception:  # noqa: BLE001
        pass
    return reached


def _post_with_wall_clock(
    payload: dict,
    headers: dict,
    connect_timeout: int,
    read_timeout: int,
    wall_clock_deadline: int,
) -> _HTTPReply:
    """POST under a TOTAL wall-clock deadline (BUG-658), with a cancel that reaches the socket (BUG-1609).

    ``requests.post(timeout=(connect, read))`` bounds only the *between-byte* read gap. OMLX
    ``sse_keepalive_mode: 'chunk'`` emits periodic keepalive bytes, which resets the read timer
    forever — a wedged server hangs the request with no total deadline. So the POST runs on a
    daemon thread and ``join(timeout=wall_clock_deadline)`` returns control even while keepalive
    bytes arrive. On expiry the SOCKET is shut down, so the engine stops generating for a client
    that is no longer reading: abandoning the thread alone kept the socket open, and closing a
    ``requests.Session`` did not close it either (BUG-1609, measured with a control pair).
    """
    holder: dict = {}
    box: dict = {}

    def _target() -> None:
        try:
            holder["resp"] = _post_once(payload, headers, connect_timeout, read_timeout, box)
        except BaseException as e:  # noqa: BLE001 - re-raised in the caller, never swallowed here
            holder["err"] = e

    t = threading.Thread(target=_target, daemon=True, name="omlx-wall-clock")
    t.start()
    t.join(timeout=wall_clock_deadline)
    if t.is_alive():
        reached = _cancel(box)
        raise WallClockTimeout(
            f"total wall-clock deadline ({wall_clock_deadline}s) exceeded — "
            "SSE keepalive defeated the per-read timeout (BUG-658); "
            f"{'socket shut down' if reached else 'no socket to shut down'} to cancel the "
            "in-flight generation (BUG-1609)"
        )
    if "err" in holder:
        # Preserve the real transport error instead of a KeyError on a dead thread.
        raise holder["err"]
    return holder["resp"]


# ── Circuit breaker (D2187, P1-3) ────────────────────────────────────────
class CircuitBreaker:
    """Fail-fast guard for OMLX HTTP calls.

    States:
      CLOSED    — normal operation (calls allowed, failures counted)
      OPEN      — threshold exceeded; calls refused for cooldown window
      HALF_OPEN — cooldown elapsed; exactly one probe call allowed

    A single success resets to CLOSED. A probe failure re-opens.
    Prevents hammering a dead OMLX server for the duration of a long
    Stage 2 run (~1,100 extraction calls).
    """

    def __init__(self, failure_threshold: int, cooldown_seconds: float) -> None:
        self._threshold: int = max(1, failure_threshold)
        self._cooldown: float = max(1.0, cooldown_seconds)
        self._consecutive_failures: int = 0
        self._open_until: float = 0.0
        self._state: str = "CLOSED"
        self._lock: threading.Lock = threading.Lock()  # D2211: thread safety for ThreadPoolExecutor

    @property
    def state(self) -> str:
        """Current breaker state: CLOSED | OPEN | HALF_OPEN."""
        if self._state == "OPEN" and time.time() >= self._open_until:
            self._state = "HALF_OPEN"
        return self._state

    def allow_request(self) -> bool:
        """True if a request may proceed; False = fast-fail (breaker OPEN)."""
        with self._lock:
            return self.state != "OPEN"

    def record_success(self) -> None:
        """Successful call — reset failure count, close breaker."""
        with self._lock:
            self._consecutive_failures = 0
            self._state = "CLOSED"

    def record_failure(self) -> None:
        """Failed call — count toward threshold; trip breaker when reached."""
        with self._lock:
            self._consecutive_failures += 1
            if self._state == "HALF_OPEN":
                # Canonical: probe failure re-opens immediately (no repeated probes)
                self._state = "OPEN"
                self._open_until = time.time() + self._cooldown
            elif self._consecutive_failures >= self._threshold:
                self._state = "OPEN"
                self._open_until = time.time() + self._cooldown


# Module-level singleton (process-wide state survives across calls)
_breaker = CircuitBreaker(max(OMLX_CB_FAILURE_THRESHOLD, OMLX_CB_FAILURE_THRESHOLD_FLOOR), OMLX_CB_COOLDOWN_SECONDS)


class CircuitOpenError(RuntimeError):
    """Raised when the OMLX circuit breaker is OPEN (fast-fail)."""


class DecodePolicyError(RuntimeError):
    """The engine's decode settings are not the declared ones, so the tokens are not the declared tokens.

    BUG-1448/D-3465. Raised at the FIRST call in a process, before any generation, and re-raised by
    `pipeline.stage2_engine.call_llm` (never swallowed as an LLM failure) - a retry loop over a settings
    mismatch would spend a day retrying a condition that cannot clear.
    """

# ── Backend selection ─────────────────────────────────────────────────────
_INFERENCE_BACKEND = _os.environ.get("MAXWELL_INFERENCE_BACKEND", "omlx")

# ── Decode-policy assertion (BUG-1448/D-3465) ─────────────────────────────
# ONE read of the engine settings per process, at the FIRST OMLX call, and a refusal if they are not the
# declared ones. THIS CHOKEPOINT IS THE POINT: every stage that generates (S2 extraction, the S4 merged
# classifier, the S5 judge, every eval harness) comes through here, so a setting that changes the tokens is
# asserted once for the whole tree instead of being re-implemented at each entry point - and a stage that
# forgets to check cannot exist. The check is skipped when the caller is not generating (the direct MLX
# backend has no oMLX cache to misconfigure).
_POLICY_STATE: dict[str, bool] = {"checked": False}


def _assert_decode_policy_once() -> None:
    """Assert the declared engine decode policy on the first OMLX call of this process.

    Wrapped rather than inlined so the single-call cost is one dict lookup: the settings file is read
    once and a mismatch raises `DecodePolicyError` (a terminal condition, distinct from a call failure).
    """
    if _POLICY_STATE["checked"]:
        return
    from pipeline.engine_policy import (
        assert_decode_policy,  # noqa: PLC0415 - deferred: keeps the import off non-OMLX paths
    )

    try:
        assert_decode_policy()
    except RuntimeError as exc:
        raise DecodePolicyError(str(exc)) from exc
    _POLICY_STATE["checked"] = True

# ── MLX backend (lazy-loaded) ─────────────────────────────────────────────
_mlx_providers: dict[str, object] = {}  # model_name → MLXInferenceProvider

# Draft model pairings for speculative decoding (1.5-2× speedup)
# D2176: Qwen3.x models CANNOT use Qwen2.5 draft models — speculative decoding
# requires byte-for-byte tokenizer parity. Qwen2.5 and Qwen3 have different
# tokenizers. Using mismatched draft/target pairs causes 99% draft rejection
# (destroying the speedup) and risks incoherent token generation.
# Fix: disable speculative decoding for Qwen3.x until Qwen3 draft models exist.
# For models where a same-family draft IS available, the mapping remains.
_MLX_DRAFT_MODELS: dict[str, str] = {
    # Qwen3.x — NO compatible draft model yet (Qwen2.5 has different tokenizer)
    # "Qwen3.6-35B-A3B-4bit": "mlx-community/Qwen2.5-0.5B-Instruct-4bit",  # DISABLED D2176
    # "Qwen3-Coder-30B-A3B-Instruct-MLX-4bit": "mlx-community/Qwen2.5-0.5B-Instruct-4bit",  # DISABLED D2176
    "gemma-4-E4B-it-MLX-4bit": "mlx-community/gemma-2-2b-it-4bit",
}

# Short name → HF path mapping (add mlx-community/ prefix if not present)
def _mlx_model_path(model_name: str) -> str:
    """Map short OMLX model names to MLX paths.

    D2208: Check local OMLX model directory first (~/.omlx/models/)
    before falling back to HuggingFace Hub. OMLX stores models locally
    and HF downloads fail without internet or token.
    """
    import os as _os
    if model_name.startswith("mlx-community/"):
        return model_name

    # Check local OMLX model directory first
    local_base = _os.path.expanduser("~/.omlx/models")
    local_path = _os.path.join(local_base, model_name)
    if _os.path.isdir(local_path) and _os.path.isfile(_os.path.join(local_path, "config.json")):
        return local_path

    # Try alternative local paths (some models use different naming)
    if _os.path.isdir(local_base):
        for entry in _os.listdir(local_base):
            entry_path = _os.path.join(local_base, entry)
            if _os.path.isdir(entry_path) and model_name in entry:
                if _os.path.isfile(_os.path.join(entry_path, "config.json")):
                    return entry_path

    # Fallback: HF Hub
    return f"mlx-community/{model_name}"


def _get_mlx_provider(model_name: str):
    """Get or create MLX provider for a model (with draft model for speed)."""
    if model_name not in _mlx_providers:
        from pipeline.providers.mlx_provider import MLXInferenceProvider

        mlx_path = _mlx_model_path(model_name)
        draft_path = _MLX_DRAFT_MODELS.get(model_name)

        _mlx_providers[model_name] = MLXInferenceProvider(
            model_name=mlx_path,
            draft_model_name=draft_path,
        )
    return _mlx_providers[model_name]


def _call_mlx(prompt: str, model: str, system: str = "", max_tokens: int = 2048) -> str:
    """Direct MLX inference (no HTTP, speculative decoding)."""
    provider = _get_mlx_provider(model)
    result = provider.generate(
        prompt=prompt,
        system=system,
        max_tokens=max_tokens,
        temperature=0.0,
    )
    return result.text.strip()


def _call_mlx_json(prompt: str, model: str, system: str = "", max_tokens: int = 2048) -> dict:
    """Direct MLX JSON inference with auto-repair.

    D2178: Removed repair_fn= kwarg — parse_json_robust does not accept it.
    Instead, call repair_json as a pre-processing step before parsing.
    """
    raw = _call_mlx(prompt, model, system, max_tokens)
    try:
        return parse_json_robust(raw)
    except (json.JSONDecodeError, ValueError):
        # Fallback: repair then parse
        repaired = repair_json(raw)
        return json.loads(repaired)


def call_omlx(
    prompt: str,
    model: str = GEN_MODEL,
    system: str | None = None,
    max_tokens: int = GEN_MAX_TOKENS,
    timeout: int = DEFAULT_TIMEOUT,
    response_format: dict | None = None,
    thinking_budget: int | None = _UNSET,
) -> str:
    """Call inference backend (OMLX HTTP or MLX direct) and return text.

    Dispatch is controlled by MAXWELL_INFERENCE_BACKEND env var:
      - 'mlx'  → direct MLX with speculative decoding (1.5-2× faster)
      - 'omlx' → OMLX HTTP server (default)

    Args:
        prompt: The user prompt.
        model: Model name (default: GEN_MODEL from pipeline_config.yaml).
        system: Optional system message.
        max_tokens: Max tokens to generate.
        timeout: Request timeout in seconds (OMLX only).

    Returns:
        Generated text string.

    Raises:
        RuntimeError: After MAX_RETRIES failed attempts.
    """
    if _INFERENCE_BACKEND == "mlx":
        return _call_mlx(prompt, model, system or "", max_tokens)
    # BUG-1448/D-3465: BEFORE the first byte is generated, the engine settings that change the tokens are
    # asserted. A refusal here costs one settings read; the alternative is ~86 h of a corpus no re-run can
    # settle, because the KV cache moved the prose and nothing recorded which policy produced it.
    _assert_decode_policy_once()
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    headers = {
        "Authorization": f"Bearer {OMLX_API_KEY}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": model,
        "messages": messages,
        "temperature": TEMPERATURE,
        "max_tokens": max_tokens,
    }
    if response_format is not None:
        payload["response_format"] = response_format
    # D2359: reduce GPT-OSS chain-of-thought (reasoning models only).
    # Top-level reasoning_effort/enable_thinking are SILENTLY DROPPED by oMLX
    # (pydantic extra='ignore'). Correct levers: chat_template_kwargs (dict)
    # and thinking_budget (int). System prefix "Reasoning: low" is applied by callers.
    if model in VERIFY_REASONING_OFF_MODELS:
        if VERIFY_CHAT_TEMPLATE_KWARGS:
            payload["chat_template_kwargs"] = VERIFY_CHAT_TEMPLATE_KWARGS
        # D2367/BUG-132: per-call budget override. Omitted -> global merged-call
        # budget; explicit value (incl. None) -> this call's own cap.
        if thinking_budget is _UNSET:
            thinking_budget = VERIFY_THINKING_BUDGET
        if thinking_budget is not None:
            payload["thinking_budget"] = thinking_budget
    # Qwen-family candidates (config: verifier.thinking_off_models). PARITY with
    # tools/model_eval_suite.py — bench and production must share ONE lever, or a model is
    # measured under a setting it will never run under (the divergence class that made
    # BUG-262's toolcalling rows meaningless). chat_template_kwargs only: no Harmony prefix,
    # no thinking_budget.
    if model in VERIFY_THINKING_OFF_MODELS and VERIFY_CHAT_TEMPLATE_KWARGS:
        payload.setdefault("chat_template_kwargs", VERIFY_CHAT_TEMPLATE_KWARGS)

    last_error = None
    # D2187: Circuit breaker fast-fail (skip retry loop when OPEN)
    if OMLX_CB_ENABLED and not _breaker.allow_request():
        raise CircuitOpenError(
            f"OMLX circuit breaker {_breaker.state} — "
            f"{_breaker._threshold} consecutive failures; "
            f"cooldown until {_breaker._open_until:.0f} (epoch s). "
            f"Check OMLX at {OMLX_URL}."
        )
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            # BUG-224: `timeout` as a single int applies to BOTH connect and read,
            # so a wedged server that trickles bytes (decode collapse) never trips
            # the read deadline — the call "hangs beyond the requests timeout".
            # A (connect, read) tuple bounds the READ separately: a server that
            # stalls mid-response (no byte for READ_TIMEOUT) now trips fast instead
            # of holding the request open for the full `timeout`.
            resp = _post_with_wall_clock(payload, headers, timeout, READ_TIMEOUT, WALL_CLOCK_DEADLINE)
            resp.raise_for_status()
            data = resp.json()
            msg = data["choices"][0]["message"]
            content = msg.get("content")
            # C23/Resilience: reasoning models (GPT-OSS) occasionally return only
            # reasoning_content during cold reload despite "Reasoning: low" (D2359).
            # Treat as retryable (KeyError-style) instead of crashing.
            if content is None:
                raise KeyError("content missing from message (reasoning-model cold reload?)")
            if OMLX_CB_ENABLED:
                _breaker.record_success()
            return content.strip()
        except requests.exceptions.ReadTimeout:
            # BUG-224: mid-response wedge (server accepted the request but stalled
            # producing bytes). The server needs 15-60s to recover before even tiny
            # requests respond — hammering it with the 3s retry_delay backoff makes
            # the wedge worse. Sleep the longer wedge_recovery_sleep instead.
            last_error = f"Read timeout (wedge) after {READ_TIMEOUT}s without a byte"
            if attempt < MAX_RETRIES:
                print(f"      🧊  OMLX wedge (read stall) — sleeping {WEDGE_RECOVERY_SLEEP}s to let server recover", flush=True)
                time.sleep(WEDGE_RECOVERY_SLEEP)
        except WallClockTimeout as e:
            # BUG-658: total wall-clock deadline exceeded — SSE keepalive kept resetting
            # the read timer so the (connect, read) tuple never tripped. Same recovery as
            # the read stall (the server needs time to drain the wedged generation).
            last_error = str(e)
            if attempt < MAX_RETRIES:
                print(f"      🧊  OMLX wall-clock wedge — sleeping {WEDGE_RECOVERY_SLEEP}s to let server recover (BUG-658)", flush=True)
                time.sleep(WEDGE_RECOVERY_SLEEP)
        except requests.exceptions.ConnectTimeout:
            last_error = f"Connect timeout after {timeout}s"
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_DELAY * attempt)
        except requests.exceptions.Timeout:
            last_error = f"Timeout after {timeout}s"
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_DELAY * attempt)
        except requests.exceptions.ConnectionError:
            last_error = f"Connection refused at {OMLX_URL}"
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_DELAY * attempt)
        except requests.exceptions.HTTPError as e:
            last_error = f"HTTP {e.response.status_code}: {e.response.text[:200]}"
            if attempt < MAX_RETRIES and e.response.status_code >= 500:
                time.sleep(RETRY_DELAY * attempt)
            else:
                break  # Don't retry 4xx errors
        except Exception as e:
            last_error = str(e)
            if attempt < MAX_RETRIES:
                # D2301: reasoning-model cold reload needs 30-60s (not 3-6s).
                # Detect the cold-reload signal and wait accordingly, else normal backoff.
                if "cold reload" in str(e) or "content missing" in str(e):
                    print(f"      ❄️  cold reload detected — waiting {COLD_RELOAD_DELAY}s for model re-warm", flush=True)
                    time.sleep(COLD_RELOAD_DELAY)
                else:
                    time.sleep(RETRY_DELAY * attempt)

    if OMLX_CB_ENABLED:
        # D2211: 4xx = client error (OMLX healthy, request rejected). Don't trip breaker.
        # TODO(v3.1): Replace with FailureKind enum from pipeline/result_types.py
        if last_error and not str(last_error).startswith("HTTP 4"):
            _breaker.record_failure()
    raise RuntimeError(f"OMLX call failed after {MAX_RETRIES} attempts: {last_error}")


def call_omlx_json(
    prompt: str,
    model: str = GEN_MODEL,
    system: str | None = None,
    max_tokens: int = GEN_MAX_TOKENS,
    timeout: int = DEFAULT_TIMEOUT,
    thinking_budget: int | None = _UNSET,
) -> dict | list:
    """Call inference backend and parse the response as JSON.

    Dispatch is controlled by MAXWELL_INFERENCE_BACKEND env var.
    Uses json_repair.py to fix common LLM JSON errors before parsing.

    Args:
        prompt: The user prompt (should instruct the model to return JSON).
        model: Model name.
        system: Optional system message.
        max_tokens: Max tokens.
        timeout: Request timeout (OMLX only).

    Returns:
        Parsed JSON (dict or non-empty list). Returns an EMPTY list ``[]`` when the
        response cannot be parsed as JSON — callers must handle the empty case
        (see BUG-080 guards in stage4_merge.py / stage4_merged_call.py).
    """
    if _INFERENCE_BACKEND == "mlx":
        return _call_mlx_json(prompt, model, system or "", max_tokens)
    # If no system message, add a JSON instruction
    if system is None:
        system = "You are a precise JSON generator. Return ONLY valid JSON. No markdown, no explanation."

    # D2408: response_format={"type": "json_object"} forces constrained decoding
    # (xgrammar), which returns EMPTY content for Harmony reasoning models
    # (gpt-oss-20b) — the same "empty content / Harmony conflict" as D2392.
    # Skip it for reasoning-off models; parse_json_robust handles fences anyway.
    _response_format = None if model in VERIFY_REASONING_OFF_MODELS else {"type": "json_object"}
    raw = call_omlx(
        prompt=prompt,
        model=model,
        system=system,
        max_tokens=max_tokens,
        timeout=timeout,
        response_format=_response_format,
        thinking_budget=thinking_budget,
    )

    result = parse_json_robust(raw)
    # D2383: parse_json_robust() ALWAYS returns a list (empty [] on parse failure),
    # so [] is the de facto contract and callers handle it (BUG-080). The previous
    # "Last resort" ValueError branch here was unreachable dead code — isinstance([],
    # list) is always True — and falsely implied the function raises when it does not.
    #
    # BUG-263 root cause (D-3162): [] is ALSO returned when the model emits no or
    # truncated JSON (reasoning trace consumed the budget, cold-reload empty content —
    # BUG-240 / D2392 / D2408 class). That failure was SILENT — no retry, no log — so
    # every caller that did NOT re-implement stage2's local retry got a silent empty
    # list and "produced NOTHING". Retry ONCE at the shared higher budget, then log
    # loudly instead of letting the empty result vanish. A legitimate `[]` (raw == "[]")
    # is not retried; an empty/garbage raw is a failure and IS retried.
    if isinstance(result, list) and not result and raw.strip() != "[]":
        retry_budget = max(OMLX_JSON_RETRY_MAX_TOKENS, max_tokens)
        print(
            f"      🔁 empty/unparseable JSON from {model} — retrying once at "
            f"max_tokens={retry_budget} (BUG-263 silent-empty fix)",
            flush=True,
        )
        raw = call_omlx(
            prompt=prompt,
            model=model,
            system=system,
            max_tokens=retry_budget,
            timeout=timeout,
            response_format=_response_format,
            thinking_budget=thinking_budget,
        )
        result = parse_json_robust(raw)

    if isinstance(result, list) and not result:
        print(
            f"      ⚠️  {model} returned no parseable JSON after retry — returning empty [] "
            "(caller MUST treat empty as failure; see BUG-080/BUG-263)",
            flush=True,
        )
    return result


def get_omlx_version() -> str | None:
    """Get OMLX server version.

    Tries health endpoint first, then falls back to binary --version.

    Returns:
        Version string (e.g. '0.4.4rc1') or None if unreachable.
    """
    # Try health endpoint
    try:
        headers = {"Authorization": f"Bearer {OMLX_API_KEY}"}
        resp = requests.get(f"{OMLX_URL}/health", headers=headers, timeout=5)
        if resp.status_code == 200:
            data = resp.json()
            ver = data.get("version")
            if ver:
                return ver
    except Exception:
        pass

    # Fallback: call omlx binary directly (path from pipeline_paths)
    import subprocess
    try:
        from pipeline.pipeline_paths import OMLX_BIN
        result = subprocess.run(
            [OMLX_BIN, "--version"],
            capture_output=True, text=True, timeout=5
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except Exception:
        pass

    return None


def check_omlx_health() -> bool:
    """Check if OMLX is running and responsive (server-level).

    NOTE: This checks the /v1/models endpoint only. A True result
    does NOT guarantee chat completions work. Use stress_test_omlx()
    for a full pipeline-ready health check.

    Returns:
        True if OMLX server responds to API calls.
    """
    try:
        headers = {"Authorization": f"Bearer {OMLX_API_KEY}"}
        resp = requests.get(f"{OMLX_URL}/v1/models", headers=headers, timeout=10)
        return resp.status_code == 200
    except Exception:
        return False


def assert_omlx_no_cache(settings_path: str | None = None) -> None:
    """Fail-closed preflight: refuse inference on a cache configuration that is MEASURED to thrash.

    WHY THIS NO LONGER REFUSES `cache.enabled` (BUG-1663, measured 2026-11-20). D2436/D2460 measured a
    paged-SSD thrash — `store_cache_main_dispatch` 817ms -> 3.08s -> 9.8s, decode ~50 -> ~4-7 tok/s — while
    `cache.enabled` AND `gdn_ssd_split_enabled` were both on, and D2463 turned that into a blanket refusal of
    three truthy flags. D-292 then recorded the live machine as sitting on "the exact thrash flags".

    The flags are still on. THE THRASH IS NOT. Measured on this engine through the live S4 call path, three
    consecutive batches: `store_cache_main_dispatch` 39.8 / 40.1 / 40.3 ms, ZERO `adaptive_prefill_throttle`
    and ZERO `Evicting idle model` markers in the last 4,000 log lines, 19.7-21.6 s per merged S4 call. That
    is 20-75x below the thrash signature. So the gate was refusing a FLAG while the condition it exists to
    catch was absent — and the flag it refused is the arm D-3465 measured as the ONLY byte-identical one
    (cache ON + `preserve_mid_system_cache` OFF: pass^k 1.0000 at 14.9 s/cluster, versus 29.7 s with cache
    off, versus 0.0526 with the mid-system cache on). Two gates asserting one fact and disagreeing is the
    BUG-1660 shape, so the VALUE question now has ONE home: `config/engine.yaml#engine.decode_policy`,
    asserted by `pipeline.engine_policy.assert_decode_policy()`, which this function calls.

    What stays refused here is what is still measured-true on its own: `hot_cache_only=true` thrashes
    INDEPENDENTLY (dispatch 1 ms -> 305 ms in 2.5 minutes as the 8 GB hot cache filled) and the decode policy
    does not cover it.

    RESIDUAL RISK, NAMED RATHER THAN HIDDEN. The 2026-08 event was a cache that GREW into paging over a long
    session, and a 21-hour corpus run is longer than anything measured. If `store_cache_main_dispatch` climbs
    or `adaptive_prefill_throttle` appears, D2460 is back: stop the run, set `cache.enabled=false` and
    `gdn_ssd_split_enabled=false` in settings.json, restart the engine, resume (the checkpoint makes that
    free). The instrument is the engine log, which names both markers in
    `config/engine.yaml#engine.log_markers`.
    """
    settings_path = settings_path or _os.path.expanduser("~/.omlx/settings.json")
    if not _os.path.exists(settings_path):
        # No settings file = GUI default. Default is cache-disabled but unverifiable.
        print(f"⚠️  OMLX cache gate: {settings_path} not found — cannot verify --no-cache; proceeding")
        return
    try:
        with open(settings_path, encoding='utf-8') as f:
            gui_settings = json.load(f)
    except Exception as e:
        raise RuntimeError(f"OMLX cache gate: cannot parse {settings_path}: {e}") from e

    cache = gui_settings.get("cache", {}) if isinstance(gui_settings, dict) else {}
    if cache.get("hot_cache_only"):
        raise RuntimeError(
            "OMLX cache gate FAILED (D2460 thrash guard): cache.hot_cache_only=true"
            f" in {settings_path} — measured to thrash on its own (dispatch 1ms -> 305ms in 2.5min as the"
            " 8GB hot cache filled). Set cache.hot_cache_only=false and retry."
        )
    # D2484 (2026-08-28): preserve_mid_system_cache lives under `server.` (NOT top-level)
    # — the prior top-level check never fired. It is server-side mid-request KV reuse, distinct from the
    # cache.* disk/page-cache flags above. It is NOT a warning any more: D-3465 measured it as THE
    # determinant of reproducibility (pass^k 0.0526 with it on, 1.0000 with it off), so it is a declared
    # policy value — asserted here through its one home rather than restated as a print.
    try:
        from pipeline.engine_policy import (
            assert_decode_policy,  # noqa: PLC0415 - policy read, not a hot path
        )
    except Exception as e:  # C16: a policy that cannot be imported is not a policy that passed
        raise RuntimeError(
            f"OMLX cache gate: cannot load the declared decode policy (pipeline.engine_policy): "
            f"{type(e).__name__}: {e}") from e
    assert_decode_policy(strict=True)
    print("✅ OMLX cache gate: no thrash flags (hot_cache_only=false) and the declared decode policy is in force")


def _is_transient_engine_state(error: str) -> bool:
    """True when the engine said "not ready" rather than "not working" (BUG-1450).

    Three measured spellings, all of which were being read as a fatal verdict:
      TIMEOUT           the request exceeded its budget because the weights were still loading;
      HTTP 409          the engine's own words: "busy; cannot start work while unload is pending";
      HTTP 503 / loading  the same statement on the load side.
    A health check must not confuse a warm-up with a failure: the run it guards is hours long, and an
    abort at second 56 for a condition that clears in 45 is the most expensive false negative available.
    """
    e = (error or "").upper()
    return "TIMEOUT" in e or "HTTP 409" in e or "HTTP 503" in e or "LOADING" in e


def stress_test_omlx(model: str = None, prompt_sizes: list[int] = None,
                     timeout: int = 30, verbose: bool = True) -> dict:
    """Stress-test OMLX chat completions at increasing prompt sizes.

    Unlike check_omlx_health() which only pings the API, this sends actual
    chat requests to verify the model is loaded, responding, and can handle
    real pipeline workloads. Detects the 'health endpoint lies' bug where
    /health returns ok but chat completions silently timeout.

    Args:
        model: Model to test (default: GEN_MODEL).
        prompt_sizes: List of prompt sizes in characters to test.
                      Default: [50, 1000, 5000] — tiny, small batch, real batch.
        timeout: Per-request timeout in seconds.
        verbose: Print progress to stdout.

    Returns:
        dict with: {'healthy': bool, 'results': [{size, elapsed, tokens, error}], 'verdict': str}
    """
    if model is None:
        model = GEN_MODEL
    if prompt_sizes is None:
        prompt_sizes = [50, 1000, 5000]

    results = []
    all_ok = True

    def _one(size: int) -> tuple[float, int, str | None]:
        """One chat probe at `size` characters. Returns (elapsed_s, tokens, error-or-None)."""
        base = "The quick brown fox jumps over the lazy dog. "
        repeats = max(1, size // len(base))
        prompt = (base * repeats)[:size]
        body = {
            "model": model,
            "messages": [
                {"role": "system", "content": "Respond with exactly: OK"},
                {"role": "user", "content": prompt},
            ],
            "max_tokens": 20,
            "temperature": 0.0,
        }
        start = time.time()
        try:
            resp = requests.post(
                f"{OMLX_URL}/v1/chat/completions",
                json=body,
                headers={"Authorization": f"Bearer {OMLX_API_KEY}"},
                timeout=timeout,
            )
            elapsed = time.time() - start
            if resp.status_code == 200:
                data = resp.json()
                content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                return elapsed, len(content.split()), None
            return elapsed, 0, f"HTTP {resp.status_code}: {resp.text[:150]}"
        except requests.Timeout:
            return time.time() - start, 0, f"TIMEOUT after {time.time() - start:.0f}s"
        except Exception as e:
            return time.time() - start, 0, str(e)[:200]

    for size in prompt_sizes:
        elapsed, tokens, error = _one(size)
        warmup_retry = False
        # BUG-1450: A COLD MODEL IS NOT AN UNHEALTHY MODEL. oMLX loads a model on first use and a 21 GB
        # weight set does not load inside the per-request timeout, so the first probe of a just-started
        # engine reports TIMEOUT - and stage2_extract treats that as fatal and ABORTS THE RUN. MEASURED
        # 2026-11-13: the same command failed at 56 s on a cold Qwen3.6-35B and completed in 353 s on the
        # warm one. A 409/503 is the same class one layer up: the engine says "unload/load pending", which
        # is a WAIT, not a verdict. One retry, on the FIRST size only, separates "not ready yet" from "not
        # working"; it is recorded (`warmup_retry`) so a genuine timeout is still visible downstream.
        if error is not None and size == prompt_sizes[0] and _is_transient_engine_state(error):
            if verbose:
                print(f"  ❄️  engine not ready ({error[:60]}) — waiting {OMLX_COLD_RELOAD_DELAY}s and retrying")
            time.sleep(OMLX_COLD_RELOAD_DELAY)
            elapsed, tokens, error = _one(size)
            warmup_retry = True

        if error is not None:
            all_ok = False

        results.append({
            #: BUG-1450: BOTH spellings. This function's own docstring promises `size`; the code has
            #: always emitted `size_chars`, and `pipeline/stage2_extract.py` reads `r['size']` when it
            #: reports a FAILED health check - so the error path crashed with `KeyError: 'size'` and the
            #: operator saw a traceback instead of the reason. Emitting both keeps every caller intact
            #: without editing a module R5 cannot currently approve (T-221).
            "size": size,
            "size_chars": size,
            "elapsed_s": round(elapsed, 2),
            "tokens": tokens,
            "error": error,
            "passed": error is None,
            "warmup_retry": warmup_retry,
        })

        if verbose:
            icon = "✅" if error is None else "❌"
            size_label = f"{size//1000}K" if size >= 1000 else f"{size}"
            detail = f"{elapsed:.1f}s, {tokens} tokens" if error is None else error
            print(f"  {icon} {size_label} chars → {detail}")

    verdict = "ALL_PASS" if all_ok else "FAIL"
    if all_ok:
        max_elapsed = max(r["elapsed_s"] for r in results)
        if max_elapsed > 10:
            verdict = "SLOW"
            if verbose:
                print(f"  ⚠️  Largest prompt took {max_elapsed:.1f}s — pipeline may be slow")

    return {
        "healthy": all_ok,
        "results": results,
        "verdict": verdict,
        "model": model,
    }


def generate(
    prompt: str,
    model: str = GEN_MODEL,
) -> str:
    """Shorthand alias for call_omlx (backward compat with old tool names)."""
    return call_omlx(prompt=prompt, model=model)


def verify(
    prompt: str,
    model: str = VERIFY_MODEL,
) -> str:
    """Call the verifier model (R5: different family than generator)."""
    return call_omlx(prompt=prompt, model=model)
