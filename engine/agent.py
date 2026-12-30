import asyncio
import json
import os
import posixpath
import re
import subprocess
from typing import Any, AsyncGenerator, Dict, List, Optional, TypedDict

import httpx
from dotenv import find_dotenv, load_dotenv
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, StateGraph

import database as db
import tool_runtime
import v2_v3

load_dotenv(find_dotenv())

ACTIVE_PROVIDER = os.getenv("INTELLEGO_LLM_PROVIDER", "nemotron")
NEMOTRON_API_KEY = os.getenv("NEMOTRON_API_KEY") or os.getenv("NVIDIA_API_KEY") or ""
API_URL = os.getenv("NVIDIA_API_URL", "https://integrate.api.nvidia.com/v1/chat/completions")
MODEL_NAME = os.getenv("NEMOTRON_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b")

AGENT_ROLES: List[Dict[str, Any]] = [
    {"id": "planner", "name": "Planner", "tier": "V1/Core", "role": "Query decomposition, skill routing, and workspace search."},
    {"id": "architect", "name": "Architect", "tier": "V2/Advanced", "role": "Module boundary design, dependency topology, and Mermaid blueprints."},
    {"id": "debugger", "name": "Debugger", "tier": "V2/Advanced", "role": "Stack-trace localization and 1-hop caller/callee root-cause tracing."},
    {"id": "security_auditor", "name": "Security Auditor", "tier": "V2/Advanced", "role": "Static SAST, secret leak detection, CWE classification, and remediation."},
    {"id": "tester", "name": "Tester", "tier": "V2/Advanced", "role": "AST-grounded unit/regression test suite design and preview generation."},
    {"id": "documenter", "name": "Documenter", "tier": "V2/Advanced", "role": "OpenAPI specs, sequence/Mermaid diagrams, migration notes, and commit synthesis."},
    {"id": "coder", "name": "Coder", "tier": "V1/Core", "role": "Solution synthesis and workspace-contained <proposed_change> generation."},
    {"id": "reviewer", "name": "Reviewer", "tier": "V1/Core", "role": "Containment verification, secret sanitization, and bounded revision gate."},
]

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


class AgentState(TypedDict, total=False):
    messages: List[Dict[str, str]]
    user_query: str
    effective_query: str
    context_text: str
    context_meta: Dict[str, Any]
    root_path: Optional[str]
    db_path: Optional[str]
    workspace_id: Optional[str]
    agent_mode: str
    active_skill: Optional[Dict[str, Any]]
    target_specialists: List[str]
    completed_specialists: List[str]
    specialist_notes: Dict[str, str]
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


def _get_effective_api_key(provider: Optional[str] = None) -> str:
    pid = v2_v3.normalize_provider_id(provider or ACTIVE_PROVIDER)
    if pid == "nemotron":
        key = (NEMOTRON_API_KEY or "").strip()
        if key and key != "your_nvidia_nemotron_api_key_here":
            return key
    return v2_v3.get_provider_api_key(pid, nemotron_fallback=NEMOTRON_API_KEY)


def _is_mock_mode() -> bool:
    if os.getenv("INTELLEGO_MOCK_LLM") == "1":
        return True
    pid = v2_v3.normalize_provider_id(ACTIVE_PROVIDER)
    if pid == "ollama":
        return os.getenv("INTELLEGO_MOCK_LLM") != "0" and os.getenv("OLLAMA_LIVE") != "1"
    return not bool(_get_effective_api_key(pid))


def _sanitize_secrets(text: str) -> str:
    """Redact any accidental provider API key occurrences from output text."""
    if not text:
        return text
    key = (NEMOTRON_API_KEY or "").strip()
    extras = [key] if key and key != "your_nvidia_nemotron_api_key_here" else []
    return v2_v3.redact_all_secrets(text, extras)


def _has_secret_leak(text: str) -> bool:
    if not text:
        return False
    key = (NEMOTRON_API_KEY or "").strip()
    extras = [key] if key and key != "your_nvidia_nemotron_api_key_here" else []
    return v2_v3.has_any_secret_leak(text, extras)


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


async def _call_active_llm_chat(
    messages: List[Dict[str, str]],
    temperature: float = 0.2,
    max_tokens: int = 2048,
) -> str:
    """Dispatch chat completion through the configured V3 Multi-Provider adapter."""
    pid = v2_v3.normalize_provider_id(ACTIVE_PROVIDER)
    if pid == "nemotron":
        return await _call_nemotron_chat(
            messages, temperature=temperature, max_tokens=max_tokens
        )
    return await v2_v3.call_external_provider_chat(
        provider=pid,
        model=MODEL_NAME,
        api_base=API_URL,
        api_key=_get_effective_api_key(pid),
        messages=messages,
        error_cls=NemotronAPIError,
        temperature=temperature,
        max_tokens=max_tokens,
        max_retries=MAX_RETRIES,
        backoff_base=RETRY_BACKOFF_BASE,
        timeout_seconds=REQUEST_TIMEOUT_SECONDS,
        http_client_cls=httpx.AsyncClient,
        sleep_fn=asyncio.sleep,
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
    db_path = state.get("db_path")
    workspace_id = state.get("workspace_id")
    agent_mode = (state.get("agent_mode") or "core").strip().lower()

    conn = None
    try:
        if db_path and os.path.isfile(db_path):
            conn = db.get_connection(db_path)
        skill_info = v2_v3.parse_skill_invocation(
            user_query, root_path=root_path, conn=conn, workspace_id=workspace_id
        )
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass

    effective_query = skill_info["cleanQuery"] or user_query
    active_skill = skill_info["skill"]
    target_specialists: List[str] = []
    if skill_info["invoked"]:
        target_specialists = list(skill_info["specialists"])
    elif agent_mode == "full":
        target_specialists = ["architect", "security_auditor", "tester", "documenter"]
        if any(w in user_query.lower() for w in ("bug", "error", "traceback", "exception", "crash", "debug")):
            target_specialists.insert(1, "debugger")
    elif agent_mode in v2_v3._ALLOWED_SPECIALISTS:
        target_specialists = [agent_mode]

    search_hits: List[Dict[str, Any]] = []
    if root_path and os.path.isdir(root_path):
        for term in _extract_search_terms(effective_query):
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

    base_updates: Dict[str, Any] = {
        "effective_query": effective_query,
        "active_skill": active_skill,
        "target_specialists": target_specialists,
        "completed_specialists": [],
        "specialist_notes": dict(state.get("specialist_notes") or {}),
    }

    if _is_mock_mode():
        sym_count = context_meta.get("matched_symbol_count", 0)
        mem_count = context_meta.get("memory_count", 0)
        degraded = bool(context_meta.get("degraded", False))
        edit_intent = _has_edit_intent(effective_query)
        target_file = _extract_target_filename(effective_query) if edit_intent else None
        action_desc = (
            f"Propose workspace-contained edit for `{target_file}` via <proposed_change>."
            if edit_intent
            else "Answer user query directly using Knowledge Graph and Project Memory context."
        )
        plan_lines = [
            f"1. Query Goal: {effective_query.strip() or 'General inquiry'}",
            f"2. Context Retrieved: {sym_count} symbols, {mem_count} memory entries (degraded={degraded})",
            f"3. Action Strategy: {action_desc}",
        ]
        if active_skill:
            plan_lines.append(
                f"4. Active Skill: {active_skill['slash']} -> specialist(s): {', '.join(target_specialists)}"
            )
        elif target_specialists:
            plan_lines.append(f"4. Multi-Agent Pipeline: {', '.join(target_specialists)}")
        if search_summary:
            plan_lines.append(f"5. Workspace Search Matches:\n{search_summary}")
        base_updates["plan"] = "\n".join(plan_lines)
        return base_updates

    skill_directive = ""
    if active_skill:
        skill_directive = (
            f"\nActive Skill: {active_skill['slash']} ({active_skill['name']}) — {active_skill['description']}\n"
        )
        if active_skill.get("prompt"):
            skill_directive += f"Skill Prompt Directive: {active_skill['prompt']}\n"

    planner_system = (
        "You are the Planner node in Intellego's LangGraph multi-agent runtime.\n"
        "Produce a concise, structured engineering plan (max 6 bullet points) based strictly on the "
        "Context Engine slice and workspace search hits.\n"
        "Do NOT write full file contents yet. Identify target relative file paths if edits are needed."
        + skill_directive
    )
    planner_user = (
        f"User Query:\n{effective_query}\n\n"
        f"Context Engine Slice:\n{context_text or '(empty)'}\n\n"
        f"Workspace Search Hits:\n{search_summary or '(none)'}"
    )
    plan_text = await _call_active_llm_chat(
        [
            {"role": "system", "content": planner_system},
            {"role": "user", "content": planner_user},
        ],
        temperature=0.1,
        max_tokens=512,
    )
    base_updates["plan"] = plan_text.strip() or f"Analyze and answer: {effective_query}"
    return base_updates


async def architect_node(
    state: AgentState, config: Optional[RunnableConfig] = None
) -> Dict[str, Any]:
    """V2 Specialist Node: Module boundary analysis, architecture blueprint & dependency topology."""
    await _emit_stage(
        config, "architect", "Architect: mapping module boundaries & dependency topology..."
    )
    query = state.get("effective_query") or state.get("user_query", "")
    context_text = state.get("context_text", "")
    done = list(state.get("completed_specialists") or []) + ["architect"]
    notes = dict(state.get("specialist_notes") or {})

    if _is_mock_mode():
        sym_lines = [
            ln.strip()
            for ln in context_text.splitlines()
            if ln.strip().startswith("- [")
        ][:8]
        sym_block = "\n".join(sym_lines) if sym_lines else "- Indexed workspace graph active."
        notes["architect"] = (
            f"### Architect Blueprint\n"
            f"- **Focus:** {query}\n"
            f"- **Graph Symbols Inspected:**\n{sym_block}\n"
            f"- **Boundary Rule:** Keep transport, domain logic, and persistence isolated behind explicit contracts."
        )
        return {"completed_specialists": done, "specialist_notes": notes}

    arch_text = await _call_active_llm_chat(
        [
            {
                "role": "system",
                "content": (
                    "You are Intellego's V2 Architect agent. Analyze module boundaries, symbol coupling, "
                    "and architectural patterns from the Context Engine slice. Include a compact Mermaid diagram when helpful."
                ),
            },
            {"role": "user", "content": f"Query: {query}\n\nContext:\n{context_text[:4000]}"},
        ],
        temperature=0.15,
        max_tokens=700,
    )
    notes["architect"] = arch_text.strip()
    return {"completed_specialists": done, "specialist_notes": notes}


async def debugger_node(
    state: AgentState, config: Optional[RunnableConfig] = None
) -> Dict[str, Any]:
    """V2 Specialist Node: Error localization and 1-hop caller/callee root-cause trace."""
    await _emit_stage(
        config, "debugger", "Debugger: tracing call paths & localizing root cause..."
    )
    query = state.get("effective_query") or state.get("user_query", "")
    root_path = state.get("root_path")
    context_text = state.get("context_text", "")
    done = list(state.get("completed_specialists") or []) + ["debugger"]
    notes = dict(state.get("specialist_notes") or {})

    hits: List[str] = []
    if root_path and os.path.isdir(root_path):
        for term in _extract_search_terms(query):
            try:
                for h in tool_runtime.search_workspace(root_path, term, max_results=4):
                    hits.append(f"`{h['filePath']}:{h['line']}` — `{h['snippet']}`")
            except Exception:
                continue

    if _is_mock_mode():
        hit_str = "\n".join(f"- {x}" for x in hits[:5]) or "- No direct exception token hits; verify symbol inputs and boundary conditions."
        notes["debugger"] = (
            f"### Debugger Root-Cause Trace\n"
            f"- **Symptom:** {query}\n"
            f"- **Candidate Call Sites:**\n{hit_str}"
        )
        return {"completed_specialists": done, "specialist_notes": notes}

    dbg_text = await _call_active_llm_chat(
        [
            {
                "role": "system",
                "content": "You are Intellego's V2 Debugger agent. Pinpoint root cause and affected symbol callers/callees concisely.",
            },
            {
                "role": "user",
                "content": f"Symptom: {query}\n\nSearch Hits:\n{chr(10).join(hits)}\n\nContext:\n{context_text[:3500]}",
            },
        ],
        temperature=0.1,
        max_tokens=600,
    )
    notes["debugger"] = dbg_text.strip()
    return {"completed_specialists": done, "specialist_notes": notes}


async def security_auditor_node(
    state: AgentState, config: Optional[RunnableConfig] = None
) -> Dict[str, Any]:
    """V2 Specialist Node: Deterministic SAST + secret scan & working-tree diff audit."""
    await _emit_stage(
        config, "security_auditor", "Security Auditor: running SAST, CWE & secret scan..."
    )
    root_path = state.get("root_path")
    db_path = state.get("db_path")
    workspace_id = state.get("workspace_id")
    active_skill = state.get("active_skill") or {}
    done = list(state.get("completed_specialists") or []) + ["security_auditor"]
    notes = dict(state.get("specialist_notes") or {})

    scan_report = {"scannedFiles": 0, "summary": {"total": 0, "critical": 0, "high": 0, "medium": 0, "low": 0}, "findings": []}
    if root_path and os.path.isdir(root_path):
        conn = None
        try:
            if db_path and os.path.isfile(db_path):
                conn = db.get_connection(db_path)
            scan_report = v2_v3.scan_workspace_security(
                root_path, conn=conn, workspace_id=workspace_id, max_findings=25
            )
        except Exception:
            pass
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    diff_note = ""
    if active_skill.get("slash") == "/reviewer" and root_path and os.path.isdir(root_path):
        try:
            res = subprocess.run(
                ["git", "diff", "--stat", "HEAD", "--", ":^.intellego"],
                cwd=root_path,
                capture_output=True,
                text=True,
                timeout=3.0,
                check=False,
            )
            if res.returncode == 0 and res.stdout.strip():
                diff_note = f"\n- **Working Tree Diff Stat:**\n```\n{res.stdout.strip()[:600]}\n```"
        except Exception:
            pass

    summ = scan_report["summary"]
    finding_lines = [
        f"- **[{f['severity'].upper()} / {f['cwe']}]** `{f['filePath']}:{f['line']}` ({f['category']}): {f['remediation']}"
        for f in scan_report["findings"][:8]
    ]
    findings_md = "\n".join(finding_lines) if finding_lines else "- Zero static security findings detected across scanned workspace files."

    notes["security_auditor"] = (
        f"### Security & Review Audit ({scan_report['scannedFiles']} file(s) scanned)\n"
        f"- **Summary:** {summ['total']} total ({summ['critical']} critical, {summ['high']} high, {summ['medium']} medium, {summ['low']} low)"
        f"{diff_note}\n"
        f"{findings_md}"
    )
    return {"completed_specialists": done, "specialist_notes": notes}


async def tester_node(
    state: AgentState, config: Optional[RunnableConfig] = None
) -> Dict[str, Any]:
    """V2 Specialist Node: Discover testable functions/classes and prepare unit test preview."""
    await _emit_stage(
        config, "tester", "Tester: analyzing AST signatures for automated unit tests..."
    )
    query = state.get("effective_query") or state.get("user_query", "")
    root_path = state.get("root_path")
    db_path = state.get("db_path")
    workspace_id = state.get("workspace_id")
    done = list(state.get("completed_specialists") or []) + ["tester"]
    notes = dict(state.get("specialist_notes") or {})

    candidate_file: Optional[str] = None
    for m in _FILENAME_RE.finditer(query):
        cand = m.group(1).strip().replace("\\", "/")
        if not cand.startswith("."):
            candidate_file = cand
            break

    symbols: List[Dict[str, Any]] = []
    if db_path and workspace_id and os.path.isfile(db_path):
        conn = None
        try:
            conn = db.get_connection(db_path)
            symbols = db.get_symbols(conn, workspace_id)
        except Exception:
            symbols = []
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    if not candidate_file and symbols:
        for s in symbols:
            fp = (s.get("file_path") or "").replace("\\", "/")
            if fp.endswith((".py", ".js", ".ts")) and not os.path.basename(fp).startswith("test"):
                candidate_file = fp
                break

    generated_block = ""
    if root_path and candidate_file and os.path.isdir(root_path):
        try:
            abs_cand = tool_runtime.validate_workspace_path(root_path, candidate_file)
            if os.path.isfile(abs_cand):
                gen = v2_v3.generate_test_preview(root_path, candidate_file, symbols=symbols)
                prev = gen["preview"]
                # Remove temporary preview created during planning; Coder/Main creates the official preview from <proposed_change>
                tool_runtime.pending_previews.pop(prev["id"], None)
                generated_block = (
                    f"\n<proposed_change file=\"{gen['testFile']}\">\n"
                    f"{prev['proposed_content'].rstrip()}\n"
                    f"</proposed_change>"
                )
                notes["tester_proposed_block"] = generated_block
                notes["tester_target_file"] = gen["testFile"]
        except Exception:
            pass

    notes["tester"] = (
        f"### Testing Automation Plan\n"
        f"- **Target Source:** `{candidate_file or 'workspace'}`\n"
        f"- **Indexed Symbols Available:** {len(symbols)}\n"
        f"- **Test Artifact:** `{notes.get('tester_target_file', 'unit test suite')}` queued for diff preview."
    )
    return {"completed_specialists": done, "specialist_notes": notes}


async def documenter_node(
    state: AgentState, config: Optional[RunnableConfig] = None
) -> Dict[str, Any]:
    """V2 Specialist Node: Conventional Commit synthesis, API specs, and Mermaid documentation."""
    await _emit_stage(
        config, "documenter", "Documenter: synthesizing repository docs & git summary..."
    )
    root_path = state.get("root_path")
    active_skill = state.get("active_skill") or {}
    done = list(state.get("completed_specialists") or []) + ["documenter"]
    notes = dict(state.get("specialist_notes") or {})

    if active_skill.get("slash") == "/commit" and root_path and os.path.isdir(root_path):
        changed_files: List[str] = []
        try:
            st = subprocess.run(
                ["git", "status", "--porcelain"],
                cwd=root_path,
                capture_output=True,
                text=True,
                timeout=3.0,
                check=False,
            )
            if st.returncode == 0:
                for ln in st.stdout.splitlines():
                    if len(ln) > 3:
                        fp = ln[3:].strip().strip('"').replace("\\", "/")
                        if not fp.startswith(".intellego"):
                            changed_files.append(fp)
        except Exception:
            pass

        scope = posixpath.dirname(changed_files[0]).split("/")[0] if changed_files and "/" in changed_files[0] else "workspace"
        summary_target = ", ".join(os.path.basename(f) for f in changed_files[:3]) if changed_files else "repository state"
        suggested = f"feat({scope}): update {summary_target}"
        notes["documenter"] = (
            f"### Conventional Commit Proposal\n"
            f"- **Changed Files ({len(changed_files)}):** {', '.join(f'`{f}`' for f in changed_files[:8]) or 'clean working tree'}\n"
            f"- **Suggested Commit Message:** `{suggested}`"
        )
        return {"completed_specialists": done, "specialist_notes": notes}

    notes["documenter"] = (
        "### Documentation Synthesis\n"
        "- Available preview-gated targets via `POST /docs/generate`: `README.md`, `ARCHITECTURE.md`, `API_SPEC.md`, `DIAGRAMS.md`, `MIGRATION_GUIDE.md`."
    )
    return {"completed_specialists": done, "specialist_notes": notes}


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

    user_query = state.get("effective_query") or state.get("user_query", "")
    raw_user_query = state.get("user_query", "")
    context_text = state.get("context_text", "")
    context_meta = state.get("context_meta") or {}
    plan = state.get("plan", "")
    review_feedback = state.get("review_feedback", "")
    messages = state.get("messages") or []
    root_path = state.get("root_path")
    specialist_notes = state.get("specialist_notes") or {}
    active_skill = state.get("active_skill")

    visible_notes = [
        val for key, val in specialist_notes.items()
        if not key.startswith("tester_") and val
    ]
    notes_markdown = "\n\n".join(visible_notes)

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
            skill_banner = (
                f"**Active Skill:** `{active_skill['slash']}` ({active_skill['name']})\n\n"
                if active_skill
                else ""
            )
            tester_block = specialist_notes.get("tester_proposed_block", "")
            draft = (
                f"{header}"
                f"{skill_banner}"
                f'Hello! You asked: *"{raw_user_query or user_query}"*\n\n'
                f"Context Engine retrieved **{sym_count}** relevant symbols and **{mem_count}** project memory item(s)."
                f"{degraded_note}"
            )
            if notes_markdown:
                draft += f"\n\n{notes_markdown}"
            if tester_block:
                draft += f"\n{tester_block}"
            else:
                draft += '\n\nAsk me to `"create <filename>"` (e.g., *create test.js*) to test the LangGraph → Diff Preview → Apply workflow!'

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
    if notes_markdown:
        coder_system += "Specialist Agent Findings:\n" + notes_markdown + "\n\n"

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

    draft = await _call_active_llm_chat(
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
        verdict_raw = await _call_active_llm_chat(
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


def _route_next_specialist_or_coder(state: AgentState) -> str:
    targets = state.get("target_specialists") or []
    completed = set(state.get("completed_specialists") or [])
    for spec in targets:
        if spec in v2_v3._ALLOWED_SPECIALISTS and spec not in completed:
            return spec
    return "coder"


def _route_after_reviewer(state: AgentState) -> str:
    if state.get("approved", False):
        return END
    return "coder"


def build_agent_graph():
    """Build and compile the V2 Multi-Agent LangGraph StateGraph."""
    workflow = StateGraph(AgentState)
    workflow.add_node("planner", planner_node)
    workflow.add_node("architect", architect_node)
    workflow.add_node("debugger", debugger_node)
    workflow.add_node("security_auditor", security_auditor_node)
    workflow.add_node("tester", tester_node)
    workflow.add_node("documenter", documenter_node)
    workflow.add_node("coder", coder_node)
    workflow.add_node("reviewer", reviewer_node)

    specialist_targets = {
        "architect": "architect",
        "debugger": "debugger",
        "security_auditor": "security_auditor",
        "tester": "tester",
        "documenter": "documenter",
        "coder": "coder",
    }

    workflow.set_entry_point("planner")
    workflow.add_conditional_edges("planner", _route_next_specialist_or_coder, specialist_targets)
    for spec_name in ("architect", "debugger", "security_auditor", "tester", "documenter"):
        workflow.add_conditional_edges(spec_name, _route_next_specialist_or_coder, specialist_targets)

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
    agent_mode: str = "core",
    db_path: Optional[str] = None,
    workspace_id: Optional[str] = None,
) -> AsyncGenerator[Dict[str, Any], None]:
    """Execute LangGraph Multi-Agent runtime and stream stage & approved token events."""
    bundle = context_bundle or {}
    raw_query = _extract_user_query(messages or [])
    initial_state: AgentState = {
        "messages": list(messages or []),
        "user_query": raw_query,
        "effective_query": raw_query,
        "context_text": str(bundle.get("context_text") or ""),
        "context_meta": _summarize_context_meta(bundle),
        "root_path": root_path,
        "db_path": db_path,
        "workspace_id": workspace_id,
        "agent_mode": (agent_mode or "core").strip().lower(),
        "active_skill": None,
        "target_specialists": [],
        "completed_specialists": [],
        "specialist_notes": {},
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
            "active_skill": final_state.get("active_skill"),
            "completed_specialists": list(final_state.get("completed_specialists") or []),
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
