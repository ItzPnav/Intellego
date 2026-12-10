import asyncio
import json
import os
import re
from typing import Any, AsyncGenerator, Dict, List, Optional, TypedDict

import httpx
from dotenv import find_dotenv, load_dotenv
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, StateGraph

import tool_runtime

load_dotenv(find_dotenv())

NEMOTRON_API_KEY = os.getenv("NEMOTRON_API_KEY") or os.getenv("NVIDIA_API_KEY") or ""
API_URL = os.getenv("NVIDIA_API_URL", "https://integrate.api.nvidia.com/v1/chat/completions")
MODEL_NAME = os.getenv("NEMOTRON_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b")

MAX_RETRIES = 3
RETRY_BACKOFF_BASE = 0.5
REQUEST_TIMEOUT_SECONDS = 90.0

_PROPOSED_CHANGE_RE = re.compile(
    r'<proposed_change[^>]*\bfile=["\']([^"\']+)["\'][^>]*>(.*?)</proposed_change>',
    re.DOTALL | re.IGNORECASE,
)

_EDIT_VERB_RE = re.compile(
    r"\b(create|write|make|add|build|edit|update|modify|fix|refactor|implement|patch|change|generate)\b",
    re.IGNORECASE,
)

_QUESTION_PREFIXES = ("how ", "what ", "why ", "where ", "who ", "explain ", "describe ")

_FILENAME_RE = re.compile(
    r'(?:^|[\s`"\'])((?:\.\.[/\\])+[\w./\\-]+\.[A-Za-z0-9]{1,8}|(?:/|\\|[A-Za-z]:[/\\])[\w./\\-]+\.[A-Za-z0-9]{1,8}|[\w-]+(?:[/\\][\w.-]+)*\.[A-Za-z]{1,8})(?=$|[\s`"\',:;!?)\]])'
)

_COMMON_STOP_TERMS = {
    "the", "and", "for", "with", "this", "that", "from", "into", "what", "where",
    "which", "when", "how", "does", "file", "code", "function", "class", "create",
    "write", "make", "add", "build", "edit", "update", "modify", "please", "hello",
    "intellego", "workspace", "about", "explain", "show", "test",
}


class NemotronAPIError(Exception):
    """Structured error raised when NVIDIA Nemotron Build API fails after retries."""

    def __init__(self, code: str, detail: str, status_code: Optional[int] = None):
        super().__init__(detail)
        self.code = code
        self.detail = detail
        self.status_code = status_code


class AgentState(TypedDict):
    messages: List[Dict[str, str]]
    user_query: str
    context_text: str
    context_meta: Dict[str, Any]
    root_path: Optional[str]
    plan: str
    code_draft: str
    review_verdict: str
    review_feedback: str
    revision_count: int
    approved: bool
    final_response: str
    proposed_changes: List[Dict[str, str]]


def parse_proposed_changes(text: str) -> List[Dict[str, str]]:
    """Parse XML-like proposed change blocks from agent text."""
    if not text:
        return []
    matches = _PROPOSED_CHANGE_RE.findall(text)
    changes: List[Dict[str, str]] = []
    for filepath, content in matches:
        clean_content = content.lstrip("\n").rstrip("\n")
        changes.append({
            "filePath": filepath.strip(),
            "content": clean_content,
        })
    return changes


def clean_agent_response(text: str) -> str:
    """Remove proposed change blocks from user-facing text to keep chat clean."""
    if not text:
        return ""
    cleaned = _PROPOSED_CHANGE_RE.sub(
        r"[Proposed changes generated for `\1`. Review them in the preview panel.]",
        text,
    )
    cleaned = re.sub(r"\n*__INTELLEGO_PREVIEW_JSON__:[^\n]*", "", cleaned)
    return cleaned.strip()


def _get_effective_api_key() -> str:
    key = (NEMOTRON_API_KEY or "").strip()
    if not key or key == "your_nvidia_nemotron_api_key_here":
        return ""
    return key


def _is_mock_mode() -> bool:
    if os.getenv("INTELLEGO_MOCK_LLM") == "1":
        return True
    return not bool(_get_effective_api_key())


def _sanitize_secrets(text: str) -> str:
    """Redact any accidental NVIDIA/Nemotron key occurrences from output text."""
    if not text:
        return text
    sanitized = re.sub(r"nvapi-[A-Za-z0-9_-]{12,}", "[REDACTED_API_KEY]", text)
    key = _get_effective_api_key()
    if key and len(key) >= 8 and key in sanitized:
        sanitized = sanitized.replace(key, "[REDACTED_API_KEY]")
    return sanitized


def _has_secret_leak(text: str) -> bool:
    if not text:
        return False
    if re.search(r"nvapi-[A-Za-z0-9_-]{12,}", text):
        return True
    key = _get_effective_api_key()
    if key and len(key) >= 8 and key in text:
        return True
    return False


async def _emit_stage(config: Optional[RunnableConfig], stage: str, detail: str) -> None:
    if not config:
        return
    queue = config.get("configurable", {}).get("stage_queue")
    if queue is not None:
        await queue.put({"type": "stage", "stage": stage, "detail": detail})


def _extract_search_terms(user_query: str) -> List[str]:
    tokens = re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", user_query or "")
    terms: List[str] = []
    for tok in tokens:
        if tok.lower() in _COMMON_STOP_TERMS:
            continue
        if tok not in terms:
            terms.append(tok)
    return terms[:2]


def _has_edit_intent(user_query: str) -> bool:
    q = (user_query or "").strip()
    if not q:
        return False
    q_low = q.lower()
    if q_low.startswith(_QUESTION_PREFIXES) and not re.search(
        r"\b(create|write|generate)\s+(a\s+|new\s+)?file\b", q_low
    ):
        return False
    return bool(_EDIT_VERB_RE.search(q_low))


def _extract_target_filename(user_query: str) -> str:
    for match in _FILENAME_RE.finditer(user_query or ""):
        cand = match.group(1).strip().replace("\\", "/")
        low = cand.lower()
        if low in ("e.g.", "i.e.") or low.endswith("."):
            continue
        return cand
    return "demo_file.py"


def _build_mock_file_content(filename: str, user_query: str) -> str:
    ext = os.path.splitext(filename)[1].lower()
    safe_query = user_query.replace('"', "'")
    if ext in (".js", ".jsx", ".mjs", ".cjs"):
        return (
            f"// Demo file generated by Intellego Mock Agent\n"
            f'// Requested by user: "{safe_query}"\n\n'
            f"export function helloWorld() {{\n"
            f'  return "Welcome to Intellego local-first AI workspace!";\n'
            f"}}\n"
        )
    if ext in (".ts", ".tsx"):
        return (
            f"// Demo file generated by Intellego Mock Agent\n"
            f'// Requested by user: "{safe_query}"\n\n'
            f"export function helloWorld(): string {{\n"
            f'  return "Welcome to Intellego local-first AI workspace!";\n'
            f"}}\n"
        )
    if ext in (".md", ".txt"):
        return (
            f"# Generated by Intellego Mock Agent\n\n"
            f'Requested by user: "{safe_query}"\n'
        )
    return (
        f"# Demo file generated by Intellego Mock Agent\n"
        f'# Requested by user: "{safe_query}"\n\n'
        f"def hello_world():\n"
        f'    print("Welcome to Intellego local-first AI workspace!")\n\n'
        f'if __name__ == "__main__":\n'
        f"    hello_world()\n"
    )


def _check_proposed_change_containment(
    filepath: str, root_path: Optional[str]
) -> Optional[str]:
    """Return error reason if filepath violates workspace containment or sensitive file rules."""
    cleaned = (filepath or "").strip()
    if not cleaned:
        return "Empty filePath in proposed_change"

    norm = cleaned.replace("\\", "/")
    parts = [p for p in norm.split("/") if p]
    if ".git" in parts:
        return f"Blocked modification inside .git directory: '{cleaned}'"
    if parts and parts[-1].lower() == ".env":
        return f"Blocked modification to secret file '{cleaned}'"

    if root_path:
        try:
            tool_runtime.validate_workspace_path(root_path, cleaned)
        except ValueError as exc:
            return str(exc)
    else:
        if norm.startswith("/") or norm.startswith("//") or (len(norm) >= 2 and norm[1] == ":"):
            return f"Path traversal detected: absolute path '{cleaned}' is not allowed"
        if ".." in parts:
            return f"Path traversal detected: '{cleaned}' escapes workspace root"

    return None


async def _call_nemotron_chat(
    messages: List[Dict[str, str]],
    temperature: float = 0.2,
    max_tokens: int = 2048,
) -> str:
    """Call NVIDIA Nemotron Build API with backoff retries and chat_template_kwargs fallback."""
    api_key = _get_effective_api_key()
    if not api_key:
        raise NemotronAPIError(
            "MISSING_API_KEY",
            "NEMOTRON_API_KEY is not configured in the environment.",
        )

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload: Dict[str, Any] = {
        "model": MODEL_NAME,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": True,
        "chat_template_kwargs": {"thinking": False},
    }

    timeout_cfg = httpx.Timeout(
        REQUEST_TIMEOUT_SECONDS, connect=15.0, read=REQUEST_TIMEOUT_SECONDS
    )
    fallback_attempted = False

    for attempt in range(MAX_RETRIES + 1):
        try:
            async with httpx.AsyncClient(timeout=timeout_cfg) as client:
                while True:
                    async with client.stream(
                        "POST", API_URL, headers=headers, json=payload
                    ) as resp:
                        if resp.status_code == 400:
                            err_bytes = await resp.aread()
                            err_str = err_bytes.decode("utf-8", errors="ignore")
                            if (
                                not fallback_attempted
                                and "chat_template_kwargs" in err_str.lower()
                                and "chat_template_kwargs" in payload
                            ):
                                payload.pop("chat_template_kwargs", None)
                                fallback_attempted = True
                                continue
                            raise NemotronAPIError(
                                "NEMOTRON_BAD_REQUEST",
                                f"NVIDIA API rejected request (400): {err_str[:300]}",
                                400,
                            )

                        if resp.status_code in (429, 500, 502, 503, 504):
                            err_bytes = await resp.aread()
                            err_str = err_bytes.decode("utf-8", errors="ignore")
                            if attempt < MAX_RETRIES:
                                delay = RETRY_BACKOFF_BASE * (2 ** attempt)
                                retry_after = resp.headers.get("Retry-After")
                                if retry_after:
                                    try:
                                        delay = min(max(delay, float(retry_after)), 5.0)
                                    except ValueError:
                                        pass
                                await asyncio.sleep(delay)
                                break
                            code = (
                                "NEMOTRON_RATE_LIMITED"
                                if resp.status_code == 429
                                else "NEMOTRON_SERVER_ERROR"
                            )
                            raise NemotronAPIError(
                                code,
                                f"NVIDIA API failed after retries (status {resp.status_code}): {err_str[:300]}",
                                resp.status_code,
                            )

                        if resp.status_code != 200:
                            err_bytes = await resp.aread()
                            err_str = err_bytes.decode("utf-8", errors="ignore")
                            raise NemotronAPIError(
                                f"NEMOTRON_HTTP_{resp.status_code}",
                                f"NVIDIA API error (status {resp.status_code}): {err_str[:300]}",
                                resp.status_code,
                            )

                        content_type = (resp.headers.get("content-type") or "").lower()
                        if "application/json" in content_type:
                            raw = await resp.aread()
                            data = json.loads(raw.decode("utf-8", errors="ignore"))
                            choices = data.get("choices", [])
                            if choices:
                                msg = choices[0].get("message", {})
                                return (
                                    msg.get("content")
                                    or msg.get("reasoning_content")
                                    or ""
                                )
                            return ""

                        content_parts: List[str] = []
                        reasoning_parts: List[str] = []
                        async for line in resp.aiter_lines():
                            if not line or not line.startswith("data: "):
                                continue
                            data_str = line[6:].strip()
                            if data_str == "[DONE]":
                                break
                            try:
                                chunk_json = json.loads(data_str)
                            except Exception:
                                continue
                            choices = chunk_json.get("choices", [])
                            if not choices:
                                continue
                            delta = choices[0].get("delta", {})
                            c_tok = delta.get("content")
                            r_tok = delta.get("reasoning_content")
                            if c_tok:
                                content_parts.append(c_tok)
                            elif r_tok:
                                reasoning_parts.append(r_tok)

                        return (
                            "".join(content_parts)
                            if content_parts
                            else "".join(reasoning_parts)
                        )

        except NemotronAPIError:
            raise
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            if attempt < MAX_RETRIES:
                await asyncio.sleep(RETRY_BACKOFF_BASE * (2 ** attempt))
                continue
            err_code = (
                "NEMOTRON_TIMEOUT"
                if isinstance(exc, httpx.TimeoutException)
                else "NEMOTRON_CONNECTION_ERROR"
            )
            raise NemotronAPIError(
                err_code,
                f"Failed to reach NVIDIA Nemotron API after retries ({type(exc).__name__}).",
            )

    raise NemotronAPIError(
        "NEMOTRON_RETRY_EXHAUSTED",
        "NVIDIA Nemotron API failed after exhausting retries.",
    )


async def planner_node(
    state: AgentState, config: Optional[RunnableConfig] = None
) -> Dict[str, Any]:
    """Node 1: Analyze user query + Context Engine slice (+ workspace search if needed)."""
    await _emit_stage(
        config, "planner", "Planner: analyzing query & context graph..."
    )

    user_query = state.get("user_query", "")
    context_text = state.get("context_text", "")
    context_meta = state.get("context_meta") or {}
    root_path = state.get("root_path")

    search_hits: List[Dict[str, Any]] = []
    if root_path and os.path.isdir(root_path):
        for term in _extract_search_terms(user_query):
            try:
                hits = tool_runtime.search_workspace(root_path, term, max_results=4)
                for h in hits:
                    if h not in search_hits:
                        search_hits.append(h)
            except Exception:
                continue
            if len(search_hits) >= 6:
                break

    search_summary = ""
    if search_hits:
        search_summary = "\n".join(
            f"- {h['filePath']}:{h['line']}: {h['snippet']}" for h in search_hits[:6]
        )

    if _is_mock_mode():
        sym_count = context_meta.get("matched_symbol_count", 0)
        mem_count = context_meta.get("memory_count", 0)
        degraded = bool(context_meta.get("degraded", False))
        edit_intent = _has_edit_intent(user_query)
        target_file = _extract_target_filename(user_query) if edit_intent else None
        action_desc = (
            f"Propose workspace-contained edit for `{target_file}` via <proposed_change>."
            if edit_intent
            else "Answer user query directly using Knowledge Graph and Project Memory context."
        )
        plan_lines = [
            f"1. Query Goal: {user_query.strip() or 'General inquiry'}",
            f"2. Context Retrieved: {sym_count} symbols, {mem_count} memory entries (degraded={degraded})",
            f"3. Action Strategy: {action_desc}",
        ]
        if search_summary:
            plan_lines.append(f"4. Workspace Search Matches:\n{search_summary}")
        return {"plan": "\n".join(plan_lines)}

    planner_system = (
        "You are the Planner node in Intellego's LangGraph runtime (Planner -> Coder -> Reviewer).\n"
        "Produce a concise, structured engineering plan (max 6 bullet points) based strictly on the "
        "Context Engine slice and workspace search hits.\n"
        "Do NOT write full file contents yet. Identify target relative file paths if edits are needed."
    )
    planner_user = (
        f"User Query:\n{user_query}\n\n"
        f"Context Engine Slice:\n{context_text or '(empty)'}\n\n"
        f"Workspace Search Hits:\n{search_summary or '(none)'}"
    )
    plan_text = await _call_nemotron_chat(
        [
            {"role": "system", "content": planner_system},
            {"role": "user", "content": planner_user},
        ],
        temperature=0.1,
        max_tokens=512,
    )
    return {"plan": plan_text.strip() or f"Analyze and answer: {user_query}"}


async def coder_node(
    state: AgentState, config: Optional[RunnableConfig] = None
) -> Dict[str, Any]:
    """Node 2: Draft complete user answer + <proposed_change> blocks per plan and context."""
    revision_count = int(state.get("revision_count", 0))
    if revision_count > 0:
        await _emit_stage(
            config, "coder", "Coder: revising draft per Reviewer feedback..."
        )
    else:
        await _emit_stage(
            config, "coder", "Coder: generating solution & proposed changes..."
        )

    user_query = state.get("user_query", "")
    context_text = state.get("context_text", "")
    context_meta = state.get("context_meta") or {}
    plan = state.get("plan", "")
    review_feedback = state.get("review_feedback", "")
    messages = state.get("messages") or []
    root_path = state.get("root_path")

    # Read existing target file if it exists in the workspace
    target_filename = _extract_target_filename(user_query) if _has_edit_intent(user_query) else None
    existing_slice = None
    if root_path and target_filename and os.path.isdir(root_path):
        try:
            abs_target = tool_runtime.validate_workspace_path(root_path, target_filename)
            if os.path.isfile(abs_target):
                existing_slice = tool_runtime.read_file_slice(root_path, target_filename, 1, 300)
        except Exception:
            existing_slice = None

    if _is_mock_mode():
        if revision_count > 0 and review_feedback:
            prev_draft = state.get("code_draft", "")
            kept_blocks: List[str] = []
            for ch in parse_proposed_changes(prev_draft):
                if _check_proposed_change_containment(ch["filePath"], root_path) is None:
                    kept_blocks.append(
                        f'<proposed_change file="{ch["filePath"]}">\n'
                        f'{ch["content"]}\n'
                        f"</proposed_change>"
                    )
            sanitized = _sanitize_secrets(clean_agent_response(prev_draft))
            draft = (
                f"{sanitized}\n\n"
                f"Revised per Reviewer feedback: {review_feedback}."
            ).strip()
            if kept_blocks:
                draft += "\n\n" + "\n\n".join(kept_blocks)
            return {
                "code_draft": draft,
                "proposed_changes": parse_proposed_changes(draft),
            }

        degraded_note = (
            "\n\n> *Note: Workspace index is currently re-indexing; served from last-known-good context.*"
            if context_meta.get("degraded")
            else ""
        )
        header = (
            "⚠️ **NEMOTRON_API_KEY not found in environment.** "
            "Running in **Mock Demo Mode** (LangGraph Planner → Coder → Reviewer).\n\n"
        )
        if _has_edit_intent(user_query):
            filename = target_filename or _extract_target_filename(user_query)
            if existing_slice and existing_slice.get("content"):
                orig_code = existing_slice["content"]
                ext = os.path.splitext(filename)[1].lower()
                if ext in (".py",):
                    if "subtract" in user_query.lower():
                        addition = (
                            "\n    def subtract(self, a: int, b: int) -> int:\n        return a - b\n"
                            if "class " in orig_code
                            else "\ndef subtract(a: int, b: int) -> int:\n    return a - b\n"
                        )
                    else:
                        addition = "\ndef helper_update():\n    return True\n"
                    file_body = orig_code.rstrip() + addition
                elif ext in (".js", ".jsx", ".ts", ".tsx"):
                    addition = "\nexport function helperUpdate() {\n  return true;\n}\n"
                    file_body = orig_code.rstrip() + addition
                else:
                    file_body = orig_code.rstrip() + f"\n\n# Updated per: {user_query}\n"
            else:
                file_body = _build_mock_file_content(filename, user_query)

            draft = (
                f"{header}"
                f"I've planned your change. Let's create/update `{filename}` in the workspace:\n\n"
                f'<proposed_change file="{filename}">\n'
                f"{file_body.rstrip()}\n"
                f"</proposed_change>\n\n"
                f"Created preview for `{filename}`. Please review it in the Diff Viewer and click **Accept** to write it to disk!"
                f"{degraded_note}"
            )
        else:
            sym_count = context_meta.get("matched_symbol_count", 0)
            mem_count = context_meta.get("memory_count", 0)
            draft = (
                f"{header}"
                f'Hello! You asked: *"{user_query}"*\n\n'
                f"Context Engine retrieved **{sym_count}** relevant symbols and **{mem_count}** project memory item(s)."
                f"{degraded_note}\n\n"
                f'Ask me to `"create <filename>"` (e.g., *create test.js*) to test the LangGraph → Diff Preview → Apply workflow!'
            )

        return {
            "code_draft": draft,
            "proposed_changes": parse_proposed_changes(draft),
        }

    existing_file_contexts: List[str] = []
    if existing_slice and existing_slice.get("content"):
        existing_file_contexts.append(
            f"Existing Content of `{existing_slice['filePath']}` (lines 1-{existing_slice['endLine']} of {existing_slice['totalLines']}):\n"
            f"```\n{existing_slice['content']}\n```\n"
            f"Note: When editing this file, preserve existing type annotations, signatures, and logic unless explicitly instructed to change them."
        )

    if root_path and os.path.isdir(root_path):
        target_candidates: List[str] = []
        for m in _FILENAME_RE.finditer(user_query + " " + plan):
            cand = m.group(1).strip().replace("\\", "/")
            if cand not in target_candidates and not cand.startswith(".") and cand != target_filename:
                target_candidates.append(cand)
        for cand in target_candidates[:3]:
            try:
                abs_cand = tool_runtime.validate_workspace_path(root_path, cand)
                if os.path.isfile(abs_cand):
                    slice_info = tool_runtime.read_file_slice(root_path, cand, 1, 200)
                    existing_file_contexts.append(
                        f"Existing Content of `{slice_info['filePath']}` (lines 1-{slice_info['endLine']} of {slice_info['totalLines']}):\n"
                        f"```\n{slice_info['content']}\n```"
                    )
            except Exception:
                continue

    coder_system = (
        "You are the Coder node in Intellego's LangGraph runtime (Planner -> Coder -> Reviewer).\n"
        "Follow the Planner's plan and the Context Engine slice below.\n\n"
        f"Context Engine Slice:\n{context_text or '(none)'}\n\n"
        f"Planner Output:\n{plan or '(none)'}\n\n"
    )
    if existing_file_contexts:
        coder_system += "Existing Workspace Files Relevant to Request:\n" + "\n\n".join(existing_file_contexts) + "\n\n"

    coder_system += (
        "Strict Rules:\n"
        "1. If you create or edit any workspace file, output its COMPLETE proposed content inside:\n"
        '<proposed_change file="relative/path.ext">\n...\n</proposed_change>\n'
        "2. Do NOT wrap <proposed_change> tags in markdown backticks.\n"
        "3. Every file path MUST be relative to the active workspace root (never use '..', absolute paths, '.git/', or '.env').\n"
        "4. Never output secrets or API keys.\n"
        "5. Keep explanations concise, accurate, and grounded in the retrieved context."
    )
    if revision_count > 0 and review_feedback:
        coder_system += f"\n\nReviewer Feedback to Fix:\n{review_feedback}"

    recent_history = [
        {"role": m.get("role", "user"), "content": m.get("content", "")}
        for m in messages[-8:]
        if m.get("role") in ("user", "assistant") and m.get("content")
    ]
    if not recent_history or recent_history[-1].get("content") != user_query:
        recent_history.append({"role": "user", "content": user_query})

    draft = await _call_nemotron_chat(
        [{"role": "system", "content": coder_system}] + recent_history,
        temperature=0.2,
        max_tokens=4096,
    )
    return {
        "code_draft": draft,
        "proposed_changes": parse_proposed_changes(draft),
    }


async def reviewer_node(
    state: AgentState, config: Optional[RunnableConfig] = None
) -> Dict[str, Any]:
    """Node 3: Validate containment, secrets/guardrails, completeness; max 1 revision."""
    await _emit_stage(
        config,
        "reviewer",
        "Reviewer: validating containment, guardrails & completeness...",
    )

    draft = state.get("code_draft") or ""
    root_path = state.get("root_path")
    revision_count = int(state.get("revision_count", 0))
    parsed_changes = parse_proposed_changes(draft)

    safe_changes: List[Dict[str, str]] = []
    unsafe_reasons: List[str] = []
    issues: List[str] = []

    if not draft.strip():
        issues.append("Draft response is empty")

    open_tags = len(re.findall(r"<proposed_change\b", draft, re.IGNORECASE))
    close_tags = len(re.findall(r"</proposed_change>", draft, re.IGNORECASE))
    if open_tags != close_tags:
        issues.append("Unclosed or malformed <proposed_change> block")

    if _has_secret_leak(draft):
        issues.append("Detected secret/API key literal in draft")

    for ch in parsed_changes:
        err = _check_proposed_change_containment(ch["filePath"], root_path)
        if err:
            unsafe_reasons.append(err)
            issues.append(err)
        else:
            safe_changes.append(ch)

    # Optional LLM review in live mode on pass 0 when deterministic checks succeeded
    if not _is_mock_mode() and not issues and revision_count == 0:
        reviewer_system = (
            "You are the Reviewer node in Intellego's LangGraph runtime.\n"
            "Verify the Coder's draft against the plan and user query for completeness and safety.\n"
            "Reply with EXACTLY 'APPROVED' on the first line if acceptable, or 'REVISE: <reason>' if a concrete fix is needed."
        )
        reviewer_user = (
            f"User Query: {state.get('user_query', '')}\n\n"
            f"Plan:\n{state.get('plan', '')}\n\n"
            f"Draft:\n{draft[:6000]}"
        )
        verdict_raw = await _call_nemotron_chat(
            [
                {"role": "system", "content": reviewer_system},
                {"role": "user", "content": reviewer_user},
            ],
            temperature=0.0,
            max_tokens=200,
        )
        verdict_line = verdict_raw.strip().splitlines()[0] if verdict_raw.strip() else "APPROVED"
        if verdict_line.upper().startswith("REVISE"):
            reason = verdict_line.split(":", 1)[1].strip() if ":" in verdict_line else verdict_line
            issues.append(reason or "Reviewer requested revision")

    # Enforce max 1 revision loop (revision_count < 1 -> coder, else finalize)
    if issues and revision_count < 1:
        return {
            "review_verdict": "REVISION_REQUESTED",
            "review_feedback": "; ".join(issues),
            "revision_count": revision_count + 1,
            "approved": False,
        }

    sanitized_draft = _sanitize_secrets(draft)
    cleaned_final = clean_agent_response(sanitized_draft)

    if unsafe_reasons:
        blocked_note = "\n\n> **Reviewer Security Gate:** Blocked out-of-workspace/unsafe file change(s): " + "; ".join(unsafe_reasons)
        cleaned_final = (cleaned_final + blocked_note).strip()

    if not cleaned_final:
        cleaned_final = "Completed analysis. No file modifications were approved."

    verdict = "APPROVED_WITH_SANITIZATION" if unsafe_reasons else "APPROVED"
    feedback = "; ".join(unsafe_reasons) if unsafe_reasons else "All checks passed."

    return {
        "review_verdict": verdict,
        "review_feedback": feedback,
        "approved": True,
        "final_response": cleaned_final,
        "proposed_changes": safe_changes,
    }


def _route_after_reviewer(state: AgentState) -> str:
    if state.get("approved", False):
        return END
    return "coder"


def build_agent_graph():
    """Build and compile the Planner -> Coder -> Reviewer LangGraph StateGraph."""
    workflow = StateGraph(AgentState)
    workflow.add_node("planner", planner_node)
    workflow.add_node("coder", coder_node)
    workflow.add_node("reviewer", reviewer_node)

    workflow.set_entry_point("planner")
    workflow.add_edge("planner", "coder")
    workflow.add_edge("coder", "reviewer")
    workflow.add_conditional_edges(
        "reviewer",
        _route_after_reviewer,
        {
            "coder": "coder",
            END: END,
        },
    )
    return workflow.compile()


AGENT_GRAPH = build_agent_graph()


def _extract_user_query(messages: List[Dict[str, str]]) -> str:
    for msg in reversed(messages or []):
        if msg.get("role") == "user" and msg.get("content"):
            return str(msg["content"])
    if messages:
        return str(messages[-1].get("content", ""))
    return ""


def _summarize_context_meta(context_bundle: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    bundle = context_bundle or {}
    return {
        "matched_symbol_count": len(bundle.get("matched_symbols") or []),
        "memory_count": len(bundle.get("memory_items") or []),
        "git_commit_count": len(bundle.get("git_commits") or []),
        "degraded": bool(bundle.get("degraded", False)),
        "source": bundle.get("source", "graph"),
        "estimated_tokens": int(bundle.get("estimated_tokens", 0)),
        "baseline_tokens": int(bundle.get("baseline_tokens", 0)),
        "savings_pct": float(bundle.get("savings_pct", 0.0)),
    }


def _chunk_text(text: str, chunk_size: int = 36) -> List[str]:
    if not text:
        return []
    return [text[i : i + chunk_size] for i in range(0, len(text), chunk_size)]


async def stream_agent_run(
    messages: List[Dict[str, str]],
    context_bundle: Optional[Dict[str, Any]],
    root_path: Optional[str] = None,
) -> AsyncGenerator[Dict[str, Any], None]:
    """Execute LangGraph Planner -> Coder -> Reviewer and stream stage & approved token events."""
    bundle = context_bundle or {}
    initial_state: AgentState = {
        "messages": list(messages or []),
        "user_query": _extract_user_query(messages or []),
        "context_text": str(bundle.get("context_text") or ""),
        "context_meta": _summarize_context_meta(bundle),
        "root_path": root_path,
        "plan": "",
        "code_draft": "",
        "review_verdict": "",
        "review_feedback": "",
        "revision_count": 0,
        "approved": False,
        "final_response": "",
        "proposed_changes": [],
    }

    stage_queue: asyncio.Queue = asyncio.Queue()

    async def _run_graph() -> AgentState:
        try:
            return await AGENT_GRAPH.ainvoke(
                initial_state,
                config={"configurable": {"stage_queue": stage_queue}},
            )
        finally:
            await stage_queue.put(None)

    graph_task = asyncio.create_task(_run_graph())

    try:
        # Emit typed metadata frame preserving savings_pct, estimated_tokens, baseline_tokens
        yield {
            "type": "meta",
            "context_meta": dict(initial_state["context_meta"]),
        }

        while True:
            item = await stage_queue.get()
            if item is None:
                break
            yield item

        final_state = await asyncio.wait_for(graph_task, timeout=120.0)

        final_response = final_state.get("final_response") or clean_agent_response(
            final_state.get("code_draft") or ""
        )
        for token in _chunk_text(final_response):
            yield {"type": "token", "token": token}

        yield {
            "type": "result",
            "final_response": final_response,
            "proposed_changes": list(final_state.get("proposed_changes") or []),
            "plan": final_state.get("plan", ""),
            "review_verdict": final_state.get("review_verdict", "APPROVED"),
            "approved": bool(final_state.get("approved", True)),
            "revision_count": int(final_state.get("revision_count", 0)),
            "context_meta": dict(final_state.get("context_meta") or initial_state["context_meta"]),
        }
    except (asyncio.CancelledError, GeneratorExit):
        if not graph_task.done():
            graph_task.cancel()
        raise
    except asyncio.TimeoutError:
        if not graph_task.done():
            graph_task.cancel()
        raise NemotronAPIError("TIMEOUT", "Agent run timed out after 120 seconds.")
    finally:
        if not graph_task.done():
            graph_task.cancel()


async def call_nemotron_stream(
    messages: List[Dict[str, str]],
    workspace_files: Optional[List[str]] = None,
    context_bundle: Optional[Dict[str, Any]] = None,
    root_path: Optional[str] = None,
) -> AsyncGenerator[str, None]:
    """Compatibility wrapper routing through the LangGraph StateGraph and yielding approved text tokens."""
    if context_bundle is None:
        file_list_str = "\n".join(f"- {f}" for f in (workspace_files or [])[:50])
        context_bundle = {
            "context_text": f"Workspace Files:\n{file_list_str}" if file_list_str else "",
            "matched_symbols": [],
            "memory_items": [],
            "git_commits": [],
            "degraded": False,
            "source": "workspace_files",
        }

    async for event in stream_agent_run(
        messages, context_bundle, root_path=root_path
    ):
        if event.get("type") == "token" and event.get("token"):
            yield event["token"]
