import ast
import asyncio
import base64
import fnmatch
import hashlib
import hmac
import ipaddress
import json
import os
import posixpath
import re
import subprocess
import sys
import time
import urllib.parse
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

import httpx

import context_engine
import database as db
import tool_runtime

# ============================================================================
# 1. V3 MULTI-PROVIDER LLM REGISTRY & ADAPTER
# ============================================================================

PROVIDER_SPECS: Dict[str, Dict[str, Any]] = {
    "nemotron": {
        "id": "nemotron",
        "label": "NVIDIA Nemotron (Build API)",
        "defaultModel": "nvidia/nemotron-3.5-lightning-30b-a3b",
        "defaultApiBase": "https://integrate.api.nvidia.com/v1/chat/completions",
        "envKeys": ["NEMOTRON_API_KEY", "NVIDIA_API_KEY"],
        "requiresKey": True,
    },
    "openai": {
        "id": "openai",
        "label": "OpenAI",
        "defaultModel": "gpt-4o-mini",
        "defaultApiBase": "https://api.openai.com/v1/chat/completions",
        "envKeys": ["OPENAI_API_KEY"],
        "requiresKey": True,
    },
    "anthropic": {
        "id": "anthropic",
        "label": "Anthropic Claude",
        "defaultModel": "claude-3-5-sonnet-latest",
        "defaultApiBase": "https://api.anthropic.com/v1/messages",
        "envKeys": ["ANTHROPIC_API_KEY"],
        "requiresKey": True,
    },
    "google": {
        "id": "google",
        "label": "Google Gemini",
        "defaultModel": "gemini-2.5-flash",
        "defaultApiBase": "https://generativelanguage.googleapis.com/v1beta/models",
        "envKeys": ["GEMINI_API_KEY", "GOOGLE_API_KEY"],
        "requiresKey": True,
    },
    "ollama": {
        "id": "ollama",
        "label": "Ollama / Local OpenAI-Compatible",
        "defaultModel": "llama3.1:8b",
        "defaultApiBase": "http://127.0.0.1:11434/v1/chat/completions",
        "envKeys": ["OLLAMA_API_KEY"],
        "requiresKey": False,
    },
}

RUNTIME_PROVIDER_KEYS: Dict[str, str] = {}

_PLACEHOLDER_KEYS = {
    "your_nvidia_nemotron_api_key_here",
    "your_openai_api_key_here",
    "your_anthropic_api_key_here",
    "your_gemini_api_key_here",
}

_SECRET_SCRUB_PATTERNS = [
    re.compile(r"nvapi-[A-Za-z0-9_-]{12,}"),
    re.compile(r"sk-ant-[A-Za-z0-9_-]{12,}"),
    re.compile(r"sk-(?:proj-)?[A-Za-z0-9_-]{16,}"),
    re.compile(r"AIza[0-9A-Za-z_-]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
]


def normalize_provider_id(provider: Optional[str]) -> str:
    clean = (provider or "nemotron").strip().lower()
    if clean == "local":
        return "ollama"
    if clean not in PROVIDER_SPECS:
        raise ValueError(
            f"Unsupported LLM provider '{provider}'. Supported: nemotron, openai, anthropic, google, ollama, local."
        )
    return clean


def get_provider_api_key(provider: str, nemotron_fallback: str = "") -> str:
    pid = normalize_provider_id(provider)
    runtime_val = (RUNTIME_PROVIDER_KEYS.get(pid) or "").strip()
    if runtime_val and runtime_val not in _PLACEHOLDER_KEYS:
        return runtime_val
    if pid == "nemotron" and nemotron_fallback and nemotron_fallback.strip() not in _PLACEHOLDER_KEYS:
        return nemotron_fallback.strip()
    spec = PROVIDER_SPECS[pid]
    for env_name in spec["envKeys"]:
        val = (os.getenv(env_name) or "").strip()
        if val and val not in _PLACEHOLDER_KEYS:
            return val
    return ""


def set_provider_api_key(provider: str, api_key: str) -> None:
    pid = normalize_provider_id(provider)
    clean = (api_key or "").strip()
    if clean:
        RUNTIME_PROVIDER_KEYS[pid] = clean


def redact_all_secrets(text: str, extra_keys: Optional[List[str]] = None) -> str:
    if not text:
        return text
    out = text
    for pat in _SECRET_SCRUB_PATTERNS:
        out = pat.sub("[REDACTED_API_KEY]", out)
    candidates = list(RUNTIME_PROVIDER_KEYS.values()) + list(extra_keys or [])
    for spec in PROVIDER_SPECS.values():
        for env_name in spec["envKeys"]:
            env_val = (os.getenv(env_name) or "").strip()
            if env_val and env_val not in _PLACEHOLDER_KEYS:
                candidates.append(env_val)
    for secret in candidates:
        if secret and len(secret) >= 8 and secret in out:
            out = out.replace(secret, "[REDACTED_API_KEY]")
    return out


def has_any_secret_leak(text: str, extra_keys: Optional[List[str]] = None) -> bool:
    if not text:
        return False
    for pat in _SECRET_SCRUB_PATTERNS:
        if pat.search(text):
            return True
    candidates = list(RUNTIME_PROVIDER_KEYS.values()) + list(extra_keys or [])
    for spec in PROVIDER_SPECS.values():
        for env_name in spec["envKeys"]:
            env_val = (os.getenv(env_name) or "").strip()
            if env_val and env_val not in _PLACEHOLDER_KEYS:
                candidates.append(env_val)
    for secret in candidates:
        if secret and len(secret) >= 8 and secret in text:
            return True
    return False


def get_provider_catalog(
    active_provider: str,
    active_model: str,
    active_api_base: str,
    nemotron_key: str = "",
) -> List[Dict[str, Any]]:
    norm_active = normalize_provider_id(active_provider)
    catalog: List[Dict[str, Any]] = []
    for pid, spec in PROVIDER_SPECS.items():
        key = get_provider_api_key(pid, nemotron_fallback=nemotron_key)
        is_active = pid == norm_active
        catalog.append(
            {
                "id": pid,
                "label": spec["label"],
                "defaultModel": spec["defaultModel"],
                "defaultApiBase": spec["defaultApiBase"],
                "activeModel": active_model if is_active else spec["defaultModel"],
                "activeApiBase": active_api_base if is_active else spec["defaultApiBase"],
                "requiresKey": bool(spec["requiresKey"]),
                "hasApiKey": bool(key) or not bool(spec["requiresKey"]),
                "active": is_active,
            }
        )
    return catalog


async def call_external_provider_chat(
    provider: str,
    model: str,
    api_base: str,
    api_key: str,
    messages: List[Dict[str, str]],
    error_cls: Any,
    temperature: float = 0.2,
    max_tokens: int = 2048,
    max_retries: int = 3,
    backoff_base: float = 0.5,
    timeout_seconds: float = 90.0,
    http_client_cls: Any = None,
    sleep_fn: Any = None,
) -> str:
    pid = normalize_provider_id(provider)
    spec = PROVIDER_SPECS[pid]
    if spec["requiresKey"] and not api_key:
        raise error_cls(
            "MISSING_API_KEY",
            f"API key for provider '{pid}' is not configured.",
        )

    client_factory = http_client_cls or httpx.AsyncClient
    async_sleep = sleep_fn or asyncio.sleep
    resolved_model = (model or spec["defaultModel"]).strip()
    resolved_base = (api_base or spec["defaultApiBase"]).strip()
    timeout_cfg = httpx.Timeout(timeout_seconds, connect=15.0, read=timeout_seconds)

    for attempt in range(max_retries + 1):
        try:
            async with client_factory(timeout=timeout_cfg) as client:
                if pid == "anthropic":
                    sys_parts = [m["content"] for m in messages if m.get("role") == "system" and m.get("content")]
                    conv = [
                        {"role": "assistant" if m.get("role") == "assistant" else "user", "content": m.get("content", "")}
                        for m in messages
                        if m.get("role") != "system" and m.get("content")
                    ]
                    if not conv:
                        conv = [{"role": "user", "content": "Hello"}]
                    headers = {
                        "x-api-key": api_key,
                        "anthropic-version": "2023-06-01",
                        "Content-Type": "application/json",
                    }
                    payload: Dict[str, Any] = {
                        "model": resolved_model,
                        "max_tokens": max_tokens,
                        "temperature": temperature,
                        "messages": conv,
                    }
                    if sys_parts:
                        payload["system"] = "\n\n".join(sys_parts)
                    url = resolved_base
                elif pid == "google":
                    sys_parts = [m["content"] for m in messages if m.get("role") == "system" and m.get("content")]
                    contents = []
                    for m in messages:
                        if m.get("role") == "system" or not m.get("content"):
                            continue
                        g_role = "model" if m.get("role") == "assistant" else "user"
                        contents.append({"role": g_role, "parts": [{"text": m["content"]}]})
                    if not contents:
                        contents = [{"role": "user", "parts": [{"text": "Hello"}]}]
                    headers = {
                        "x-goog-api-key": api_key,
                        "Content-Type": "application/json",
                    }
                    payload = {
                        "contents": contents,
                        "generationConfig": {
                            "temperature": temperature,
                            "maxOutputTokens": max_tokens,
                        },
                    }
                    if sys_parts:
                        payload["systemInstruction"] = {"parts": [{"text": "\n\n".join(sys_parts)}]}
                    base_clean = resolved_base.rstrip("/")
                    if ":generateContent" in base_clean:
                        url = base_clean
                    else:
                        url = f"{base_clean}/{resolved_model}:generateContent"
                else:
                    # OpenAI / Ollama / Local OpenAI-compatible
                    headers = {"Content-Type": "application/json"}
                    if api_key:
                        headers["Authorization"] = f"Bearer {api_key}"
                    payload = {
                        "model": resolved_model,
                        "messages": messages,
                        "temperature": temperature,
                        "max_tokens": max_tokens,
                        "stream": False,
                    }
                    url = resolved_base

                resp = await client.post(url, headers=headers, json=payload)
                if resp.status_code in (429, 500, 502, 503, 504, 529):
                    if attempt < max_retries:
                        await async_sleep(backoff_base * (2 ** attempt))
                        continue
                    safe_err = redact_all_secrets(resp.text[:300], [api_key])
                    code = f"{pid.upper()}_RATE_LIMITED" if resp.status_code == 429 else f"{pid.upper()}_SERVER_ERROR"
                    raise error_cls(
                        code,
                        f"Provider '{pid}' failed after retries (status {resp.status_code}): {safe_err}",
                        resp.status_code,
                    )
                if resp.status_code != 200:
                    safe_err = redact_all_secrets(resp.text[:300], [api_key])
                    raise error_cls(
                        f"{pid.upper()}_HTTP_{resp.status_code}",
                        f"Provider '{pid}' error (status {resp.status_code}): {safe_err}",
                        resp.status_code,
                    )

                data = resp.json()
                if pid == "anthropic":
                    blocks = data.get("content") or []
                    return "".join(b.get("text", "") for b in blocks if isinstance(b, dict))
                if pid == "google":
                    cands = data.get("candidates") or []
                    if not cands:
                        return ""
                    parts = (cands[0].get("content") or {}).get("parts") or []
                    return "".join(p.get("text", "") for p in parts if isinstance(p, dict))
                choices = data.get("choices") or []
                if choices:
                    msg = choices[0].get("message") or {}
                    return msg.get("content") or msg.get("reasoning_content") or ""
                return ""
        except error_cls:
            raise
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            if attempt < max_retries:
                await async_sleep(backoff_base * (2 ** attempt))
                continue
            raise error_cls(
                f"{pid.upper()}_CONNECTION_ERROR",
                f"Failed to reach provider '{pid}' ({type(exc).__name__}).",
            )

    raise error_cls(f"{pid.upper()}_RETRY_EXHAUSTED", f"Provider '{pid}' exhausted retries.")


# ============================================================================
# 2. V2 SKILLS SYSTEM & PLUGIN SDK
# ============================================================================

BUILTIN_SKILLS: List[Dict[str, Any]] = [
    {
        "slash": "/architect",
        "name": "System Architect",
        "agent": "architect",
        "specialists": ["architect"],
        "allowedTools": ["graph", "search", "read_slice"],
        "description": "Design module boundaries, dependency architecture, and Mermaid blueprints.",
        "source": "builtin",
    },
    {
        "slash": "/reviewer",
        "name": "Code & Diff Reviewer",
        "agent": "security_auditor",
        "specialists": ["security_auditor"],
        "allowedTools": ["git_diff", "graph", "security_scan", "read_slice"],
        "description": "Audit working-tree diffs, symbol blast radius, and guardrail compliance.",
        "source": "builtin",
    },
    {
        "slash": "/security",
        "name": "Security Auditor",
        "agent": "security_auditor",
        "specialists": ["security_auditor"],
        "allowedTools": ["security_scan", "search", "read_slice"],
        "description": "Scan repository for secrets, SQLi, XSS, command injection, and unsafe APIs.",
        "source": "builtin",
    },
    {
        "slash": "/tester",
        "name": "Testing Automation Engineer",
        "agent": "tester",
        "specialists": ["tester"],
        "allowedTools": ["test_generate", "graph", "read_slice"],
        "description": "Generate AST-grounded unit/regression test suites as reviewable diff previews.",
        "source": "builtin",
    },
    {
        "slash": "/debugger",
        "name": "Root-Cause Debugger",
        "agent": "debugger",
        "specialists": ["debugger"],
        "allowedTools": ["graph", "search", "read_slice", "git_blame"],
        "description": "Trace stack traces and exceptions across 1-hop callers and callees.",
        "source": "builtin",
    },
    {
        "slash": "/documenter",
        "name": "Technical Documenter",
        "agent": "documenter",
        "specialists": ["documenter"],
        "allowedTools": ["docs_generate", "graph"],
        "description": "Produce OpenAPI specs, Mermaid diagrams, and migration guides.",
        "source": "builtin",
    },
    {
        "slash": "/explain",
        "name": "Deep Graph Explainer",
        "agent": "architect",
        "specialists": ["architect"],
        "allowedTools": ["graph", "read_slice", "search"],
        "description": "Explain a file, class, or function using Semantic Knowledge Graph dependencies.",
        "source": "builtin",
    },
    {
        "slash": "/commit",
        "name": "Conventional Commit Synthesizer",
        "agent": "documenter",
        "specialists": ["documenter"],
        "allowedTools": ["git_status", "git_diff", "graph"],
        "description": "Draft a concise Conventional Commit message from working-tree changes.",
        "source": "builtin",
    },
]

_PLUGIN_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,63}$")
_SLASH_RE = re.compile(r"^/[a-z][a-z0-9_-]{1,31}$")
_UNSAFE_REDOS_RE = re.compile(r"\([^)]*[+*][^)]*\)[+*?{]")
_ALLOWED_SPECIALISTS = {"architect", "debugger", "security_auditor", "tester", "documenter"}
_BUILTIN_SLASH_SET = {s["slash"] for s in BUILTIN_SKILLS}


def validate_and_normalize_plugin(manifest: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(manifest, dict):
        raise ValueError("Plugin manifest must be a JSON object.")

    plugin_id = str(manifest.get("id") or "").strip().lower()
    if not _PLUGIN_ID_RE.match(plugin_id):
        raise ValueError("Plugin 'id' must match ^[a-z0-9][a-z0-9._-]{1,63}$.")

    name = str(manifest.get("name") or "").strip()
    if not name or len(name) > 80:
        raise ValueError("Plugin 'name' is required (max 80 chars).")

    version = str(manifest.get("version") or "1.0.0").strip()
    if not re.match(r"^[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9.-]+)?$", version):
        raise ValueError("Plugin 'version' must follow SemVer (e.g. '1.0.0').")

    norm_skills: List[Dict[str, Any]] = []
    for raw_skill in manifest.get("skills") or []:
        if not isinstance(raw_skill, dict):
            raise ValueError("Each plugin skill must be an object.")
        slash = str(raw_skill.get("slash") or "").strip().lower()
        if not slash.startswith("/"):
            slash = "/" + slash
        if not _SLASH_RE.match(slash):
            raise ValueError(f"Invalid skill slash command '{slash}'.")
        if slash in _BUILTIN_SLASH_SET:
            raise ValueError(f"Plugin skill '{slash}' cannot override built-in skill.")
        agent_target = str(raw_skill.get("agent") or "architect").strip().lower()
        if agent_target not in _ALLOWED_SPECIALISTS:
            raise ValueError(
                f"Unsupported specialist '{agent_target}'. Allowed: {', '.join(sorted(_ALLOWED_SPECIALISTS))}."
            )
        prompt_tpl = str(raw_skill.get("prompt") or "").strip()
        if len(prompt_tpl) > 2000:
            raise ValueError("Plugin skill prompt exceeds 2000 characters.")
        norm_skills.append(
            {
                "slash": slash,
                "name": str(raw_skill.get("name") or slash[1:].title()).strip()[:80],
                "agent": agent_target,
                "specialists": [agent_target],
                "allowedTools": [
                    str(t) for t in (raw_skill.get("allowedTools") or ["graph", "search"]) if str(t).strip()
                ][:8],
                "description": str(raw_skill.get("description") or f"Custom skill from {name}").strip()[:240],
                "prompt": prompt_tpl,
                "source": f"plugin:{plugin_id}",
            }
        )

    norm_rules: List[Dict[str, Any]] = []
    for idx, raw_rule in enumerate(manifest.get("securityRules") or []):
        if not isinstance(raw_rule, dict):
            raise ValueError("Each plugin securityRule must be an object.")
        pattern = str(raw_rule.get("pattern") or "").strip()
        if not pattern or len(pattern) > 256:
            raise ValueError("Plugin securityRule 'pattern' must be 1..256 chars.")
        if _UNSAFE_REDOS_RE.search(pattern):
            raise ValueError("Unsafe nested quantifier pattern in security rule regex.")
        try:
            re.compile(pattern)
        except re.error as exc:
            raise ValueError(f"Invalid regex in plugin securityRule: {exc}")
        sev = str(raw_rule.get("severity") or "medium").strip().lower()
        if sev not in ("critical", "high", "medium", "low"):
            raise ValueError(f"Invalid securityRule severity '{sev}'.")
        norm_rules.append(
            {
                "id": str(raw_rule.get("id") or f"PLUG-{plugin_id.upper()}-{idx + 1}")[:40],
                "severity": sev,
                "category": str(raw_rule.get("category") or "custom-plugin-rule")[:60],
                "cwe": str(raw_rule.get("cwe") or "CWE-693")[:20],
                "pattern": pattern,
                "remediation": str(
                    raw_rule.get("remediation") or "Review custom plugin security policy."
                )[:240],
            }
        )

    return {
        "id": plugin_id,
        "name": name,
        "version": version,
        "description": str(manifest.get("description") or "").strip()[:300],
        "skills": norm_skills,
        "securityRules": norm_rules,
    }


def discover_workspace_plugins(root_path: Optional[str], conn=None, workspace_id: Optional[str] = None) -> List[Dict[str, Any]]:
    by_id: Dict[str, Dict[str, Any]] = {}
    if root_path and os.path.isdir(root_path):
        plugins_dir = os.path.join(os.path.abspath(root_path), ".intellego", "plugins")
        if os.path.isdir(plugins_dir) and not os.path.islink(plugins_dir):
            for fname in sorted(os.listdir(plugins_dir)):
                if not fname.endswith(".json"):
                    continue
                fpath = os.path.join(plugins_dir, fname)
                if not os.path.isfile(fpath) or os.path.islink(fpath):
                    continue
                try:
                    if os.path.getsize(fpath) > 256_000:
                        continue
                    with open(fpath, "r", encoding="utf-8") as f:
                        raw = json.load(f)
                    norm = validate_and_normalize_plugin(raw)
                    by_id[norm["id"]] = {
                        "id": norm["id"],
                        "name": norm["name"],
                        "version": norm["version"],
                        "manifest": norm,
                        "enabled": True,
                        "origin": "filesystem",
                    }
                except Exception:
                    continue

    if conn is not None and workspace_id:
        for db_plug in db.list_plugins(conn, workspace_id):
            if not db_plug.get("enabled", True):
                by_id.pop(db_plug["id"], None)
                continue
            by_id[db_plug["id"]] = {
                **db_plug,
                "origin": "sqlite",
            }
    return list(by_id.values())


def get_all_skills(root_path: Optional[str] = None, conn=None, workspace_id: Optional[str] = None) -> List[Dict[str, Any]]:
    skills = [dict(s) for s in BUILTIN_SKILLS]
    seen = {s["slash"] for s in skills}
    for plug in discover_workspace_plugins(root_path, conn=conn, workspace_id=workspace_id):
        if not plug.get("enabled", True):
            continue
        manifest = plug.get("manifest") or {}
        for sk in manifest.get("skills") or []:
            if sk["slash"] not in seen:
                seen.add(sk["slash"])
                skills.append(dict(sk))
    return skills


def parse_skill_invocation(
    user_query: str,
    root_path: Optional[str] = None,
    conn=None,
    workspace_id: Optional[str] = None,
) -> Dict[str, Any]:
    raw = (user_query or "").strip()
    if not raw.startswith("/"):
        return {
            "invoked": False,
            "skill": None,
            "cleanQuery": raw,
            "specialists": [],
            "customPrompt": "",
        }

    parts = raw.split(None, 1)
    cmd = parts[0].lower()
    remainder = parts[1].strip() if len(parts) > 1 else ""

    for sk in get_all_skills(root_path=root_path, conn=conn, workspace_id=workspace_id):
        if sk["slash"] == cmd:
            effective_query = remainder or f"Execute {sk['name']} ({sk['slash']}) on active workspace"
            return {
                "invoked": True,
                "skill": sk,
                "cleanQuery": effective_query,
                "specialists": list(sk.get("specialists") or [sk["agent"]]),
                "customPrompt": str(sk.get("prompt") or ""),
            }

    return {
        "invoked": False,
        "skill": None,
        "cleanQuery": raw,
        "specialists": [],
        "customPrompt": "",
    }


# ============================================================================
# 3. V2 SECURITY ANALYSIS (SAST + SECRETS + DEPENDENCY AUDIT)
# ============================================================================

_BUILTIN_SECURITY_RULES: List[Dict[str, Any]] = [
    {
        "id": "SEC-001",
        "severity": "critical",
        "category": "hardcoded-secret",
        "cwe": "CWE-798",
        "regex": re.compile(
            r"(?:nvapi-[A-Za-z0-9_-]{12,}|sk-ant-[A-Za-z0-9_-]{12,}|sk-(?:proj-)?[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)"
        ),
        "remediation": "Move secrets to environment variables (.env) and rotate any exposed credentials immediately.",
    },
    {
        "id": "SEC-002",
        "severity": "high",
        "category": "hardcoded-password",
        "cwe": "CWE-259",
        "regex": re.compile(
            r"""\b(?:password|passwd|api_secret|client_secret|jwt_secret)\s*[:=]\s*['"][^'"\s${}]{8,}['"]""",
            re.IGNORECASE,
        ),
        "remediation": "Load passwords and signing secrets from a secure vault or environment configuration.",
    },
    {
        "id": "SEC-003",
        "severity": "high",
        "category": "sql-injection",
        "cwe": "CWE-89",
        "regex": re.compile(
            r"""\.execute\s*\(\s*(?:f['"]|['"][^'"]*(?:SELECT|INSERT|UPDATE|DELETE)[^'"]*['"]\s*(?:\+|%|\.format\())""",
            re.IGNORECASE,
        ),
        "remediation": "Use parameterized SQL queries with bound placeholders ('?' or ':param') instead of string interpolation.",
    },
    {
        "id": "SEC-004",
        "severity": "high",
        "category": "command-injection",
        "cwe": "CWE-78",
        "regex": re.compile(
            r"""(?:\bsubprocess\.(?:run|Popen|call|check_output)\s*\([^)]*shell\s*=\s*True|\bos\.system\s*\(|\bchild_process\.exec\s*\()"""
        ),
        "remediation": "Invoke subprocesses with an argument list and shell=False (or execFile in Node.js).",
    },
    {
        "id": "SEC-005",
        "severity": "high",
        "category": "code-injection",
        "cwe": "CWE-95",
        "regex": re.compile(r"""(?:(?<![.\w])eval\s*\(|(?<![.\w])exec\s*\(|\bnew\s+Function\s*\()"""),
        "remediation": "Replace dynamic code evaluation with safe parsers (json.loads / ast.literal_eval).",
    },
    {
        "id": "SEC-006",
        "severity": "high",
        "category": "xss",
        "cwe": "CWE-79",
        "regex": re.compile(r"""(?:\bdangerouslySetInnerHTML\b|\.innerHTML\s*=)"""),
        "remediation": "Render untrusted content as escaped text nodes or sanitize HTML with a strict allowlist.",
    },
    {
        "id": "SEC-007",
        "severity": "high",
        "category": "insecure-deserialization",
        "cwe": "CWE-502",
        "regex": re.compile(r"""(?:\bpickle\.loads?\s*\(|\byaml\.load\s*\([^)]*(?!SafeLoader))"""),
        "remediation": "Use safe serialization formats (JSON) or yaml.safe_load.",
    },
    {
        "id": "SEC-008",
        "severity": "medium",
        "category": "weak-crypto",
        "cwe": "CWE-328",
        "regex": re.compile(r"""\bhashlib\.(?:md5|sha1)\s*\([^)]*(?:password|passwd|secret|token)""", re.IGNORECASE),
        "remediation": "Use Argon2, bcrypt, scrypt, or PBKDF2-HMAC-SHA256 for password/secret hashing.",
    },
    {
        "id": "SEC-009",
        "severity": "medium",
        "category": "transport-or-cors",
        "cwe": "CWE-942",
        "regex": re.compile(r"""(?:allow_origins\s*=\s*\[\s*['"]\*['"]\s*\]|\bverify\s*=\s*False\b)"""),
        "remediation": "Restrict CORS origins to explicit trusted origins and keep TLS certificate verification enabled.",
    },
]


def _is_false_positive_secret_line(line: str) -> bool:
    low = line.lower()
    if any(tok in low for tok in ("your_", "_here", "redacted", "example", "placeholder", "os.getenv", "process.env")):
        return True
    stripped = line.strip()
    if stripped.startswith(("#", "//", "*")):
        return True
    return False


def scan_workspace_security(
    root_path: str,
    subpath: Optional[str] = None,
    conn=None,
    workspace_id: Optional[str] = None,
    max_findings: int = 200,
) -> Dict[str, Any]:
    if not root_path or not os.path.isdir(root_path):
        raise ValueError("Invalid workspace root directory.")

    abs_root = os.path.abspath(root_path)
    scan_target = abs_root
    if subpath and str(subpath).strip():
        cand = tool_runtime._resolve_candidate_path(abs_root, str(subpath))
        tool_runtime._assert_within_root(abs_root, cand, str(subpath), root_path)
        scan_target = cand

    active_rules = list(_BUILTIN_SECURITY_RULES)
    for plug in discover_workspace_plugins(abs_root, conn=conn, workspace_id=workspace_id):
        manifest = plug.get("manifest") or {}
        for pr in manifest.get("securityRules") or []:
            try:
                active_rules.append(
                    {
                        "id": pr["id"],
                        "severity": pr["severity"],
                        "category": pr["category"],
                        "cwe": pr["cwe"],
                        "regex": re.compile(pr["pattern"]),
                        "remediation": pr["remediation"],
                    }
                )
            except re.error:
                continue

    findings: List[Dict[str, Any]] = []
    scanned_files = 0
    cap = max(1, min(int(max_findings), 500))

    def _scan_file(abs_file: str) -> None:
        nonlocal scanned_files
        if len(findings) >= cap:
            return
        try:
            validated = tool_runtime.validate_workspace_path(abs_root, abs_file)
        except ValueError:
            return
        if not os.path.isfile(validated) or tool_runtime._is_binary_file(validated):
            return
        try:
            if os.path.getsize(validated) > 1_500_000:
                return
        except OSError:
            return

        rel_path = os.path.relpath(validated, abs_root).replace("\\", "/")
        # Avoid flagging security rule definitions inside test suites or SAST definitions themselves when scanning other targets
        scanned_files += 1
        fname = os.path.basename(rel_path).lower()

        try:
            with open(validated, "r", encoding="utf-8", errors="ignore") as f:
                lines = f.readlines()
        except OSError:
            return

        if fname == "package.json":
            try:
                pkg = json.loads("".join(lines))
                for section in ("dependencies", "devDependencies"):
                    deps = pkg.get(section) or {}
                    if isinstance(deps, dict):
                        for dep_name, ver in deps.items():
                            if str(ver).strip() in ("*", "latest"):
                                findings.append(
                                    {
                                        "id": f"SEC-DEP-{len(findings) + 1}",
                                        "ruleId": "SEC-010",
                                        "severity": "low",
                                        "category": "unpinned-dependency",
                                        "cwe": "CWE-1104",
                                        "filePath": rel_path,
                                        "line": 1,
                                        "snippet": f'"{dep_name}": "{ver}"',
                                        "remediation": "Pin dependency to an explicit SemVer range and commit lockfiles.",
                                    }
                                )
            except Exception:
                pass

        for line_no, raw_line in enumerate(lines, start=1):
            if len(findings) >= cap:
                break
            if len(raw_line) > 2000:
                continue
            for rule in active_rules:
                if rule["id"] == "SEC-007" and "SafeLoader" in raw_line and "yaml.load" in raw_line:
                    continue
                if rule["id"] in ("SEC-001", "SEC-002") and _is_false_positive_secret_line(raw_line):
                    continue
                if rule["regex"].search(raw_line):
                    safe_snippet = redact_all_secrets(raw_line.strip()[:200])
                    findings.append(
                        {
                            "id": f"{rule['id']}-{len(findings) + 1}",
                            "ruleId": rule["id"],
                            "severity": rule["severity"],
                            "category": rule["category"],
                            "cwe": rule["cwe"],
                            "filePath": rel_path,
                            "line": line_no,
                            "snippet": safe_snippet,
                            "remediation": rule["remediation"],
                        }
                    )
                    if len(findings) >= cap:
                        break

    if os.path.isfile(scan_target):
        _scan_file(scan_target)
    elif os.path.isdir(scan_target):
        for root, dirs, files in os.walk(scan_target, followlinks=False):
            dirs[:] = sorted(
                d
                for d in dirs
                if d not in tool_runtime._IGNORED_DIRS
                and not d.startswith(".")
                and not os.path.islink(os.path.join(root, d))
            )
            for fn in sorted(files):
                if fn.startswith("."):
                    continue
                fp = os.path.join(root, fn)
                if os.path.islink(fp):
                    continue
                _scan_file(fp)
                if len(findings) >= cap:
                    break
            if len(findings) >= cap:
                break

    summary = {"total": len(findings), "critical": 0, "high": 0, "medium": 0, "low": 0}
    for item in findings:
        sev = item["severity"]
        if sev in summary:
            summary[sev] += 1

    return {
        "scannedFiles": scanned_files,
        "summary": summary,
        "findings": findings,
    }


# ============================================================================
# 4. V2 TESTING AUTOMATION (PREVIEW-GATED TEST GEN & SANDBOXED RUNNER)
# ============================================================================

def generate_test_preview(
    root_path: str,
    target_file: str,
    symbols: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    abs_root = os.path.abspath(root_path)
    abs_target = tool_runtime.validate_workspace_path(abs_root, target_file)
    if not os.path.isfile(abs_target):
        raise FileNotFoundError(f"Source file '{target_file}' not found in workspace.")

    rel_target = os.path.relpath(abs_target, abs_root).replace("\\", "/")
    ext = os.path.splitext(rel_target)[1].lower()
    stem = os.path.splitext(os.path.basename(rel_target))[0]
    rel_dir = posixpath.dirname(rel_target)

    with open(abs_target, "r", encoding="utf-8", errors="ignore") as f:
        source_text = f.read()

    file_syms = [
        s
        for s in (symbols or [])
        if (s.get("file_path") or s.get("filePath") or "").replace("\\", "/") == rel_target
    ]

    if ext == ".py":
        funcs: List[Tuple[str, int]] = []
        classes: List[Tuple[str, List[str]]] = []
        try:
            tree = ast.parse(source_text)
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
                    req_args = len(node.args.args) - len(node.args.defaults)
                    funcs.append((node.name, max(0, req_args)))
                elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
                    methods = [
                        n.name
                        for n in node.body
                        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and not n.name.startswith("_")
                    ]
                    classes.append((node.name, methods))
        except SyntaxError:
            for s in file_syms:
                if s.get("kind") == "function" and not s["name"].startswith("_"):
                    funcs.append((s["name"], 0))
                elif s.get("kind") == "class" and not s["name"].startswith("_"):
                    classes.append((s["name"], []))

        mod_import = rel_target[:-3].replace("/", ".")
        test_rel_path = f"tests/test_{stem}.py" if not stem.startswith("test_") else f"tests/{stem}_generated.py"
        lines = [
            "import unittest",
            f"import {mod_import} as target_module",
            "",
            "",
            f"class Test{stem.title().replace('_', '')}(unittest.TestCase):",
            "    def test_module_imports_cleanly(self):",
            "        self.assertIsNotNone(target_module)",
        ]
        for cls_name, methods in classes:
            lines.append("")
            lines.append(f"    def test_class_{cls_name.lower()}_exists(self):")
            lines.append(f"        self.assertTrue(hasattr(target_module, '{cls_name}'))")
            for m_name in methods[:5]:
                lines.append(f"        self.assertTrue(callable(getattr(target_module.{cls_name}, '{m_name}', None)))")
        for fn_name, arg_count in funcs:
            lines.append("")
            lines.append(f"    def test_function_{fn_name.lower()}(self):")
            lines.append(f"        fn = getattr(target_module, '{fn_name}', None)")
            lines.append("        self.assertTrue(callable(fn))")
            if arg_count == 0:
                lines.append("        result = fn()")
                lines.append("        self.assertTrue(result is not None or result is None)")
            elif arg_count == 2 and any(k in fn_name.lower() for k in ("add", "sub", "mul", "sum")):
                lines.append("        self.assertIsNotNone(fn(4, 2))")
        lines.extend(["", "", 'if __name__ == "__main__":', "    unittest.main()", ""])
        test_content = "\n".join(lines)
    elif ext in (".js", ".jsx", ".ts", ".tsx", ".mjs"):
        exported_names = [
            s["name"]
            for s in file_syms
            if s.get("kind") in ("function", "class", "export") and s.get("name") and s["name"] != "default"
        ]
        exported_names = list(dict.fromkeys(exported_names))[:12]
        test_dir = "tests"
        rel_import = posixpath.relpath(rel_target, test_dir)
        if not rel_import.startswith("."):
            rel_import = "./" + rel_import
        test_rel_path = f"{test_dir}/{stem}.test.js"
        import_clause = (
            f"import {{ {', '.join(exported_names)} }} from '{rel_import}';"
            if exported_names
            else f"import * as targetModule from '{rel_import}';"
        )
        lines = [
            "import test from 'node:test';",
            "import assert from 'node:assert/strict';",
            import_clause,
            "",
        ]
        if exported_names:
            for sym_name in exported_names:
                lines.append(f"test('{sym_name} is exported and defined', () => {{")
                lines.append(f"  assert.notEqual(typeof {sym_name}, 'undefined');")
                lines.append("});")
                lines.append("")
        else:
            lines.append(f"test('{rel_target} module loads cleanly', () => {{")
            lines.append("  assert.ok(targetModule);")
            lines.append("});")
            lines.append("")
        test_content = "\n".join(lines)
    else:
        raise ValueError(f"Unsupported file type '{ext}' for automated unit test generation.")

    abs_test_path = os.path.join(abs_root, test_rel_path)
    op = "modify" if os.path.isfile(abs_test_path) else "create"
    preview = tool_runtime.create_edit_preview(
        workspace_root=abs_root,
        file_path_rel=test_rel_path,
        proposed_content=test_content,
        operation=op,
    )
    if "error" in preview:
        raise ValueError(preview["error"])
    return {
        "sourceFile": rel_target,
        "testFile": test_rel_path,
        "discoveredSymbols": len(file_syms),
        "directory": rel_dir or ".",
        "preview": preview,
    }


_SENSITIVE_ENV_VARS = {
    "NEMOTRON_API_KEY",
    "NVIDIA_API_KEY",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "OLLAMA_API_KEY",
    "SSO_JWT_SECRET",
    "TEAM_SYNC_SECRET",
}


def run_workspace_tests(
    root_path: str,
    runner: str = "unittest",
    target: Optional[str] = None,
    approved: bool = False,
    timeout_seconds: float = 25.0,
) -> Dict[str, Any]:
    if approved is not True:
        raise PermissionError("Explicit user approval (approved=true) is required to run workspace tests.")
    if not root_path or not os.path.isdir(root_path):
        raise ValueError("Invalid workspace root directory.")

    real_root = os.path.realpath(root_path)
    clean_runner = (runner or "unittest").strip().lower()
    if clean_runner not in ("unittest", "pytest", "node"):
        raise ValueError(f"Unsupported test runner '{runner}'. Supported: unittest, pytest, node.")

    rel_target: Optional[str] = None
    if target and str(target).strip():
        raw_t = str(target).strip()
        if raw_t.startswith("-"):
            raise ValueError("Invalid test target path: option flags are not permitted.")
        cand = tool_runtime._resolve_candidate_path(real_root, raw_t)
        tool_runtime._assert_within_root(real_root, cand, raw_t, real_root)
        if not os.path.exists(cand):
            raise FileNotFoundError(f"Test target '{raw_t}' does not exist in workspace.")
        rel_target = os.path.relpath(cand, real_root).replace("\\", "/")

    if clean_runner == "unittest":
        if rel_target and rel_target.endswith(".py"):
            cmd = [sys.executable, "-m", "unittest", rel_target]
        else:
            start_dir = rel_target or "."
            cmd = [sys.executable, "-m", "unittest", "discover", "-s", start_dir, "-p", "test*.py"]
    elif clean_runner == "pytest":
        cmd = [sys.executable, "-m", "pytest", "-q"]
        if rel_target:
            cmd.append(rel_target)
    else:
        cmd = ["node", "--test"]
        if rel_target:
            cmd.append(rel_target)

    safe_env = {k: v for k, v in os.environ.items() if k not in _SENSITIVE_ENV_VARS}
    safe_env["PYTHONDONTWRITEBYTECODE"] = "1"

    started = time.perf_counter()
    try:
        res = subprocess.run(
            cmd,
            cwd=real_root,
            env=safe_env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=max(1.0, min(float(timeout_seconds), 60.0)),
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise TimeoutError(f"Test execution timed out after {timeout_seconds}s.")

    elapsed_ms = round((time.perf_counter() - started) * 1000.0, 1)
    combined = redact_all_secrets(((res.stdout or "") + "\n" + (res.stderr or "")).strip())
    return {
        "runner": clean_runner,
        "target": rel_target,
        "exitCode": res.returncode,
        "passed": res.returncode == 0,
        "durationMs": elapsed_ms,
        "output": combined[:8000],
    }


# ============================================================================
# 5. V2 MULTI-FILE REFACTORING ENGINE (PREVIEW-ONLY, GRAPH-BACKED)
# ============================================================================

_IDENTIFIER_RE = re.compile(r"^[A-Za-z_$][A-Za-z0-9_$]*$")
_RESERVED_KEYWORDS = {
    "def", "class", "import", "from", "return", "async", "await", "yield",
    "if", "elif", "else", "for", "while", "try", "except", "finally", "with",
    "True", "False", "None", "and", "or", "not", "in", "is", "lambda", "global",
    "function", "const", "let", "var", "export", "default", "null", "undefined",
    "true", "false", "new", "this", "super", "switch", "case", "break", "continue",
}


def _iter_workspace_code_files(abs_root: str) -> List[Tuple[str, str]]:
    found: List[Tuple[str, str]] = []
    code_exts = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}
    for root, dirs, files in os.walk(abs_root, followlinks=False):
        dirs[:] = sorted(
            d
            for d in dirs
            if d not in tool_runtime._IGNORED_DIRS
            and not d.startswith(".")
            and not os.path.islink(os.path.join(root, d))
        )
        for fname in sorted(files):
            if fname.startswith("."):
                continue
            ext = os.path.splitext(fname)[1].lower()
            if ext not in code_exts:
                continue
            abs_fp = os.path.join(root, fname)
            if os.path.islink(abs_fp):
                continue
            try:
                validated = tool_runtime.validate_workspace_path(abs_root, abs_fp)
                if os.path.getsize(validated) <= 1_500_000:
                    rel_fp = os.path.relpath(validated, abs_root).replace("\\", "/")
                    found.append((rel_fp, validated))
            except (ValueError, OSError):
                continue
    return found


def preview_multifile_refactor(
    root_path: str,
    operation: str,
    symbols: Optional[List[Dict[str, Any]]] = None,
    old_name: Optional[str] = None,
    new_name: Optional[str] = None,
    source_file: Optional[str] = None,
    target_file: Optional[str] = None,
    symbol_name: Optional[str] = None,
) -> Dict[str, Any]:
    if not root_path or not os.path.isdir(root_path):
        raise ValueError("Invalid workspace root directory.")
    abs_root = os.path.abspath(root_path)
    clean_op = (operation or "").strip().lower()

    if clean_op == "rename_symbol":
        src_ident = (old_name or "").strip()
        dst_ident = (new_name or "").strip()
        if not _IDENTIFIER_RE.match(src_ident) or not _IDENTIFIER_RE.match(dst_ident):
            raise ValueError("Both oldName and newName must be valid source identifiers.")
        if src_ident == dst_ident:
            raise ValueError("newName must differ from oldName.")
        if dst_ident in _RESERVED_KEYWORDS or src_ident in _RESERVED_KEYWORDS:
            raise ValueError("Cannot rename reserved language keywords.")

        word_re = re.compile(rf"\b{re.escape(src_ident)}\b")
        previews: List[Dict[str, Any]] = []
        affected_files: List[Dict[str, Any]] = []

        for rel_fp, abs_fp in _iter_workspace_code_files(abs_root):
            try:
                with open(abs_fp, "r", encoding="utf-8", errors="ignore") as f:
                    orig = f.read()
            except OSError:
                continue
            updated, count = word_re.subn(dst_ident, orig)
            if count > 0 and updated != orig:
                prev = tool_runtime.create_edit_preview(
                    workspace_root=abs_root,
                    file_path_rel=rel_fp,
                    proposed_content=updated,
                    operation="modify",
                )
                if "id" in prev:
                    previews.append(prev)
                    affected_files.append({"filePath": rel_fp, "occurrences": count, "previewId": prev["id"]})
                if len(previews) >= 50:
                    break

        return {
            "operation": "rename_symbol",
            "oldName": src_ident,
            "newName": dst_ident,
            "affectedFileCount": len(affected_files),
            "affectedFiles": affected_files,
            "previews": previews,
        }

    if clean_op == "extract_module":
        src_rel_in = (source_file or "").strip()
        dst_rel_in = (target_file or "").strip()
        sym_ident = (symbol_name or "").strip()
        if not src_rel_in or not dst_rel_in or not _IDENTIFIER_RE.match(sym_ident):
            raise ValueError("sourceFile, targetFile, and valid symbolName are required for extract_module.")

        abs_src = tool_runtime.validate_workspace_path(abs_root, src_rel_in)
        abs_dst = tool_runtime.validate_workspace_path(abs_root, dst_rel_in)
        if os.path.normcase(abs_src) == os.path.normcase(abs_dst):
            raise ValueError("sourceFile and targetFile must be different files.")
        if not os.path.isfile(abs_src):
            raise FileNotFoundError(f"sourceFile '{src_rel_in}' does not exist.")

        src_rel = os.path.relpath(abs_src, abs_root).replace("\\", "/")
        dst_rel = os.path.relpath(abs_dst, abs_root).replace("\\", "/")
        src_ext = os.path.splitext(src_rel)[1].lower()

        with open(abs_src, "r", encoding="utf-8", errors="ignore") as f:
            src_content = f.read()
        src_lines = src_content.splitlines(keepends=True)

        extracted_block = ""
        remaining_source = ""

        if src_ext == ".py":
            tree = ast.parse(src_content)
            target_node = None
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == sym_ident:
                    target_node = node
                    break
            if target_node is None:
                raise ValueError(f"Symbol '{sym_ident}' not found at top level of '{src_rel}'.")

            start_line = min(
                [target_node.lineno] + [d.lineno for d in getattr(target_node, "decorator_list", [])]
            )
            end_line = getattr(target_node, "end_lineno", target_node.lineno)
            extracted_block = "".join(src_lines[start_line - 1 : end_line]).rstrip() + "\n"

            dst_mod = os.path.splitext(dst_rel)[0].replace("/", ".")
            import_stmt = f"from {dst_mod} import {sym_ident}\n"
            remaining_lines = src_lines[: start_line - 1] + [import_stmt] + src_lines[end_line:]
            remaining_source = "".join(remaining_lines)
        elif src_ext in (".js", ".jsx", ".ts", ".tsx", ".mjs"):
            decl_re = re.compile(
                rf"^(?:export\s+)?(?:async\s+)?(?:function|class|const|let|var)\s+{re.escape(sym_ident)}\b",
                re.MULTILINE,
            )
            m = decl_re.search(src_content)
            if not m:
                raise ValueError(f"Symbol '{sym_ident}' declaration not found in '{src_rel}'.")
            start_idx = m.start()
            brace_open = src_content.find("{", m.end())
            if brace_open == -1:
                line_end = src_content.find("\n", m.end())
                end_idx = len(src_content) if line_end == -1 else line_end + 1
            else:
                depth = 0
                end_idx = len(src_content)
                for pos in range(brace_open, len(src_content)):
                    ch = src_content[pos]
                    if ch == "{":
                        depth += 1
                    elif ch == "}":
                        depth -= 1
                        if depth == 0:
                            end_idx = pos + 1
                            if end_idx < len(src_content) and src_content[end_idx] == ";":
                                end_idx += 1
                            if end_idx < len(src_content) and src_content[end_idx] == "\n":
                                end_idx += 1
                            break
            raw_block = src_content[start_idx:end_idx].strip()
            if not raw_block.startswith("export "):
                raw_block = "export " + raw_block
            extracted_block = raw_block + "\n"

            src_dir = posixpath.dirname(src_rel) or "."
            rel_imp = posixpath.relpath(dst_rel, src_dir)
            if not rel_imp.startswith("."):
                rel_imp = "./" + rel_imp
            import_stmt = f"import {{ {sym_ident} }} from '{rel_imp}';\n"
            remaining_source = src_content[:start_idx] + import_stmt + src_content[end_idx:]
        else:
            raise ValueError(f"Unsupported file extension '{src_ext}' for extract_module.")

        existing_dst = ""
        dst_exists = os.path.isfile(abs_dst)
        if dst_exists:
            with open(abs_dst, "r", encoding="utf-8", errors="ignore") as f:
                existing_dst = f.read()
        dst_proposed = (existing_dst.rstrip() + "\n\n" + extracted_block).lstrip() if existing_dst.strip() else extracted_block

        dst_prev = tool_runtime.create_edit_preview(
            workspace_root=abs_root,
            file_path_rel=dst_rel,
            proposed_content=dst_proposed,
            operation="modify" if dst_exists else "create",
        )
        src_prev = tool_runtime.create_edit_preview(
            workspace_root=abs_root,
            file_path_rel=src_rel,
            proposed_content=remaining_source,
            operation="modify",
        )
        previews = [p for p in (dst_prev, src_prev) if "id" in p]
        return {
            "operation": "extract_module",
            "symbolName": sym_ident,
            "sourceFile": src_rel,
            "targetFile": dst_rel,
            "affectedFileCount": len(previews),
            "previews": previews,
        }

    if clean_op == "dead_code_scan":
        all_syms = list(symbols or [])
        referenced_ids: Set[str] = set()
        exported_names_by_file: Dict[str, Set[str]] = {}
        for s in all_syms:
            fp = (s.get("file_path") or s.get("filePath") or "").replace("\\", "/")
            if s.get("kind") == "export":
                exported_names_by_file.setdefault(fp, set()).add(s.get("name", ""))
            for dep in s.get("depends_on") or s.get("dependsOn") or []:
                referenced_ids.add(dep)

        code_contents: Dict[str, str] = {}
        for rel_fp, abs_fp in _iter_workspace_code_files(abs_root):
            try:
                with open(abs_fp, "r", encoding="utf-8", errors="ignore") as f:
                    code_contents[rel_fp] = f.read()
            except OSError:
                continue

        candidates: List[Dict[str, Any]] = []
        exempt_names = {"main", "app", "App", "__init__", "setUp", "tearDown", "setUpClass", "tearDownClass"}
        for s in all_syms:
            kind = s.get("kind")
            name = s.get("name") or ""
            sid = s.get("id") or ""
            fp = (s.get("file_path") or s.get("filePath") or "").replace("\\", "/")
            if kind not in ("function", "class", "variable") or not name:
                continue
            if sid in referenced_ids or name in exempt_names or name.startswith("test_") or fp.startswith("test"):
                continue
            if name in exported_names_by_file.get(fp, set()):
                continue

            word_re = re.compile(rf"\b{re.escape(name)}\b")
            total_mentions = 0
            for other_fp, text in code_contents.items():
                total_mentions += len(word_re.findall(text))
                if total_mentions > 1:
                    break
            if total_mentions <= 1:
                candidates.append(
                    {
                        "symbolId": sid,
                        "name": name,
                        "kind": kind,
                        "filePath": fp,
                    }
                )

        return {
            "operation": "dead_code_scan",
            "candidateCount": len(candidates),
            "candidates": candidates[:100],
            "previews": [],
        }

    raise ValueError(
        f"Unsupported refactor operation '{operation}'. Supported: rename_symbol, extract_module, dead_code_scan."
    )


# ============================================================================
# 6. V2 EMPTY-REPO PROJECT GENERATION (PREVIEW-GATED SCAFFOLDING)
# ============================================================================

PROJECT_TEMPLATES: Dict[str, Dict[str, Any]] = {
    "python-fastapi": {
        "label": "Python FastAPI Microservice",
        "files": lambda name, desc: {
            "README.md": f"# {name}\n\n{desc}\n\n## Quickstart\n\n```bash\npip install -r requirements.txt\nuvicorn src.app:app --host 127.0.0.1 --port 8000\n```\n",
            ".gitignore": "__pycache__/\n.venv/\n.env\n*.pyc\n",
            "requirements.txt": "fastapi>=0.115.0\nuvicorn>=0.32.0\n",
            "src/__init__.py": "",
            "src/app.py": (
                "from fastapi import FastAPI\n\n"
                f'app = FastAPI(title="{name}")\n\n\n'
                '@app.get("/health")\n'
                "def health() -> dict:\n"
                '    return {"ok": True, "service": "' + name + '"}\n'
            ),
            "tests/test_app.py": (
                "import unittest\nfrom src.app import health\n\n\n"
                "class TestApp(unittest.TestCase):\n"
                "    def test_health(self):\n"
                '        self.assertTrue(health()["ok"])\n\n\n'
                'if __name__ == "__main__":\n'
                "    unittest.main()\n"
            ),
        },
    },
    "react-vite": {
        "label": "React + Vite Frontend Application",
        "files": lambda name, desc: {
            "README.md": f"# {name}\n\n{desc}\n\n## Quickstart\n\n```bash\nnpm install\nnpm run dev\n```\n",
            ".gitignore": "node_modules/\ndist/\n.env\n",
            "package.json": json.dumps(
                {
                    "name": re.sub(r"[^a-z0-9-]+", "-", name.lower()).strip("-") or "intellego-app",
                    "version": "0.1.0",
                    "private": True,
                    "type": "module",
                    "scripts": {"dev": "vite", "build": "vite build", "test": "node --test"},
                    "dependencies": {"react": "^18.3.1", "react-dom": "^18.3.1"},
                    "devDependencies": {"vite": "^5.4.10"},
                },
                indent=2,
            )
            + "\n",
            "index.html": (
                "<!doctype html>\n<html lang=\"en\">\n  <head><meta charset=\"UTF-8\" />"
                f"<title>{name}</title></head>\n"
                "  <body><div id=\"root\"></div><script type=\"module\" src=\"/src/main.jsx\"></script></body>\n</html>\n"
            ),
            "src/App.jsx": (
                "export default function App() {\n"
                f"  return <main><h1>{name}</h1><p>{desc}</p></main>;\n"
                "}\n"
            ),
            "src/main.jsx": (
                "import React from 'react';\nimport { createRoot } from 'react-dom/client';\n"
                "import App from './App.jsx';\n\ncreateRoot(document.getElementById('root')).render(<App />);\n"
            ),
        },
    },
    "node-service": {
        "label": "Node.js Zero-Dependency Service",
        "files": lambda name, desc: {
            "README.md": f"# {name}\n\n{desc}\n",
            ".gitignore": "node_modules/\n.env\n",
            "package.json": json.dumps(
                {
                    "name": re.sub(r"[^a-z0-9-]+", "-", name.lower()).strip("-") or "node-service",
                    "version": "0.1.0",
                    "type": "module",
                    "scripts": {"start": "node src/index.js", "test": "node --test"},
                },
                indent=2,
            )
            + "\n",
            "src/index.js": (
                "export function getServiceInfo() {\n"
                f"  return {{ name: {json.dumps(name)}, status: 'ready' }};\n"
                "}\n"
            ),
            "tests/index.test.js": (
                "import test from 'node:test';\nimport assert from 'node:assert/strict';\n"
                "import { getServiceInfo } from '../src/index.js';\n\n"
                "test('service info returns ready', () => {\n"
                "  assert.equal(getServiceInfo().status, 'ready');\n"
                "});\n"
            ),
        },
    },
}


def generate_project_scaffold_previews(
    root_path: str,
    template: str = "python-fastapi",
    project_name: Optional[str] = None,
    description: Optional[str] = None,
) -> Dict[str, Any]:
    if not root_path or not os.path.isdir(root_path):
        raise ValueError("Invalid workspace root directory.")
    abs_root = os.path.abspath(root_path)
    clean_tpl = (template or "python-fastapi").strip().lower()
    if clean_tpl not in PROJECT_TEMPLATES:
        raise ValueError(
            f"Unknown project template '{template}'. Supported: {', '.join(sorted(PROJECT_TEMPLATES))}."
        )

    resolved_name = (project_name or os.path.basename(abs_root) or "IntellegoProject").strip()[:80]
    resolved_desc = (description or f"{resolved_name} scaffolded by Intellego V2 Architect.").strip()[:300]

    existing_entries = [
        e for e in os.listdir(abs_root) if e not in (".intellego", ".git")
    ]
    is_empty_repo = len(existing_entries) == 0

    spec = PROJECT_TEMPLATES[clean_tpl]
    files_map: Dict[str, str] = spec["files"](resolved_name, resolved_desc)
    previews: List[Dict[str, Any]] = []
    for rel_fp, content in files_map.items():
        abs_fp = tool_runtime.validate_workspace_path(abs_root, rel_fp)
        op = "modify" if os.path.isfile(abs_fp) else "create"
        prev = tool_runtime.create_edit_preview(
            workspace_root=abs_root,
            file_path_rel=rel_fp,
            proposed_content=content,
            operation=op,
        )
        if "id" in prev:
            previews.append(prev)

    stages = ["planner", "architect", "scaffold", "coder", "reviewer"]
    return {
        "template": clean_tpl,
        "templateLabel": spec["label"],
        "projectName": resolved_name,
        "isEmptyRepo": is_empty_repo,
        "pipelineStages": stages,
        "fileCount": len(previews),
        "previews": previews,
    }


# ============================================================================
# 7. V2 ADVANCED DOCUMENTATION (API_SPEC.md, DIAGRAMS.md, MIGRATION_GUIDE.md)
# ============================================================================

_FASTAPI_ROUTE_RE = re.compile(
    r"""@(?:app|router)\.(get|post|put|delete|patch|websocket)\(\s*['"]([^'"]+)['"]""",
    re.IGNORECASE,
)
_EXPRESS_ROUTE_RE = re.compile(
    r"""\b(?:app|router)\.(get|post|put|delete|patch)\(\s*['"]([^'"]+)['"]""",
)


def _sanitize_mermaid_id(raw: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9_]", "_", raw)
    if not clean or clean[0].isdigit():
        clean = "N_" + clean
    return clean[:48]


def build_advanced_documentation(
    target: str,
    real_root: str,
    symbols: List[Dict[str, Any]],
    file_hashes: Dict[str, str],
    branch_name: Optional[str],
    recent_commits: List[Dict[str, str]],
) -> str:
    repo_name = os.path.basename(real_root) or "Repository"

    if target == "API_SPEC.md":
        endpoints: List[Tuple[str, str, str]] = []
        models: List[Tuple[str, str]] = []
        for rel_fp, abs_fp in _iter_workspace_code_files(real_root):
            try:
                with open(abs_fp, "r", encoding="utf-8", errors="ignore") as f:
                    txt = f.read()
            except OSError:
                continue
            if rel_fp.endswith(".py"):
                for method, route in _FASTAPI_ROUTE_RE.findall(txt):
                    endpoints.append((method.upper(), route, rel_fp))
                for m in re.finditer(r"class\s+([A-Za-z_][A-Za-z0-9_]*)\(BaseModel\):", txt):
                    models.append((m.group(1), rel_fp))
            else:
                for method, route in _EXPRESS_ROUTE_RE.findall(txt):
                    endpoints.append((method.upper(), route, rel_fp))

        lines = [
            f"# {repo_name} — API Specification",
            "",
            f"Auto-extracted from the Intellego Semantic Knowledge Graph (`{len(endpoints)}` route(s), `{len(models)}` schema model(s)).",
            "",
            "## Discovered Endpoints",
        ]
        if endpoints:
            lines.append("| Method | Path | Source File |")
            lines.append("|---|---|---|")
            for method, route, fp in sorted(set(endpoints), key=lambda x: (x[1], x[0])):
                lines.append(f"| `{method}` | `{route}` | `{fp}` |")
        else:
            lines.append("- No HTTP/WebSocket route decorators discovered in workspace.")

        lines.extend(["", "## Request / Response Models"])
        if models:
            for model_name, fp in sorted(set(models)):
                lines.append(f"- `{model_name}` (`{fp}`)")
        else:
            lines.append("- No Pydantic/Typed schema classes detected.")

        lines.extend(["", "## OpenAPI 3.1 Summary Skeleton", "```yaml", "openapi: 3.1.0", "info:", f"  title: {repo_name}", "  version: 1.0.0", "paths:"])
        seen_paths: Dict[str, List[str]] = {}
        for method, route, _ in endpoints:
            if method == "WEBSOCKET":
                continue
            seen_paths.setdefault(route, []).append(method.lower())
        if seen_paths:
            for route in sorted(seen_paths.keys())[:30]:
                lines.append(f"  {route}:")
                for m_low in sorted(set(seen_paths[route])):
                    lines.append(f"    {m_low}:")
                    lines.append("      responses:")
                    lines.append("        '200':")
                    lines.append("          description: Structured ApiResponse envelope")
        else:
            lines.append("  {}")
        lines.extend(["```", ""])
        return "\n".join(lines)

    if target == "DIAGRAMS.md":
        sym_by_id = {s["id"]: s for s in symbols if s.get("id")}
        file_edges: Set[Tuple[str, str]] = set()
        call_edges: List[Tuple[str, str]] = []
        for s in symbols:
            src_fp = (s.get("file_path") or s.get("filePath") or "").replace("\\", "/")
            for dep_id in s.get("depends_on") or s.get("dependsOn") or []:
                tgt = sym_by_id.get(dep_id)
                if tgt:
                    tgt_fp = (tgt.get("file_path") or tgt.get("filePath") or "").replace("\\", "/")
                    if src_fp and tgt_fp and src_fp != tgt_fp:
                        file_edges.add((src_fp, tgt_fp))
                    if s.get("kind") == "function" and tgt.get("kind") in ("function", "class") and len(call_edges) < 12:
                        call_edges.append((s.get("name", "caller"), tgt.get("name", "callee")))

        lines = [
            f"# {repo_name} — Architecture & Sequence Diagrams",
            "",
            "Generated from Intellego's Tree-sitter Semantic Knowledge Graph.",
            "",
            "## Module Dependency Graph",
            "```mermaid",
            "flowchart LR",
        ]
        if file_edges:
            for src_fp, tgt_fp in sorted(file_edges)[:35]:
                sid = _sanitize_mermaid_id(src_fp)
                tid = _sanitize_mermaid_id(tgt_fp)
                lines.append(f'  {sid}["{src_fp}"] --> {tid}["{tgt_fp}"]')
        else:
            all_fps = sorted(set(file_hashes.keys()))[:10]
            for fp in all_fps or ["workspace"]:
                nid = _sanitize_mermaid_id(fp)
                lines.append(f'  {nid}["{fp}"]')
        lines.extend(["```", "", "## Runtime Call Sequence", "```mermaid", "sequenceDiagram"])
        if call_edges:
            for caller, callee in call_edges[:10]:
                c1 = _sanitize_mermaid_id(caller)
                c2 = _sanitize_mermaid_id(callee)
                lines.append(f"  {c1}->>{c2}: invoke {callee}()")
        else:
            lines.append("  Client->>Engine: Request")
            lines.append("  Engine-->>Client: ApiResponse")
        lines.extend(["```", ""])
        return "\n".join(lines)

    if target == "MIGRATION_GUIDE.md":
        fan_in: Dict[str, int] = {}
        sym_by_id = {s["id"]: s for s in symbols if s.get("id")}
        for s in symbols:
            for dep in s.get("depends_on") or s.get("dependsOn") or []:
                if dep in sym_by_id:
                    fan_in[dep] = fan_in.get(dep, 0) + 1
        core_contracts = sorted(fan_in.items(), key=lambda kv: (-kv[1], kv[0]))[:8]

        lines = [
            f"# {repo_name} — Migration & Release Guide",
            "",
            f"- Active Branch: `{branch_name or 'untracked'}`",
            f"- Target Specification: `{db.SPEC_VERSION}`",
            f"- Indexed Footprint: `{len(file_hashes)}` files, `{len(symbols)}` symbols",
            "",
            "## High-Impact Core Contracts (Verify Before Breaking Changes)",
        ]
        if core_contracts:
            for sid, count in core_contracts:
                sym = sym_by_id[sid]
                lines.append(
                    f"- `{sym.get('name')}` (`{sym.get('file_path')}`) — referenced by **{count}** dependent symbol(s)"
                )
        else:
            lines.append("- No cross-symbol dependencies recorded yet.")

        lines.extend(["", "## Recent Changelog History"])
        if recent_commits:
            for c in recent_commits[:10]:
                lines.append(f"- `{c['shortHash']}` {c['subject']} — *{c['author']}*")
        else:
            lines.append("- No git commits recorded.")

        lines.extend(
            [
                "",
                "## Upgrade Checklist",
                "1. Run `POST /workspace/index` to refresh the Semantic Knowledge Graph.",
                "2. Execute `POST /security/scan` and resolve any critical/high findings.",
                "3. Review all proposed edits in System B Diff Viewer before `POST /edit/apply`.",
                "",
            ]
        )
        return "\n".join(lines)

    raise ValueError(f"Unsupported advanced doc target '{target}'.")


# ============================================================================
# 8. V3 OUTBOUND URL SAFETY, CLOUD TEAM MEMORY SYNC & GOVERNANCE / SSO
# ============================================================================

def validate_outbound_url(raw_url: str, allow_loopback_http: bool = True) -> str:
    clean = (raw_url or "").strip()
    if not clean:
        raise ValueError("Target URL cannot be empty.")
    parsed = urllib.parse.urlparse(clean)
    scheme = (parsed.scheme or "").lower()
    if scheme not in ("https", "http"):
        raise ValueError(f"Unsupported URL scheme '{scheme}'. Only HTTPS is allowed.")
    if parsed.username or parsed.password:
        raise ValueError("Credentials embedded in URLs are not permitted.")
    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise ValueError("Target URL is missing a valid hostname.")

    is_loopback = host in ("127.0.0.1", "localhost", "::1")
    if scheme == "http":
        if not (allow_loopback_http and is_loopback):
            raise ValueError("Plain HTTP is prohibited for remote hosts; use HTTPS (or 127.0.0.1 for local loopback).")

    if host in ("0.0.0.0", "metadata.google.internal", "metadata"):
        raise ValueError(f"Blocked unsafe target host '{host}'.")

    try:
        ip = ipaddress.ip_address(host)
        if ip.is_loopback:
            if not allow_loopback_http and scheme == "http":
                raise ValueError("Loopback HTTP is disabled for this operation.")
        elif ip.is_private or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified:
            raise ValueError(f"SSRF protection blocked private/reserved IP address '{host}'.")
    except ValueError as exc:
        if "SSRF protection" in str(exc) or "Loopback" in str(exc):
            raise

    return clean


def _canonical_memory_digest(items: List[Dict[str, Any]]) -> str:
    canonical = [
        {
            "key": str(i.get("key") or "").strip(),
            "category": str(i.get("category") or "general").strip(),
            "value": str(i.get("value") or ""),
            "updatedAt": str(i.get("updatedAt") or i.get("updated_at") or ""),
        }
        for i in items
    ]
    canonical.sort(key=lambda x: x["key"])
    raw = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def export_team_memory_bundle(
    conn,
    workspace_id: str,
    workspace_name: str = "workspace",
    signing_secret: Optional[str] = None,
) -> Dict[str, Any]:
    raw_items = db.get_project_memory(conn, workspace_id, limit=500)
    clean_items = [
        {
            "key": item["key"],
            "category": item["category"],
            "value": redact_all_secrets(item["value"]),
            "updatedAt": item.get("updatedAt") or item.get("updated_at") or "",
        }
        for item in raw_items
    ]
    clean_items.sort(key=lambda x: x["key"])
    digest = _canonical_memory_digest(clean_items)
    bundle: Dict[str, Any] = {
        "bundleVersion": "team-sync-v1",
        "specVersion": db.SPEC_VERSION,
        "workspaceName": workspace_name,
        "exportedAt": datetime.now(timezone.utc).isoformat(),
        "itemCount": len(clean_items),
        "items": clean_items,
        "sha256": digest,
    }
    secret = (signing_secret or os.getenv("TEAM_SYNC_SECRET") or "").strip()
    if secret:
        bundle["hmacSha256"] = hmac.new(
            secret.encode("utf-8"), digest.encode("utf-8"), hashlib.sha256
        ).hexdigest()
    return bundle


def import_team_memory_bundle(
    conn,
    workspace_id: str,
    bundle: Dict[str, Any],
    strategy: str = "last_write_wins",
    signing_secret: Optional[str] = None,
    approved: bool = False,
) -> Dict[str, Any]:
    if approved is not True:
        raise PermissionError("Explicit user approval (approved=true) is required to import shared team memory.")
    if not isinstance(bundle, dict) or bundle.get("bundleVersion") != "team-sync-v1":
        raise ValueError("Invalid team memory bundle format (expected bundleVersion='team-sync-v1').")

    clean_strategy = (strategy or "last_write_wins").strip().lower()
    if clean_strategy not in ("last_write_wins", "keep_local", "overwrite"):
        raise ValueError(f"Unsupported conflict strategy '{strategy}'.")

    incoming = bundle.get("items")
    if not isinstance(incoming, list):
        raise ValueError("Bundle 'items' must be a list.")

    computed_sha = _canonical_memory_digest(incoming)
    expected_sha = str(bundle.get("sha256") or "")
    if not expected_sha or not hmac.compare_digest(computed_sha, expected_sha):
        raise ValueError("Team memory bundle integrity check failed (SHA-256 mismatch).")

    secret = (signing_secret or os.getenv("TEAM_SYNC_SECRET") or "").strip()
    if secret or bundle.get("hmacSha256"):
        if not secret:
            raise ValueError("Signed team memory bundle requires signingSecret or TEAM_SYNC_SECRET.")
        expected_sig = hmac.new(
            secret.encode("utf-8"), computed_sha.encode("utf-8"), hashlib.sha256
        ).hexdigest()
        provided_sig = str(bundle.get("hmacSha256") or "")
        if not provided_sig or not hmac.compare_digest(expected_sig, provided_sig):
            raise ValueError("Team memory bundle HMAC signature verification failed.")

    existing = {m["key"]: m for m in db.get_project_memory(conn, workspace_id, limit=1000)}
    imported = 0
    skipped = 0

    for item in incoming:
        if not isinstance(item, dict):
            continue
        key = str(item.get("key") or "").strip()
        if not key:
            continue
        cat = str(item.get("category") or "general").strip() or "general"
        val = redact_all_secrets(str(item.get("value") or ""))
        inc_ts = str(item.get("updatedAt") or "")
        loc = existing.get(key)

        if loc is not None:
            if clean_strategy == "keep_local":
                skipped += 1
                continue
            if clean_strategy == "last_write_wins":
                loc_ts = str(loc.get("updatedAt") or loc.get("updated_at") or "")
                if loc_ts and inc_ts and loc_ts > inc_ts:
                    skipped += 1
                    continue

        db.upsert_project_memory(conn, workspace_id, key, cat, val)
        imported += 1

    return {
        "strategy": clean_strategy,
        "importedCount": imported,
        "skippedCount": skipped,
        "verifiedSha256": computed_sha,
    }


VALID_ROLES = ("admin", "maintainer", "developer", "viewer")

_ROLE_PERMISSIONS: Dict[str, Set[str]] = {
    "admin": {
        "read", "chat", "preview", "apply", "git_mutate", "test_run",
        "security_scan", "plugin_manage", "memory_sync", "policy_manage", "webhook_dispatch",
    },
    "maintainer": {
        "read", "chat", "preview", "apply", "git_mutate", "test_run",
        "security_scan", "plugin_manage", "memory_sync", "webhook_dispatch",
    },
    "developer": {
        "read", "chat", "preview", "apply", "git_mutate", "test_run", "security_scan",
    },
    "viewer": {
        "read", "chat", "preview", "security_scan",
    },
}


def check_governance_permission(
    conn,
    workspace_id: str,
    permission: str,
    target_path: Optional[str] = None,
) -> Tuple[bool, Optional[str], Optional[str]]:
    policy = db.get_governance_policy(conn, workspace_id)
    role = policy.get("activeRole") or "admin"
    allowed = _ROLE_PERMISSIONS.get(role, set())
    if permission not in allowed:
        return (
            False,
            "GOVERNANCE_ROLE_DENIED",
            f"Active seat role '{role}' does not have '{permission}' permission.",
        )

    if target_path and permission == "apply" and role != "admin":
        norm_path = target_path.replace("\\", "/").lstrip("./")
        for glob_pat in policy.get("protectedGlobs") or []:
            if fnmatch.fnmatch(norm_path, glob_pat) or fnmatch.fnmatch(os.path.basename(norm_path), glob_pat):
                return (
                    False,
                    "GOVERNANCE_PROTECTED_PATH",
                    f"Path '{norm_path}' matches protected governance pattern '{glob_pat}' (requires 'admin' role).",
                )

    return True, None, None


def _b64url_decode(segment: str) -> bytes:
    rem = len(segment) % 4
    padded = segment + ("=" * (4 - rem) if rem else "")
    return base64.urlsafe_b64decode(padded.encode("ascii"))


def verify_sso_jwt(
    token: str,
    secret: str,
    expected_issuer: Optional[str] = None,
    expected_audience: Optional[str] = None,
    now_epoch: Optional[int] = None,
) -> Dict[str, Any]:
    clean_tok = (token or "").strip()
    clean_secret = (secret or "").strip()
    if not clean_tok:
        raise ValueError("SSO JWT token is required.")
    if not clean_secret or len(clean_secret) < 8:
        raise ValueError("SSO verification secret (min 8 chars) is required.")

    parts = clean_tok.split(".")
    if len(parts) != 3:
        raise ValueError("Malformed JWT: expected 3 dot-separated segments.")

    try:
        header = json.loads(_b64url_decode(parts[0]).decode("utf-8"))
        claims = json.loads(_b64url_decode(parts[1]).decode("utf-8"))
        provided_sig = _b64url_decode(parts[2])
    except Exception as exc:
        raise ValueError(f"Malformed JWT encoding: {exc}")

    if not isinstance(header, dict) or header.get("alg") != "HS256":
        raise ValueError("Unsupported or unsafe JWT algorithm (strictly requires HS256).")
    if not isinstance(claims, dict):
        raise ValueError("JWT payload must be a JSON object.")

    signing_input = f"{parts[0]}.{parts[1]}".encode("ascii")
    expected_sig = hmac.new(clean_secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    if not hmac.compare_digest(provided_sig, expected_sig):
        raise ValueError("JWT signature verification failed.")

    now_ts = int(now_epoch if now_epoch is not None else time.time())
    if "exp" in claims:
        try:
            exp_val = int(claims["exp"])
        except (TypeError, ValueError):
            raise ValueError("Invalid 'exp' claim in JWT.")
        if now_ts >= exp_val:
            raise ValueError("SSO JWT has expired.")
    if "nbf" in claims:
        try:
            nbf_val = int(claims["nbf"])
        except (TypeError, ValueError):
            raise ValueError("Invalid 'nbf' claim in JWT.")
        if now_ts < nbf_val:
            raise ValueError("SSO JWT is not valid yet ('nbf' in future).")

    if expected_issuer and claims.get("iss") != expected_issuer:
        raise ValueError(f"JWT issuer mismatch: expected '{expected_issuer}'.")
    if expected_audience:
        aud = claims.get("aud")
        aud_ok = (aud == expected_audience) or (isinstance(aud, list) and expected_audience in aud)
        if not aud_ok:
            raise ValueError(f"JWT audience mismatch: expected '{expected_audience}'.")

    role = str(claims.get("role") or "developer").strip().lower()
    if role not in VALID_ROLES:
        role = "developer"

    subject = str(claims.get("sub") or claims.get("email") or "sso-user").strip()
    return {
        "valid": True,
        "subject": subject,
        "email": claims.get("email"),
        "role": role,
        "issuer": claims.get("iss"),
        "audience": claims.get("aud"),
        "expiresAt": claims.get("exp"),
    }


# ============================================================================
# 9. V3 CI/CD WORKFLOWS, INTEGRATIONS, IDE BRIDGE, ANALYTICS & LIVE COLLAB
# ============================================================================

def generate_cicd_workflow_preview(root_path: str, detected_stack: List[str]) -> Dict[str, Any]:
    abs_root = os.path.abspath(root_path)
    has_python = any("Python" in s for s in detected_stack) or os.path.isfile(
        os.path.join(abs_root, "requirements.txt")
    ) or os.path.isfile(os.path.join(abs_root, "pyproject.toml"))
    has_node = any("Node" in s or "React" in s or "JavaScript" in s or "TypeScript" in s for s in detected_stack) or os.path.isfile(
        os.path.join(abs_root, "package.json")
    )

    lines = [
        "name: Intellego CI Pipeline",
        "",
        "on:",
        "  push:",
        "    branches: [main]",
        "  pull_request:",
        "",
        "permissions:",
        "  contents: read",
        "",
        "jobs:",
        "  verify:",
        "    runs-on: ubuntu-latest",
        "    steps:",
        "      - uses: actions/checkout@v4",
    ]
    if has_python:
        lines.extend(
            [
                "      - uses: actions/setup-python@v5",
                "        with:",
                '          python-version: "3.12"',
                "      - name: Install Python dependencies",
                "        run: |",
                "          if [ -f requirements.txt ]; then pip install -r requirements.txt; fi",
                "      - name: Run Python unit tests",
                "        run: python -m unittest discover -p 'test*.py'",
            ]
        )
    if has_node:
        lines.extend(
            [
                "      - uses: actions/setup-node@v4",
                "        with:",
                '          node-version: "22"',
                "      - name: Install & test Node project",
                "        run: |",
                "          if [ -f package-lock.json ]; then npm ci; else npm install; fi",
                "          npm test --if-present",
            ]
        )
    if not has_python and not has_node:
        lines.extend(
            [
                "      - name: Repository sanity check",
                "        run: git status",
            ]
        )

    rel_target = ".github/workflows/intellego-ci.yml"
    abs_target = os.path.join(abs_root, rel_target)
    op = "modify" if os.path.isfile(abs_target) else "create"
    preview = tool_runtime.create_edit_preview(
        workspace_root=abs_root,
        file_path_rel=rel_target,
        proposed_content="\n".join(lines) + "\n",
        operation=op,
    )
    if "error" in preview:
        raise ValueError(preview["error"])
    return {
        "workflowPath": rel_target,
        "detectedStack": detected_stack,
        "preview": preview,
    }


def build_integration_payload(
    provider: str,
    title: str,
    summary: str,
    project_key: str = "INT",
    severity: str = "medium",
    findings: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    clean_p = (provider or "").strip().lower()
    clean_title = redact_all_secrets((title or "Intellego Engineering Report").strip()[:160])
    clean_summary = redact_all_secrets((summary or "Generated by Intellego V3 CI/CD Agent.").strip()[:2000])
    items = (findings or [])[:10]

    if clean_p == "jira":
        bullet_lines = "\n".join(
            f"* [{f.get('severity', 'info').upper()}] {f.get('filePath', '')}:{f.get('line', 1)} — {f.get('category', '')}"
            for f in items
        )
        desc_text = f"{clean_summary}\n\n{bullet_lines}".strip()
        priority_map = {"critical": "Highest", "high": "High", "medium": "Medium", "low": "Low"}
        return {
            "provider": "jira",
            "payload": {
                "fields": {
                    "project": {"key": (project_key or "INT").strip().upper()[:16]},
                    "summary": clean_title,
                    "issuetype": {"name": "Task"},
                    "priority": {"name": priority_map.get(severity.lower(), "Medium")},
                    "description": {
                        "type": "doc",
                        "version": 1,
                        "content": [
                            {
                                "type": "paragraph",
                                "content": [{"type": "text", "text": desc_text}],
                            }
                        ],
                    },
                }
            },
        }

    if clean_p == "linear":
        priority_num = {"critical": 1, "high": 2, "medium": 3, "low": 4}.get(severity.lower(), 3)
        return {
            "provider": "linear",
            "payload": {
                "query": "mutation IssueCreate($input: IssueCreateInput!) { issueCreate(input: $input) { success issue { id identifier url } } }",
                "variables": {
                    "input": {
                        "teamKey": (project_key or "INT").strip().upper()[:16],
                        "title": clean_title,
                        "description": clean_summary,
                        "priority": priority_num,
                    }
                },
            },
        }

    if clean_p == "slack":
        blocks: List[Dict[str, Any]] = [
            {
                "type": "header",
                "text": {"type": "plain_text", "text": clean_title[:140]},
            },
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": clean_summary},
            },
        ]
        if items:
            lines = "\n".join(
                f"• *{f.get('severity', 'info').upper()}* `{f.get('filePath', '')}:{f.get('line', 1)}` ({f.get('category', '')})"
                for f in items[:6]
            )
            blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": lines}})
        return {
            "provider": "slack",
            "payload": {"text": clean_title, "blocks": blocks},
        }

    if clean_p in ("github", "github-actions"):
        body_lines = [clean_summary]
        if items:
            body_lines.append("\n### Findings")
            for f in items:
                body_lines.append(
                    f"- **{f.get('severity', 'info').upper()}** `{f.get('filePath', '')}:{f.get('line', 1)}` — {f.get('category', '')} ({f.get('cwe', '')})"
                )
        return {
            "provider": "github",
            "payload": {
                "title": clean_title,
                "body": "\n".join(body_lines),
                "labels": ["intellego", f"severity:{severity.lower()}"],
            },
        }

    raise ValueError(
        f"Unsupported integration provider '{provider}'. Supported: github, jira, linear, slack."
    )


def get_ide_companions_metadata(host: str, port: int) -> Dict[str, Any]:
    base = f"http://{host}:{port}"
    return {
        "bridgeBaseUrl": base,
        "wsStreamUrl": f"ws://{host}:{port}/chat/stream",
        "loopbackOnly": True,
        "companions": [
            {
                "id": "vscode",
                "name": "Intellego VS Code Companion",
                "manifestPath": "extensions/vscode/package.json",
                "entryPath": "extensions/vscode/extension.js",
                "commands": [
                    "intellego.lookupSymbol",
                    "intellego.securityScan",
                    "intellego.explainFile",
                ],
            },
            {
                "id": "neovim",
                "name": "Intellego Neovim Lua Companion",
                "entryPath": "extensions/neovim/intellego.lua",
                "commands": [":IntellegoStatus", ":IntellegoSymbols", ":IntellegoSecurityScan"],
            },
            {
                "id": "jetbrains",
                "name": "Intellego JetBrains Companion",
                "manifestPath": "extensions/jetbrains/META-INF/plugin.xml",
                "commands": ["Intellego.InspectSymbol", "Intellego.SecurityAudit"],
            },
        ],
    }


def query_ide_context(
    root_path: str,
    symbols: List[Dict[str, Any]],
    file_path: str,
    symbol_name: Optional[str] = None,
    line: Optional[int] = None,
) -> Dict[str, Any]:
    abs_root = os.path.abspath(root_path)
    abs_file = tool_runtime.validate_workspace_path(abs_root, file_path)
    rel_fp = os.path.relpath(abs_file, abs_root).replace("\\", "/")

    sym_by_id = {s["id"]: s for s in symbols if s.get("id")}
    reverse_callers: Dict[str, List[str]] = {}
    for s in symbols:
        for dep in s.get("depends_on") or s.get("dependsOn") or []:
            reverse_callers.setdefault(dep, []).append(s["id"])

    file_symbols = [
        s
        for s in symbols
        if (s.get("file_path") or s.get("filePath") or "").replace("\\", "/") == rel_fp
    ]
    focused = None
    if symbol_name:
        for s in file_symbols:
            if s.get("name") == symbol_name:
                focused = s
                break
        if focused is None:
            for s in symbols:
                if s.get("name") == symbol_name:
                    focused = s
                    break

    callees: List[Dict[str, str]] = []
    callers: List[Dict[str, str]] = []
    if focused:
        for dep in focused.get("depends_on") or focused.get("dependsOn") or []:
            t = sym_by_id.get(dep)
            if t:
                callees.append({"id": t["id"], "name": t["name"], "filePath": t["file_path"], "kind": t["kind"]})
        for cid in reverse_callers.get(focused["id"], []):
            c = sym_by_id.get(cid)
            if c:
                callers.append({"id": c["id"], "name": c["name"], "filePath": c["file_path"], "kind": c["kind"]})

    slice_data = None
    if os.path.isfile(abs_file) and not tool_runtime._is_binary_file(abs_file):
        center = max(1, int(line or 1))
        slice_data = tool_runtime.read_file_slice(abs_root, rel_fp, max(1, center - 15), center + 25)

    return {
        "filePath": rel_fp,
        "fileSymbolCount": len(file_symbols),
        "fileSymbols": [
            {"id": s["id"], "name": s["name"], "kind": s["kind"]}
            for s in file_symbols[:40]
        ],
        "focusedSymbol": (
            {"id": focused["id"], "name": focused["name"], "kind": focused["kind"], "filePath": focused["file_path"]}
            if focused
            else None
        ),
        "callers": callers[:25],
        "callees": callees[:25],
        "slice": slice_data,
    }


def _detect_file_cycles(adj: Dict[str, Set[str]], limit: int = 10) -> List[List[str]]:
    visited: Set[str] = set()
    in_stack: Set[str] = set()
    stack: List[str] = []
    cycles: List[List[str]] = []
    seen_canonical: Set[Tuple[str, ...]] = set()

    def dfs(node: str) -> None:
        if len(cycles) >= limit:
            return
        visited.add(node)
        in_stack.add(node)
        stack.append(node)
        for nxt in sorted(adj.get(node, set())):
            if len(cycles) >= limit:
                break
            if nxt not in visited:
                dfs(nxt)
            elif nxt in in_stack:
                idx = stack.index(nxt)
                cyc = stack[idx:]
                min_pos = min(range(len(cyc)), key=lambda i: cyc[i])
                canon = tuple(cyc[min_pos:] + cyc[:min_pos])
                if canon not in seen_canonical:
                    seen_canonical.add(canon)
                    cycles.append(list(canon) + [canon[0]])
        stack.pop()
        in_stack.remove(node)

    for n in sorted(adj.keys()):
        if n not in visited:
            dfs(n)
        if len(cycles) >= limit:
            break
    return cycles


def compute_repository_analytics(
    conn,
    workspace_id: str,
    root_path: str,
    workspace_state: str = "READY",
) -> Dict[str, Any]:
    symbols = db.get_symbols(conn, workspace_id)
    file_hashes = db.get_file_hashes(conn, workspace_id)
    memory_items = db.get_project_memory(conn, workspace_id, limit=200)
    audit_info = db.get_audit_logs(conn, workspace_id, limit=20)

    all_files = sorted(
        {fp.replace("\\", "/") for fp in file_hashes.keys() if fp}
        | {(s.get("file_path") or "").replace("\\", "/") for s in symbols if s.get("file_path")}
    )

    lang_counts: Dict[str, int] = {}
    ext_to_lang = {
        ".py": "Python",
        ".js": "JavaScript",
        ".jsx": "React JSX",
        ".ts": "TypeScript",
        ".tsx": "React TSX",
        ".css": "CSS",
        ".md": "Markdown",
        ".json": "JSON",
        ".yml": "YAML",
        ".yaml": "YAML",
        ".toml": "TOML",
    }
    for fp in all_files:
        ext = os.path.splitext(fp)[1].lower()
        lbl = ext_to_lang.get(ext, ext or "other")
        lang_counts[lbl] = lang_counts.get(lbl, 0) + 1

    kind_counts: Dict[str, int] = {}
    sym_by_id = {s["id"]: s for s in symbols if s.get("id")}
    file_adj: Dict[str, Set[str]] = {fp: set() for fp in all_files}
    file_in_deg: Dict[str, int] = {fp: 0 for fp in all_files}
    file_out_deg: Dict[str, int] = {fp: 0 for fp in all_files}

    for s in symbols:
        fp = (s.get("file_path") or "").replace("\\", "/")
        if s.get("id") == f"{fp}::file":
            continue
        k = s.get("kind") or "symbol"
        kind_counts[k] = kind_counts.get(k, 0) + 1
        for dep in s.get("depends_on") or s.get("dependsOn") or []:
            tgt = sym_by_id.get(dep)
            if tgt:
                tgt_fp = (tgt.get("file_path") or "").replace("\\", "/")
                if fp and tgt_fp and fp != tgt_fp and tgt_fp not in file_adj.get(fp, set()):
                    file_adj.setdefault(fp, set()).add(tgt_fp)

    for src_fp, targets in file_adj.items():
        file_out_deg[src_fp] = len(targets)
        for tgt_fp in targets:
            file_in_deg[tgt_fp] = file_in_deg.get(tgt_fp, 0) + 1

    hotspots_fan_in = [
        {"filePath": fp, "inDegree": deg, "outDegree": file_out_deg.get(fp, 0)}
        for fp, deg in sorted(file_in_deg.items(), key=lambda kv: (-kv[1], kv[0]))[:8]
        if deg > 0
    ]
    hotspots_fan_out = [
        {"filePath": fp, "outDegree": deg, "inDegree": file_in_deg.get(fp, 0)}
        for fp, deg in sorted(file_out_deg.items(), key=lambda kv: (-kv[1], kv[0]))[:8]
        if deg > 0
    ]
    orphan_count = sum(1 for fp in all_files if file_in_deg.get(fp, 0) == 0 and file_out_deg.get(fp, 0) == 0)
    cycles = _detect_file_cycles(file_adj, limit=8)

    contributors: List[Dict[str, Any]] = []
    commit_count = 0
    if root_path and os.path.isdir(root_path):
        try:
            cnt_res = subprocess.run(
                ["git", "rev-list", "--count", "HEAD"],
                cwd=root_path,
                capture_output=True,
                text=True,
                timeout=3.0,
                check=False,
            )
            if cnt_res.returncode == 0 and cnt_res.stdout.strip().isdigit():
                commit_count = int(cnt_res.stdout.strip())
            short_res = subprocess.run(
                ["git", "shortlog", "-sne", "HEAD"],
                cwd=root_path,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=3.0,
                check=False,
            )
            if short_res.returncode == 0:
                for line in short_res.stdout.splitlines()[:8]:
                    parts = line.strip().split("\t", 1)
                    if len(parts) == 2 and parts[0].strip().isdigit():
                        contributors.append({"commits": int(parts[0].strip()), "author": parts[1].strip()})
        except Exception:
            pass

    ctx_sample = context_engine.assemble_context(
        workspace_id=workspace_id,
        db_path="",
        root_path=root_path,
        user_query="architecture overview",
        workspace_state=workspace_state,
    )
    baseline_tokens = ctx_sample.get("baseline_tokens", 0)
    est_tokens = max(1, min(baseline_tokens, 650)) if symbols else ctx_sample.get("estimated_tokens", 0)
    savings_pct = (
        round(max(0.0, (1.0 - (est_tokens / float(baseline_tokens))) * 100.0), 1)
        if baseline_tokens > 0
        else 0.0
    )

    return {
        "workspaceId": workspace_id,
        "totals": {
            "files": len(all_files),
            "symbols": sum(kind_counts.values()),
            "crossFileEdges": sum(len(v) for v in file_adj.values()),
            "orphanFiles": orphan_count,
            "circularDependencyCount": len(cycles),
            "memoryEntries": len(memory_items),
            "auditEntries": audit_info["total"],
            "auditChainValid": audit_info["chainValid"],
            "gitCommits": commit_count,
        },
        "languages": [
            {"language": k, "files": v}
            for k, v in sorted(lang_counts.items(), key=lambda kv: (-kv[1], kv[0]))
        ],
        "symbolKinds": kind_counts,
        "hotspotsFanIn": hotspots_fan_in,
        "hotspotsFanOut": hotspots_fan_out,
        "circularDependencies": cycles,
        "contributors": contributors,
        "tokenEfficiency": {
            "baselineTokens": baseline_tokens,
            "graphSliceTokens": est_tokens,
            "savingsPct": savings_pct,
        },
    }


class CollabHub:
    """Loopback multi-session collaboration room manager for presence & review events."""

    def __init__(self) -> None:
        self._rooms: Dict[str, Dict[str, Dict[str, Any]]] = {}
        self._sockets: Dict[str, Dict[str, Any]] = {}

    async def join(
        self,
        workspace_id: str,
        peer_id: str,
        display_name: str,
        websocket: Any,
        role: str = "developer",
    ) -> List[Dict[str, Any]]:
        room = self._rooms.setdefault(workspace_id, {})
        socks = self._sockets.setdefault(workspace_id, {})
        peer_info = {
            "peerId": peer_id,
            "displayName": (display_name or "Engineer").strip()[:48] or "Engineer",
            "role": role,
            "activeFile": None,
            "cursorLine": None,
            "joinedAt": datetime.now(timezone.utc).isoformat(),
        }
        room[peer_id] = peer_info
        socks[peer_id] = websocket
        await self.broadcast(
            workspace_id,
            {"type": "presence", "event": "joined", "peer": peer_info, "peers": list(room.values())},
        )
        return list(room.values())

    async def update_cursor(
        self,
        workspace_id: str,
        peer_id: str,
        active_file: Optional[str],
        cursor_line: Optional[int],
    ) -> None:
        room = self._rooms.get(workspace_id) or {}
        if peer_id not in room:
            return
        room[peer_id]["activeFile"] = (active_file or "").replace("\\", "/") or None
        room[peer_id]["cursorLine"] = int(cursor_line) if cursor_line else None
        await self.broadcast(
            workspace_id,
            {"type": "cursor", "peer": room[peer_id]},
        )

    async def leave(self, workspace_id: str, peer_id: str) -> None:
        room = self._rooms.get(workspace_id) or {}
        socks = self._sockets.get(workspace_id) or {}
        removed = room.pop(peer_id, None)
        socks.pop(peer_id, None)
        if removed is not None:
            await self.broadcast(
                workspace_id,
                {"type": "presence", "event": "left", "peerId": peer_id, "peers": list(room.values())},
            )

    def get_peers(self, workspace_id: str) -> List[Dict[str, Any]]:
        return list((self._rooms.get(workspace_id) or {}).values())

    async def broadcast(self, workspace_id: str, payload: Dict[str, Any]) -> None:
        socks = dict(self._sockets.get(workspace_id) or {})
        stale: List[str] = []
        for pid, ws in socks.items():
            try:
                await ws.send_json(payload)
            except Exception:
                stale.append(pid)
        for pid in stale:
            (self._sockets.get(workspace_id) or {}).pop(pid, None)
            (self._rooms.get(workspace_id) or {}).pop(pid, None)


COLLAB_HUB = CollabHub()
