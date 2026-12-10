import os
import re
import subprocess
import threading
from typing import Any, Dict, List, Optional, Set

import database as db
import scanner

_LKG_LOCK = threading.Lock()
_LKG_CACHE: Dict[str, Dict[str, Any]] = {}

_STOP_WORDS: Set[str] = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "can",
    "do",
    "does",
    "for",
    "from",
    "how",
    "i",
    "in",
    "is",
    "it",
    "me",
    "my",
    "of",
    "on",
    "or",
    "please",
    "show",
    "tell",
    "that",
    "the",
    "this",
    "to",
    "was",
    "what",
    "where",
    "which",
    "who",
    "why",
    "with",
    "you",
}

_BINARY_EXTS: Set[str] = scanner.IGNORED_EXTS | {
    ".svg",
    ".mp3",
    ".mp4",
    ".wav",
    ".avi",
    ".mov",
    ".webp",
    ".bmp",
    ".tiff",
}


def clear_cache(workspace_id: Optional[str] = None) -> None:
    """Clear the in-memory last_known_good context cache for one or all workspaces."""
    with _LKG_LOCK:
        if workspace_id is None:
            _LKG_CACHE.clear()
        else:
            _LKG_CACHE.pop(workspace_id, None)


def _estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return (len(text) + 3) // 4


def _tokenize_query(query: str) -> List[str]:
    if not query:
        return []
    raw_tokens = re.findall(r"[A-Za-z0-9_./-]+", query)
    expanded: List[str] = []
    for tok in raw_tokens:
        low = tok.lower()
        expanded.append(low)
        camel_split = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", tok)
        for part in re.findall(r"[a-z0-9]+", camel_split.lower()):
            if part not in expanded:
                expanded.append(part)

    filtered = [t for t in expanded if len(t) >= 2 and t not in _STOP_WORDS]
    return filtered or [t for t in expanded if len(t) >= 1]


def _score_symbol(sym: Dict[str, Any], tokens: List[str]) -> int:
    if not tokens:
        return 0
    name = (sym.get("name") or "").lower()
    fpath = (sym.get("file_path") or sym.get("filePath") or "").lower()
    fname = os.path.basename(fpath)
    stem, _ = os.path.splitext(fname)

    score = 0
    for tok in tokens:
        if tok == name:
            score += 12
        elif len(tok) >= 2 and tok in name:
            score += 6
        if tok in (fname, stem, fpath):
            score += 8
        elif len(tok) >= 2 and tok in fpath:
            score += 4

    if score > 0 and sym.get("kind") in ("class", "function"):
        score += 1
    return score


def _select_matched_symbols(
    all_symbols: List[Dict[str, Any]],
    user_query: str,
    primary_limit: int = 12,
    total_limit: int = 30,
) -> List[Dict[str, Any]]:
    if not all_symbols:
        return []

    tokens = _tokenize_query(user_query)
    scored: List[tuple] = []
    for sym in all_symbols:
        s = _score_symbol(sym, tokens)
        if s > 0:
            scored.append((s, sym.get("kind") in ("class", "function"), sym))

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    primary = [item[2] for item in scored[:primary_limit]]

    if not primary:
        preferred = [s for s in all_symbols if s.get("kind") in ("class", "function")]
        others = [s for s in all_symbols if s.get("kind") not in ("class", "function")]
        primary = (preferred + others)[:primary_limit]

    by_id: Dict[str, Dict[str, Any]] = {s["id"]: s for s in all_symbols if s.get("id")}
    reverse_deps: Dict[str, List[Dict[str, Any]]] = {}
    for s in all_symbols:
        for dep_id in s.get("depends_on") or s.get("dependsOn") or []:
            reverse_deps.setdefault(dep_id, []).append(s)

    selected: List[Dict[str, Any]] = []
    seen_ids: Set[str] = set()

    def add_sym(sym_obj: Dict[str, Any]) -> None:
        sid = sym_obj.get("id")
        if sid and sid not in seen_ids and len(selected) < total_limit:
            seen_ids.add(sid)
            selected.append(sym_obj)

    for sym in primary:
        add_sym(sym)

    # Expand 1-hop forward depends_on neighbors
    for sym in primary:
        for dep_id in sym.get("depends_on") or sym.get("dependsOn") or []:
            neighbor = by_id.get(dep_id)
            if neighbor is not None:
                add_sym(neighbor)

    # Expand 1-hop reverse callers if room remains
    for sym in primary:
        for caller in reverse_deps.get(sym.get("id", ""), []):
            add_sym(caller)

    return selected


def _fetch_git_commits(root_path: str, limit: int = 5) -> List[str]:
    if not root_path or not os.path.isdir(root_path):
        return []
    try:
        res = subprocess.run(
            ["git", "log", f"-n{limit}", "--oneline"],
            cwd=root_path,
            capture_output=True,
            text=True,
            timeout=3.0,
            check=False,
        )
        if res.returncode != 0 or not res.stdout:
            return []
        return [line.strip() for line in res.stdout.splitlines() if line.strip()][:limit]
    except Exception:
        return []


def _estimate_baseline_tokens(root_path: str, max_files: int = 400, max_bytes: int = 2_000_000) -> int:
    if not root_path or not os.path.isdir(root_path):
        return 0

    abs_root = os.path.abspath(root_path)
    total_bytes = 0
    file_count = 0

    for root, dirs, files in os.walk(abs_root, followlinks=False):
        dirs[:] = [
            d
            for d in dirs
            if d not in scanner.IGNORED_DIRS
            and not d.startswith(".")
            and not os.path.islink(os.path.join(root, d))
        ]
        for fname in files:
            if fname.startswith("."):
                continue
            _, ext = os.path.splitext(fname)
            if ext.lower() in _BINARY_EXTS:
                continue
            full_path = os.path.join(root, fname)
            if os.path.islink(full_path):
                continue
            try:
                with open(full_path, "rb") as f:
                    sample = f.read(1024)
                if b"\x00" in sample:
                    continue
                size = os.path.getsize(full_path)
            except OSError:
                continue

            total_bytes += size
            file_count += 1
            if file_count >= max_files or total_bytes >= max_bytes:
                return (total_bytes + 3) // 4

    return (total_bytes + 3) // 4 if total_bytes > 0 else 0


def _fit_text_to_budget(lines: List[str], token_budget: int) -> str:
    max_chars = max(4, int(token_budget) * 4)
    kept: List[str] = []
    used = 0
    for line in lines:
        add_len = len(line) + (1 if kept else 0)
        if used + add_len <= max_chars:
            kept.append(line)
            used += add_len
        else:
            break

    text = "\n".join(kept)
    if _estimate_tokens(text) > token_budget:
        text = text[:max_chars]
    if not text and lines:
        text = lines[0][:max_chars]
    return text


def _format_context_lines(
    root_path: str,
    workspace_state: str,
    source: str,
    matched_symbols: List[Dict[str, Any]],
    memory_items: List[Dict[str, Any]],
    git_commits: List[str],
    all_file_paths: List[str],
) -> List[str]:
    ws_name = os.path.basename(os.path.abspath(root_path)) if root_path else "workspace"
    lines: List[str] = [
        f"Workspace: {ws_name} | State: {workspace_state} | Source: {source}"
    ]

    if memory_items:
        lines.append("")
        lines.append("Project Memory:")
        for m in memory_items:
            lines.append(f"- [{m.get('category', 'general')}] {m.get('key', '')}: {m.get('value', '')}")

    if matched_symbols:
        lines.append("")
        lines.append("Relevant Symbols & 1-Hop Dependencies:")
        for sym in matched_symbols:
            fpath = sym.get("file_path") or sym.get("filePath") or ""
            deps = sym.get("depends_on") or sym.get("dependsOn") or []
            dep_str = f" -> depends_on: {', '.join(deps[:5])}" if deps else ""
            lines.append(f"- [{sym.get('kind', 'symbol')}] {sym.get('name', '')} ({fpath}){dep_str}")

    if all_file_paths:
        lines.append("")
        lines.append(f"Indexed Files ({len(all_file_paths)} total): " + ", ".join(all_file_paths[:20]))

    if git_commits:
        lines.append("")
        lines.append("Recent Git Commits:")
        for c in git_commits:
            lines.append(f"- {c}")

    return lines


def assemble_context(
    workspace_id: str,
    db_path: str,
    root_path: str,
    user_query: str,
    workspace_state: str = "READY",
    token_budget: int = 2200,
) -> Dict[str, Any]:
    """Assemble minimal graph, memory, and git context under token_budget without LLM calls."""
    safe_budget = max(16, int(token_budget))

    if workspace_state == "RE-INDEXING":
        with _LKG_LOCK:
            cached = _LKG_CACHE.get(workspace_id)
            if cached is not None:
                lkg = dict(cached)
                lkg["degraded"] = True
                lkg["source"] = "last_known_good"
                if _estimate_tokens(lkg.get("context_text", "")) > safe_budget:
                    trimmed = _fit_text_to_budget(
                        lkg.get("context_text", "").splitlines(), safe_budget
                    )
                    lkg["context_text"] = trimmed
                    lkg["estimated_tokens"] = _estimate_tokens(trimmed)
                return lkg

    all_symbols: List[Dict[str, Any]] = []
    memory_items: List[Dict[str, Any]] = []

    if db_path and os.path.exists(db_path):
        conn = None
        try:
            conn = db.get_connection(db_path)
            all_symbols = db.get_symbols(conn, workspace_id)
            memory_items = db.get_project_memory(conn, workspace_id, limit=15)
        except Exception:
            all_symbols = []
            memory_items = []
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    matched_symbols = _select_matched_symbols(all_symbols, user_query)
    git_commits = _fetch_git_commits(root_path, limit=5)

    all_file_paths = sorted(
        {
            (s.get("file_path") or s.get("filePath") or "")
            for s in all_symbols
            if (s.get("file_path") or s.get("filePath"))
        }
    )

    degraded = workspace_state == "RE-INDEXING"
    source = "last_known_good" if degraded else "graph"

    lines = _format_context_lines(
        root_path=root_path,
        workspace_state=workspace_state,
        source=source,
        matched_symbols=matched_symbols,
        memory_items=memory_items,
        git_commits=git_commits,
        all_file_paths=all_file_paths,
    )
    context_text = _fit_text_to_budget(lines, safe_budget)
    estimated_tokens = _estimate_tokens(context_text)
    baseline_tokens = _estimate_baseline_tokens(root_path)

    if baseline_tokens > 0:
        savings_pct = round(
            max(0.0, (1.0 - (estimated_tokens / float(baseline_tokens))) * 100.0), 1
        )
    else:
        savings_pct = 0.0

    bundle: Dict[str, Any] = {
        "context_text": context_text,
        "matched_symbols": matched_symbols,
        "memory_items": memory_items,
        "git_commits": git_commits,
        "degraded": degraded,
        "source": source,
        "estimated_tokens": estimated_tokens,
        "baseline_tokens": baseline_tokens,
        "savings_pct": savings_pct,
    }

    if not degraded and workspace_id:
        with _LKG_LOCK:
            _LKG_CACHE[workspace_id] = dict(bundle)

    return bundle
