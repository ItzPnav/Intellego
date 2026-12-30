import difflib
import os
import urllib.parse
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set

# In-memory store for pending edit previews: {preview_id: preview_data}
pending_previews: Dict[str, Dict[str, Any]] = {}

_IGNORED_DIRS: Set[str] = {
    ".git",
    ".intellego",
    "__pycache__",
    "node_modules",
    ".venv",
    "venv",
    "env",
    "dist",
    "release",
    "build",
    "out",
    ".next",
    ".vite",
    "graphify-out",
}

_BINARY_EXTS: Set[str] = {
    ".pyc",
    ".pyo",
    ".pyd",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".ico",
    ".pdf",
    ".zip",
    ".tar",
    ".gz",
    ".exe",
    ".dll",
    ".so",
    ".dylib",
    ".woff",
    ".woff2",
    ".eot",
    ".ttf",
    ".db",
    ".db-wal",
    ".db-shm",
    ".sqlite",
    ".bin",
    ".obj",
    ".class",
}


def _resolve_candidate_path(abs_root: str, target_path: str) -> str:
    clean_target = str(target_path).strip()
    if "\x00" in clean_target:
        raise ValueError(
            f"Path traversal detected: null byte in path '{target_path}'."
        )
    decoded_target = urllib.parse.unquote(clean_target)
    if "\x00" in decoded_target:
        raise ValueError(
            f"Path traversal detected: encoded null byte in path '{target_path}'."
        )
    if (
        clean_target.startswith("\\\\")
        or clean_target.startswith("//")
        or decoded_target.startswith("\\\\")
        or decoded_target.startswith("//")
    ):
        raise ValueError(
            f"Path traversal detected: UNC/network path '{target_path}' is outside workspace root."
        )
    if "%" in clean_target and decoded_target != clean_target:
        decoded_cand = _resolve_candidate_path(abs_root, decoded_target)
        _assert_within_root(abs_root, decoded_cand, target_path, abs_root)

    is_absolute_drive = os.path.isabs(clean_target) and (
        len(clean_target) >= 2 and clean_target[1] == ":"
    )
    if not is_absolute_drive and not (os.name != "nt" and os.path.isabs(clean_target)):
        clean_rel = clean_target.lstrip("/\\")
        return os.path.abspath(os.path.join(abs_root, clean_rel))
    return os.path.abspath(clean_target)


def _assert_within_root(abs_root: str, abs_target: str, raw_target: str, root_path: str) -> None:
    real_root = os.path.realpath(abs_root)
    real_target = os.path.realpath(abs_target)
    for root_cand, target_cand in ((abs_root, abs_target), (real_root, real_target)):
        try:
            common = os.path.commonpath([root_cand, target_cand])
        except ValueError:
            raise ValueError(
                f"Path traversal detected: target path '{raw_target}' is on a different drive than workspace root '{root_path}'"
            )
        if os.path.normcase(common) != os.path.normcase(root_cand):
            raise ValueError(
                f"Path traversal detected: target path '{raw_target}' is outside workspace root '{root_path}'"
            )


def validate_workspace_path(root_path: str, target_path: str) -> str:
    """Validate that target_path resolves strictly within root_path and return its absolute path.
    Raises ValueError if outside root_path or if target is a directory.
    """
    if not target_path or not str(target_path).strip():
        raise ValueError("Target file path cannot be empty.")

    abs_root = os.path.abspath(root_path)
    abs_target = _resolve_candidate_path(abs_root, target_path)
    _assert_within_root(abs_root, abs_target, target_path, root_path)

    if os.path.normcase(abs_target) == os.path.normcase(abs_root):
        raise ValueError(
            f"Target path '{target_path}' resolves to the workspace root directory, not a file."
        )

    if os.path.exists(abs_target) and os.path.isdir(abs_target):
        raise ValueError(f"Target path '{target_path}' is a directory, not a file.")

    return abs_target


def generate_unified_diff(
    file_path_rel: str, original_content: str, proposed_content: str
) -> str:
    """Generate a clean unified diff string."""
    original_lines = original_content.splitlines()
    proposed_lines = proposed_content.splitlines()

    diff = difflib.unified_diff(
        original_lines,
        proposed_lines,
        fromfile=f"a/{file_path_rel}",
        tofile=f"b/{file_path_rel}",
        lineterm="",
    )
    return "\n".join(diff)


VALID_OPERATIONS: Set[str] = {
    "create",
    "modify",
    "replace",
    "delete",
    "insert",
    "rename",
    "move",
}


def create_edit_preview(
    workspace_root: str,
    file_path_rel: str,
    proposed_content: str,
    operation: str = "replace",
    line: Optional[int] = None,
    anchor: Optional[str] = None,
) -> Dict[str, Any]:
    """Create a pending edit preview and store it in memory with 1-hour TTL. Returns the EditPreview dict."""
    clean_op = (operation or "replace").strip().lower()
    if clean_op not in VALID_OPERATIONS:
        return {
            "error": f"Invalid operation '{operation}'. Supported operations: {', '.join(sorted(VALID_OPERATIONS))}."
        }

    try:
        abs_path = validate_workspace_path(workspace_root, file_path_rel)
    except ValueError as e:
        return {"error": str(e)}

    original_content = ""
    file_exists = os.path.exists(abs_path) and os.path.isfile(abs_path)
    if file_exists:
        try:
            with open(abs_path, "r", encoding="utf-8", errors="ignore") as f:
                original_content = f.read()
        except Exception as e:
            original_content = f"<Error reading file: {e}>"

    if clean_op == "insert":
        if file_exists and original_content:
            orig_lines = original_content.splitlines(keepends=True)
            insert_text = proposed_content
            if insert_text and not insert_text.endswith("\n") and orig_lines:
                insert_text += "\n"

            if anchor is not None and str(anchor).strip():
                anchor_str = str(anchor).strip()
                insert_idx = None
                for i, orig_line in enumerate(orig_lines):
                    if anchor_str in orig_line:
                        insert_idx = i + 1  # insert immediately after anchor line
                        break
                if insert_idx is not None:
                    new_lines = orig_lines[:insert_idx] + [insert_text] + orig_lines[insert_idx:]
                    full_content = "".join(new_lines)
                else:
                    if orig_lines and not orig_lines[-1].endswith("\n"):
                        orig_lines[-1] += "\n"
                    full_content = "".join(orig_lines) + insert_text
            elif line is not None:
                target_line = max(1, int(line))
                if target_line <= 1:
                    new_lines = [insert_text] + orig_lines
                elif target_line > len(orig_lines):
                    if orig_lines and not orig_lines[-1].endswith("\n"):
                        orig_lines[-1] += "\n"
                    new_lines = orig_lines + [insert_text]
                else:
                    idx = target_line - 1
                    new_lines = orig_lines[:idx] + [insert_text] + orig_lines[idx:]
                full_content = "".join(new_lines)
            else:
                if orig_lines and not orig_lines[-1].endswith("\n"):
                    orig_lines[-1] += "\n"
                full_content = "".join(orig_lines) + insert_text
        else:
            full_content = proposed_content
    elif clean_op == "delete":
        full_content = ""
    else:
        full_content = proposed_content

    diff_text = generate_unified_diff(file_path_rel, original_content, full_content)

    preview_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(hours=1)

    preview_data = {
        "id": preview_id,
        "filePath": file_path_rel,
        "operation": clean_op,
        "diff": diff_text,
        "proposed_content": full_content,
        "createdAt": now.isoformat(),
        "expiresAt": expires_at.isoformat(),
        "requiresApproval": True,
    }

    pending_previews[preview_id] = {
        "workspace_root": workspace_root,
        "file_path_abs": abs_path,
        "proposed_content": full_content,
        "operation": clean_op,
        "expires_at": expires_at,
        "preview_data": preview_data,
    }

    return preview_data


def apply_edit(preview_id: str) -> Dict[str, Any]:
    """Apply a pending edit preview, writing the changes to disk."""
    if preview_id not in pending_previews:
        return {"success": False, "error": f"Preview ID '{preview_id}' not found or expired."}

    edit_info = pending_previews[preview_id]

    if "expires_at" in edit_info and datetime.now(timezone.utc) > edit_info["expires_at"]:
        del pending_previews[preview_id]
        return {"success": False, "error": f"Preview ID '{preview_id}' has expired."}

    abs_path = edit_info["file_path_abs"]
    proposed_content = edit_info["proposed_content"]
    operation = edit_info.get("operation", "replace")

    try:
        if operation == "delete":
            if os.path.exists(abs_path):
                os.remove(abs_path)
            del pending_previews[preview_id]
            return {"success": True, "message": f"Successfully deleted {abs_path}"}

        os.makedirs(os.path.dirname(abs_path), exist_ok=True)

        with open(abs_path, "w", encoding="utf-8") as f:
            f.write(proposed_content)

        del pending_previews[preview_id]
        return {"success": True, "message": f"Successfully applied changes to {abs_path}"}
    except Exception as e:
        return {"success": False, "error": f"Failed to write file: {e}"}


def get_preview(preview_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve details of a pending preview."""
    if preview_id in pending_previews:
        return pending_previews[preview_id]["preview_data"]
    return None


def clear_previews(workspace_root: Optional[str] = None) -> None:
    """Clear pending edit previews for a workspace or all."""
    global pending_previews
    if workspace_root:
        abs_root = os.path.abspath(workspace_root)
        pending_previews = {
            k: v
            for k, v in pending_previews.items()
            if os.path.normcase(v.get("workspace_root", "")) != os.path.normcase(abs_root)
        }
    else:
        pending_previews.clear()


def _is_binary_file(file_path: str) -> bool:
    _, ext = os.path.splitext(file_path)
    if ext.lower() in _BINARY_EXTS:
        return True
    try:
        with open(file_path, "rb") as f:
            chunk = f.read(4096)
        return b"\x00" in chunk
    except OSError:
        return True


def _search_single_file(
    abs_root: str,
    abs_file: str,
    query_lower: str,
    results: List[Dict[str, Any]],
    max_results: int,
) -> None:
    if len(results) >= max_results:
        return
    try:
        validated = validate_workspace_path(abs_root, abs_file)
    except ValueError:
        return
    if not os.path.isfile(validated):
        return
    try:
        if os.path.getsize(validated) > 2_000_000:
            return
    except OSError:
        return
    if _is_binary_file(validated):
        return

    rel_path = os.path.relpath(validated, abs_root).replace("\\", "/")
    try:
        with open(validated, "r", encoding="utf-8", errors="ignore") as f:
            for line_num, line in enumerate(f, start=1):
                if query_lower in line.lower():
                    results.append(
                        {
                            "filePath": rel_path,
                            "line": line_num,
                            "snippet": line.strip()[:240],
                        }
                    )
                    if len(results) >= max_results:
                        return
    except OSError:
        return


def search_workspace(
    workspace_root: str,
    query: str,
    max_results: int = 25,
    subpath: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Strictly workspace-jailed read-only text search across non-ignored text files."""
    if not workspace_root or not os.path.isdir(workspace_root):
        raise ValueError("Invalid workspace root directory.")
    clean_query = "" if query is None else str(query).strip()
    if not clean_query:
        raise ValueError("Search query cannot be empty.")

    abs_root = os.path.abspath(workspace_root)
    search_root = abs_root
    if subpath is not None and str(subpath).strip():
        candidate = _resolve_candidate_path(abs_root, str(subpath))
        _assert_within_root(abs_root, candidate, str(subpath), workspace_root)
        search_root = candidate

    limit = max(1, int(max_results))
    query_lower = clean_query.lower()
    results: List[Dict[str, Any]] = []

    if os.path.isfile(search_root):
        _search_single_file(abs_root, search_root, query_lower, results, limit)
        return results

    if not os.path.isdir(search_root):
        return results

    for root, dirs, files in os.walk(search_root, followlinks=False):
        dirs[:] = sorted(
            d
            for d in dirs
            if d not in _IGNORED_DIRS
            and not d.startswith(".")
            and not os.path.islink(os.path.join(root, d))
        )
        for fname in sorted(files):
            if fname.startswith("."):
                continue
            full_path = os.path.join(root, fname)
            if os.path.islink(full_path):
                continue
            _search_single_file(abs_root, full_path, query_lower, results, limit)
            if len(results) >= limit:
                return results

    return results


def read_file_slice(
    workspace_root: str,
    file_path_rel: str,
    start_line: int = 1,
    end_line: int = 120,
) -> Dict[str, Any]:
    """Read a bounded 1-indexed line slice from a workspace-contained text file."""
    abs_root = os.path.abspath(workspace_root)
    abs_path = validate_workspace_path(workspace_root, file_path_rel)

    if not os.path.isfile(abs_path):
        raise FileNotFoundError(f"File not found inside workspace: '{file_path_rel}'")
    if _is_binary_file(abs_path):
        raise ValueError(f"Cannot read binary file '{file_path_rel}'.")

    start = max(1, int(start_line))
    end = max(start, int(end_line))

    with open(abs_path, "r", encoding="utf-8", errors="ignore") as f:
        lines = f.read().splitlines()

    total_lines = len(lines)
    sliced = lines[start - 1 : end]
    actual_end = min(end, total_lines) if total_lines >= start else start - 1
    rel_path = os.path.relpath(abs_path, abs_root).replace("\\", "/")

    return {
        "filePath": rel_path,
        "startLine": start,
        "endLine": actual_end,
        "totalLines": total_lines,
        "content": "\n".join(sliced),
    }
