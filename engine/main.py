import hashlib
import json
import math
import os
import posixpath
import re
import sqlite3
import subprocess
import threading
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any, Dict, List, Optional, Set, Tuple

import httpx
import uvicorn
from fastapi import Body, FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, field_validator

import agent
import context_engine
import database as db
import scanner
import tool_runtime
import v2_v3

SPEC_VERSION = db.SPEC_VERSION

# Active State Store
active_workspace: Dict[str, Any] = {
    "id": None,
    "rootPath": None,
    "state": "UNOPENED",
    "lastIndexedAt": None,
    "db_path": None,
}

active_session_id: Optional[str] = None

_watcher_lock = threading.RLock()
_active_watcher: Optional[scanner.WorkspaceWatcher] = None
_reindex_lock = threading.Lock()


def _stop_active_watcher() -> None:
    """Synchronously stop and join the active file watcher so Windows handles never leak."""
    global _active_watcher
    with _watcher_lock:
        watcher = _active_watcher
        _active_watcher = None
    if watcher is not None:
        watcher.stop(timeout=3.0)


def _make_watcher_callback(ws_id: str, root_path: str, db_path: str):
    def _on_files_changed(changed_paths: List[str]) -> None:
        if not changed_paths:
            return
        with _reindex_lock:
            if (
                active_workspace.get("id") != ws_id
                or active_workspace.get("rootPath") != root_path
                or not os.path.isdir(root_path)
            ):
                return

            active_workspace["state"] = "RE-INDEXING"
            conn = None
            try:
                conn = db.get_connection(db_path)
                existing_hashes = db.get_file_hashes(conn, ws_id)
                existing_symbols = db.get_symbols(conn, ws_id)
                delta = scanner.scan_workspace_incremental(
                    root_path, existing_hashes, existing_symbols=existing_symbols
                )
                db.save_symbols_incremental(
                    conn,
                    ws_id,
                    delta["symbols_by_file"],
                    delta["removed_files"],
                    delta["updated_hashes"],
                    root_path=root_path,
                )
                last_indexed = datetime.now().isoformat()
                db.save_workspace(conn, ws_id, root_path, "READY", last_indexed)
                if active_workspace.get("id") == ws_id:
                    active_workspace["state"] = "READY"
                    active_workspace["lastIndexedAt"] = last_indexed
            except Exception:
                if active_workspace.get("id") == ws_id:
                    active_workspace["state"] = "READY"
            finally:
                if conn is not None:
                    try:
                        conn.close()
                    except Exception:
                        pass

    return _on_files_changed


def _start_watcher_for_active() -> None:
    global _active_watcher
    ws_id = active_workspace.get("id")
    root_path = active_workspace.get("rootPath")
    db_path = active_workspace.get("db_path")
    if not ws_id or not root_path or not db_path or not os.path.isdir(root_path):
        return

    _stop_active_watcher()
    watcher = scanner.WorkspaceWatcher(
        root_path,
        on_files_changed=_make_watcher_callback(ws_id, root_path, db_path),
        debounce_seconds=0.4,
    )
    watcher.start()
    with _watcher_lock:
        _active_watcher = watcher


def _ensure_watcher_started() -> None:
    with _watcher_lock:
        running = _active_watcher is not None and _active_watcher.is_running
    if not running:
        _start_watcher_for_active()


@asynccontextmanager
async def lifespan(fastapi_app: FastAPI):
    yield
    _stop_active_watcher()
    tool_runtime.clear_previews()
    context_engine.clear_cache()


app = FastAPI(title="Intellego Backend Sidecar", lifespan=lifespan)

# Restrict CORS to local loopback origins only
_LOOPBACK_ORIGINS = [
    "http://127.0.0.1",
    "http://127.0.0.1:3000",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:8000",
    "http://localhost",
    "http://localhost:3000",
    "http://localhost:5173",
    "http://localhost:8000",
    "app://.",
    "null",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_LOOPBACK_ORIGINS,
    allow_origin_regex=r"^https?://(127\.0\.0\.1|localhost)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    raw_errors = exc.errors()
    clean_errors = []
    for err in raw_errors:
        clean_errors.append(
            {
                "loc": [str(x) for x in err.get("loc", [])],
                "msg": str(err.get("msg", "")),
                "type": str(err.get("type", "")),
            }
        )
    first_err = clean_errors[0] if clean_errors else {}
    msg = first_err.get("msg", "Validation error")
    loc = " -> ".join(first_err.get("loc", []))
    detail = f"{loc}: {msg}" if loc else str(msg)
    return JSONResponse(
        status_code=422,
        content=get_envelope(
            False,
            "Request validation failed",
            error={"code": "VALIDATION_ERROR", "detail": detail, "errors": clean_errors},
        ),
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content=get_envelope(
            False,
            "Internal server error",
            error={"code": "INTERNAL_SERVER_ERROR", "detail": str(exc)},
        ),
    )


class OpenWorkspaceRequest(BaseModel):
    path: str


class ChatRequest(BaseModel):
    message: str
    sessionId: Optional[str] = None
    agentMode: Optional[str] = "core"


class ClearSessionRequest(BaseModel):
    sessionId: Optional[str] = None


class MemoryUpsertRequest(BaseModel):
    key: str
    category: str = "general"
    value: str


class ToolSearchRequest(BaseModel):
    query: str
    maxResults: Optional[int] = None
    max_results: Optional[int] = None
    subpath: Optional[str] = None


class EditPreviewRequest(BaseModel):
    filePath: Optional[str] = None
    file_path: Optional[str] = None
    proposedContent: Optional[str] = None
    proposed_content: Optional[str] = None
    operation: Optional[str] = "replace"
    line: Optional[int] = None
    anchor: Optional[str] = None

    @property
    def target_file(self) -> str:
        return (self.filePath or self.file_path or "").strip()

    @property
    def content(self) -> str:
        return (
            self.proposedContent
            if self.proposedContent is not None
            else (self.proposed_content or "")
        )

    @field_validator("operation", mode="before")
    @classmethod
    def validate_operation(cls, v: Optional[str]) -> str:
        if v is None:
            return "replace"
        clean = str(v).strip().lower()
        if clean not in tool_runtime.VALID_OPERATIONS:
            raise ValueError(
                f"Invalid operation '{v}'. Supported operations: {', '.join(sorted(tool_runtime.VALID_OPERATIONS))}."
            )
        return clean


class ApplyEditRequest(BaseModel):
    previewId: Optional[str] = None
    preview_id: Optional[str] = None


class CommitRequest(BaseModel):
    message: str


class GitBranchCreateRequest(BaseModel):
    name: str
    approved: bool = False


class GitCheckoutRequest(BaseModel):
    branch: str
    approved: bool = False


class GitStashRequest(BaseModel):
    message: Optional[str] = None
    approved: bool = False


class GitStashPopRequest(BaseModel):
    ref: Optional[str] = None
    approved: bool = False


class DocsGenerateRequest(BaseModel):
    target: str = "README.md"


class UpdateConfigRequest(BaseModel):
    provider: Optional[str] = None
    modelName: Optional[str] = None
    apiBase: Optional[str] = None
    apiKey: Optional[str] = None


class SecurityScanRequest(BaseModel):
    subpath: Optional[str] = None
    maxFindings: int = 200


class TestGenerateRequest(BaseModel):
    targetFile: str


class TestRunRequest(BaseModel):
    runner: str = "unittest"
    target: Optional[str] = None
    approved: bool = False


class RefactorPreviewRequest(BaseModel):
    operation: str
    oldName: Optional[str] = None
    newName: Optional[str] = None
    sourceFile: Optional[str] = None
    targetFile: Optional[str] = None
    symbolName: Optional[str] = None


class PluginRegisterRequest(BaseModel):
    manifest: Dict[str, Any]


class ProjectGenerateRequest(BaseModel):
    template: str = "python-fastapi"
    projectName: Optional[str] = None
    description: Optional[str] = None


class TeamMemoryImportRequest(BaseModel):
    bundle: Dict[str, Any]
    strategy: str = "last_write_wins"
    signingSecret: Optional[str] = None
    approved: bool = False


class TeamMemoryRemoteSyncRequest(BaseModel):
    endpointUrl: str
    strategy: str = "last_write_wins"
    signingSecret: Optional[str] = None
    authToken: Optional[str] = None
    approved: bool = False


class GovernancePolicyUpdateRequest(BaseModel):
    activeRole: str = "admin"
    activeActor: str = "local-owner"
    protectedGlobs: List[str] = []
    requireReview: bool = True
    ssoIssuer: Optional[str] = None
    ssoAudience: Optional[str] = None


class SsoVerifyRequest(BaseModel):
    token: str
    secret: Optional[str] = None
    expectedIssuer: Optional[str] = None
    expectedAudience: Optional[str] = None
    activateSeat: bool = True


class IdeContextRequest(BaseModel):
    filePath: str
    symbolName: Optional[str] = None
    line: Optional[int] = None


class IntegrationPayloadRequest(BaseModel):
    provider: str
    title: str
    summary: str
    projectKey: str = "INT"
    severity: str = "medium"
    includeSecurityFindings: bool = False


class IntegrationDispatchRequest(BaseModel):
    provider: str
    webhookUrl: str
    title: str
    summary: str
    projectKey: str = "INT"
    severity: str = "medium"
    authToken: Optional[str] = None
    approved: bool = False


class CollabAnnotationCreateRequest(BaseModel):
    author: str = "Engineer"
    targetPath: str
    content: str
    line: Optional[int] = None
    previewId: Optional[str] = None


class CollabAnnotationResolveRequest(BaseModel):
    annotationId: str
    resolved: bool = True


class GraphNodePosition(BaseModel):
    id: str
    x: float
    y: float


class SaveGraphLayoutRequest(BaseModel):
    positions: List[GraphNodePosition]
    workspaceId: Optional[str] = None


def get_envelope(
    success: bool, message: str, data: Any = None, error: Any = None
) -> Dict[str, Any]:
    envelope: Dict[str, Any] = {
        "success": success,
        "message": message,
        "specVersion": SPEC_VERSION,
    }
    if data is not None:
        envelope["data"] = data
    if error is not None:
        envelope["error"] = error
    return envelope


def ensure_active_workspace() -> Optional[Dict[str, Any]]:
    """Return None when a workspace is open, or a structured NO_ACTIVE_WORKSPACE ApiResponse error."""
    if (
        not active_workspace.get("id")
        or not active_workspace.get("db_path")
        or not active_workspace.get("rootPath")
    ):
        return get_envelope(
            False,
            "No active workspace open",
            error={
                "code": "NO_ACTIVE_WORKSPACE",
                "detail": "A workspace must be opened before performing this action.",
            },
        )
    return None


def _enforce_workspace_governance(
    permission: str, target_path: Optional[str] = None
) -> Optional[JSONResponse]:
    ws_id = active_workspace.get("id")
    db_path = active_workspace.get("db_path")
    if not ws_id or not db_path or not os.path.isfile(db_path):
        return None
    conn = None
    try:
        conn = db.get_connection(db_path)
        allowed, code, detail = v2_v3.check_governance_permission(
            conn, ws_id, permission, target_path=target_path
        )
        if not allowed:
            return JSONResponse(
                status_code=403,
                content=get_envelope(
                    False,
                    detail or "Action blocked by workspace governance policy",
                    error={"code": code or "GOVERNANCE_DENIED", "detail": detail or "Denied"},
                ),
            )
    except sqlite3.DatabaseError:
        return None
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    return None


def _record_workspace_audit(action: str, target: str, detail: str = "") -> None:
    ws_id = active_workspace.get("id")
    db_path = active_workspace.get("db_path")
    if not ws_id or not db_path or not os.path.isfile(db_path):
        return
    conn = None
    try:
        conn = db.get_connection(db_path)
        db.append_audit_log(conn, ws_id, action=action, target=target, detail=detail)
    except Exception:
        pass
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


@app.get("/health")
def health_check():
    return get_envelope(True, "Engine is alive", {"status": "ok"})


@app.post("/workspace/open")
def open_workspace(req: OpenWorkspaceRequest):
    global active_workspace, active_session_id

    if not req.path or not req.path.strip():
        return get_envelope(
            False,
            "Workspace path cannot be empty",
            error={"code": "EMPTY_PATH", "detail": "A non-empty path is required."},
        )

    root_path = os.path.abspath(req.path.strip())
    if not os.path.exists(root_path):
        return get_envelope(
            False,
            "Directory does not exist",
            error={
                "code": "PATH_NOT_FOUND",
                "detail": f"Path '{req.path}' was not found on this machine.",
            },
        )

    if not os.path.isdir(root_path):
        return get_envelope(
            False,
            "Path is not a directory",
            error={
                "code": "NOT_A_DIRECTORY",
                "detail": f"Path '{req.path}' is a file, not a directory.",
            },
        )

    _stop_active_watcher()
    tool_runtime.clear_previews()

    ws_id = hashlib_path(root_path)
    db_dir = os.path.join(root_path, ".intellego")
    os.makedirs(db_dir, exist_ok=True)
    gi_path = os.path.join(db_dir, ".gitignore")
    if not os.path.exists(gi_path):
        try:
            with open(gi_path, "w", encoding="utf-8") as f:
                f.write("*\n")
        except Exception:
            pass
    db_path = os.path.join(db_dir, "workspace.db")

    try:
        db.init_db(db_path)
    except Exception as e:
        return get_envelope(
            False,
            "Failed to initialize workspace database",
            error={"code": "DB_INIT_ERROR", "detail": str(e)},
        )

    last_indexed = None
    conn = None
    try:
        conn = db.get_connection(db_path)
        existing_ws = db.get_workspace(conn, ws_id)
        if existing_ws:
            last_indexed = existing_ws.get("last_indexed_at")
        db.save_workspace(conn, ws_id, root_path, "READY", last_indexed)
    except Exception:
        pass
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass

    active_workspace = {
        "id": ws_id,
        "rootPath": root_path,
        "state": "READY",
        "lastIndexedAt": last_indexed,
        "db_path": db_path,
    }
    active_session_id = str(uuid.uuid4())
    _start_watcher_for_active()

    return get_envelope(
        True,
        "Workspace opened successfully",
        {
            "id": ws_id,
            "rootPath": root_path,
            "state": "READY",
            "lastIndexedAt": last_indexed,
            "sessionId": active_session_id,
        },
    )


@app.get("/workspace/status")
def workspace_status():
    if not active_workspace["id"]:
        return get_envelope(
            True,
            "No workspace open",
            {
                "id": None,
                "rootPath": None,
                "state": active_workspace.get("state", "UNOPENED"),
                "lastIndexedAt": None,
            },
        )

    return get_envelope(
        True,
        "Current workspace status",
        {
            "id": active_workspace["id"],
            "rootPath": active_workspace["rootPath"],
            "state": active_workspace["state"],
            "lastIndexedAt": active_workspace["lastIndexedAt"],
            "sessionId": active_session_id,
        },
    )


@app.post("/workspace/index")
def index_workspace():
    ws_err = ensure_active_workspace()
    if ws_err:
        return get_envelope(
            False,
            "No workspace open to index",
            error=ws_err["error"],
        )

    root_path = active_workspace["rootPath"]
    db_path = active_workspace["db_path"]
    ws_id = active_workspace["id"]

    with _reindex_lock:
        active_workspace["state"] = "INDEXING"
        conn = None
        try:
            symbols = scanner.scan_workspace(root_path)
            discovered = scanner._discover_workspace_files(root_path)
            file_hashes: Dict[str, str] = {}
            for rel_path, abs_file, _ in discovered:
                try:
                    file_hashes[rel_path] = scanner.compute_file_sha256(abs_file)
                except OSError:
                    continue

            conn = db.get_connection(db_path)
            db.save_symbols(conn, ws_id, symbols, root_path, file_hashes=file_hashes)

            last_indexed = datetime.now().isoformat()
            db.save_workspace(conn, ws_id, root_path, "READY", last_indexed)

            active_workspace["state"] = "READY"
            active_workspace["lastIndexedAt"] = last_indexed
            context_engine.clear_cache(ws_id)
            _ensure_watcher_started()

            return get_envelope(
                True,
                "Indexing complete",
                {
                    "symbolCount": len(symbols),
                    "lastIndexedAt": last_indexed,
                },
            )
        except Exception as e:
            active_workspace["state"] = "ERROR"
            return get_envelope(
                False,
                "Indexing failed",
                error={"code": "INDEXING_FAILED", "detail": str(e)},
            )
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass


@app.post("/workspace/close")
def close_workspace():
    global active_workspace, active_session_id
    _stop_active_watcher()
    tool_runtime.clear_previews()
    context_engine.clear_cache()
    active_workspace = {
        "id": None,
        "rootPath": None,
        "state": "CLOSED",
        "lastIndexedAt": None,
        "db_path": None,
    }
    active_session_id = None
    return get_envelope(True, "Workspace closed")


@app.websocket("/chat/stream")
async def websocket_chat_stream(websocket: WebSocket):
    await websocket.accept()
    global active_session_id
    try:
        data = await websocket.receive_json()
        ws_err = ensure_active_workspace()
        if ws_err:
            await websocket.send_json(
                {
                    "type": "error",
                    "success": False,
                    "message": ws_err["message"],
                    "error": ws_err["error"],
                }
            )
            await websocket.close()
            return

        message = str(data.get("message", ""))
        agent_mode = str(data.get("agentMode") or "core")
        session_id = data.get("sessionId") or active_session_id or str(uuid.uuid4())
        active_session_id = session_id

        db_path = active_workspace["db_path"]
        root_path = active_workspace["rootPath"]
        ws_id = active_workspace["id"]

        conn = db.get_connection(db_path)
        try:
            db.create_session(conn, session_id, ws_id, datetime.now().isoformat())
            user_msg_id = str(uuid.uuid4())
            db.save_message(
                conn, user_msg_id, session_id, "user", message, datetime.now().isoformat()
            )
            history_rows = db.get_messages(conn, session_id)
        finally:
            conn.close()

        messages = [{"role": r["role"], "content": r["content"]} for r in history_rows]
        context_bundle = context_engine.assemble_context(
            workspace_id=ws_id,
            db_path=db_path,
            root_path=root_path,
            user_query=message,
            workspace_state=active_workspace.get("state", "READY"),
        )

        full_clean_text = ""
        proposed_changes: List[Dict[str, str]] = []
        async for event in agent.stream_agent_run(
            messages,
            context_bundle,
            root_path=root_path,
            agent_mode=agent_mode,
            db_path=db_path,
            workspace_id=ws_id,
        ):
            ev_type = event.get("type")
            if ev_type == "meta":
                await websocket.send_json(
                    {
                        "type": "meta",
                        "context_meta": event.get("context_meta", {}),
                    }
                )
            elif ev_type == "stage":
                await websocket.send_json(
                    {
                        "type": "stage",
                        "stage": event.get("stage", ""),
                        "detail": event.get("detail", ""),
                    }
                )
            elif ev_type == "token":
                tok = event.get("token", "")
                if tok:
                    full_clean_text += tok
                    await websocket.send_json({"type": "token", "token": tok})
            elif ev_type == "result":
                full_clean_text = event.get("final_response", full_clean_text)
                proposed_changes = event.get("proposed_changes", [])

        preview_ids: List[Dict[str, Any]] = []
        for change in proposed_changes:
            preview = tool_runtime.create_edit_preview(
                root_path,
                change["filePath"],
                change["content"],
                operation=change.get("operation", "replace"),
            )
            if "id" in preview:
                preview_ids.append(preview)

        clean_text = agent.clean_agent_response(full_clean_text)
        conn = db.get_connection(db_path)
        try:
            asst_msg_id = str(uuid.uuid4())
            file_refs = [p["filePath"] for p in preview_ids]
            db.save_message(
                conn,
                asst_msg_id,
                session_id,
                "assistant",
                clean_text,
                datetime.now().isoformat(),
                file_refs,
            )
        finally:
            conn.close()

        if preview_ids:
            await websocket.send_json({"type": "previews", "previews": preview_ids})

        await websocket.close()
    except WebSocketDisconnect:
        pass
    except agent.NemotronAPIError as e:
        try:
            await websocket.send_json(
                {
                    "type": "error",
                    "success": False,
                    "message": "Agent Runtime error",
                    "error": {"code": e.code, "detail": e.detail},
                }
            )
            await websocket.close()
        except Exception:
            pass
    except Exception as e:
        try:
            await websocket.send_json(
                {
                    "type": "error",
                    "success": False,
                    "message": "Agent Runtime error",
                    "error": {
                        "code": "CHAT_STREAM_ERROR",
                        "detail": str(e),
                    },
                }
            )
            await websocket.close()
        except Exception:
            pass


@app.post("/chat/stream")
async def chat_stream(req: ChatRequest):
    global active_session_id
    ws_err = ensure_active_workspace()
    if ws_err:
        return JSONResponse(status_code=400, content=ws_err)

    session_id = req.sessionId or active_session_id or str(uuid.uuid4())
    active_session_id = session_id

    db_path = active_workspace["db_path"]
    root_path = active_workspace["rootPath"]
    ws_id = active_workspace["id"]

    conn = db.get_connection(db_path)
    try:
        db.create_session(conn, session_id, ws_id, datetime.now().isoformat())
        user_msg_id = str(uuid.uuid4())
        db.save_message(
            conn, user_msg_id, session_id, "user", req.message, datetime.now().isoformat()
        )
        history_rows = db.get_messages(conn, session_id)
    finally:
        conn.close()

    messages = [{"role": r["role"], "content": r["content"]} for r in history_rows]
    context_bundle = context_engine.assemble_context(
        workspace_id=ws_id,
        db_path=db_path,
        root_path=root_path,
        user_query=req.message,
        workspace_state=active_workspace.get("state", "READY"),
    )

    async def generate_response():
        full_clean_text = ""
        proposed_changes: List[Dict[str, str]] = []
        try:
            async for event in agent.stream_agent_run(
                messages,
                context_bundle,
                root_path=root_path,
                agent_mode=req.agentMode or "core",
                db_path=db_path,
                workspace_id=ws_id,
            ):
                ev_type = event.get("type")
                if ev_type == "token":
                    tok = event.get("token", "")
                    if tok:
                        full_clean_text += tok
                        yield tok
                elif ev_type == "result":
                    full_clean_text = event.get("final_response", full_clean_text)
                    proposed_changes = event.get("proposed_changes", [])
        except agent.NemotronAPIError as e:
            yield f"\nError [{e.code}]: {e.detail}"
            return
        except Exception as e:
            yield f"\nError [CHAT_STREAM_ERROR]: {e}"
            return

        preview_ids: List[Dict[str, Any]] = []
        for change in proposed_changes:
            preview = tool_runtime.create_edit_preview(
                root_path,
                change["filePath"],
                change["content"],
                operation=change.get("operation", "replace"),
            )
            if "id" in preview:
                preview_ids.append(preview)

        clean_text = agent.clean_agent_response(full_clean_text)
        conn_inner = db.get_connection(db_path)
        try:
            asst_msg_id = str(uuid.uuid4())
            file_refs = [p["filePath"] for p in preview_ids]
            db.save_message(
                conn_inner,
                asst_msg_id,
                session_id,
                "assistant",
                clean_text,
                datetime.now().isoformat(),
                file_refs,
            )
        finally:
            conn_inner.close()

        if preview_ids:
            yield f"\n\n__INTELLEGO_PREVIEW_JSON__:{json.dumps(preview_ids)}"

    return StreamingResponse(generate_response(), media_type="text/plain")


@app.get("/session/history")
def get_session_history(sessionId: Optional[str] = None):
    session_id = sessionId or active_session_id
    if not session_id or not active_workspace["id"]:
        return get_envelope(True, "No session active", {"messages": []})

    db_path = active_workspace["db_path"]
    conn = db.get_connection(db_path)
    try:
        messages = db.get_messages(conn, session_id)
    finally:
        conn.close()

    return get_envelope(True, "Session history retrieved", {"messages": messages})


@app.post("/session/clear")
def clear_session(
    req: Optional[ClearSessionRequest] = Body(default=None),
    sessionId: Optional[str] = None,
):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err

    target_sid = (req.sessionId if req else None) or sessionId or active_session_id
    if not target_sid:
        return get_envelope(
            True,
            "No active session to clear",
            {"sessionId": None, "clearedCount": 0},
        )

    conn = db.get_connection(active_workspace["db_path"])
    try:
        cleared = db.clear_session_messages(conn, target_sid)
    finally:
        conn.close()

    return get_envelope(
        True,
        "Session history cleared",
        {"sessionId": target_sid, "clearedCount": cleared},
    )


@app.get("/memory")
def get_memory(limit: int = 20):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err

    conn = db.get_connection(active_workspace["db_path"])
    try:
        items = db.get_project_memory(conn, active_workspace["id"], limit=limit)
    finally:
        conn.close()

    return get_envelope(
        True,
        "Project memory retrieved",
        {"items": items, "total": len(items)},
    )


@app.post("/memory")
def upsert_memory(req: MemoryUpsertRequest):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err

    conn = db.get_connection(active_workspace["db_path"])
    try:
        item = db.upsert_project_memory(
            conn,
            active_workspace["id"],
            req.key,
            req.category,
            req.value,
        )
    except ValueError as e:
        return get_envelope(
            False,
            str(e),
            error={"code": "INVALID_MEMORY_KEY", "detail": str(e)},
        )
    finally:
        conn.close()

    return get_envelope(True, "Project memory saved", item)


@app.post("/tool/search")
def tool_search(req: ToolSearchRequest):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err

    max_results = req.maxResults if req.maxResults is not None else (req.max_results or 25)
    try:
        results = tool_runtime.search_workspace(
            active_workspace["rootPath"],
            req.query,
            max_results=max_results,
            subpath=req.subpath,
        )
    except ValueError as e:
        return get_envelope(
            False,
            str(e),
            error={"code": "SEARCH_REJECTED", "detail": str(e)},
        )

    return get_envelope(
        True,
        "Workspace search completed",
        {"results": results, "total": len(results)},
    )


@app.post("/edit/preview")
def create_preview(req: EditPreviewRequest):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err

    root_path = active_workspace.get("rootPath")
    if not req.target_file:
        return get_envelope(
            False,
            "filePath is required",
            error={
                "code": "MISSING_FILE_PATH",
                "detail": "Target file path must be specified.",
            },
        )

    preview = tool_runtime.create_edit_preview(
        workspace_root=root_path,
        file_path_rel=req.target_file,
        proposed_content=req.content,
        operation=req.operation or "replace",
        line=req.line,
        anchor=req.anchor,
    )

    if "error" in preview:
        return get_envelope(
            False,
            preview["error"],
            error={"code": "PREVIEW_ERROR", "detail": preview["error"]},
        )

    return get_envelope(True, "Edit preview generated successfully", preview)


@app.post("/edit/apply")
def apply_edit(
    req: Optional[ApplyEditRequest] = None,
    previewId: Optional[str] = Body(None, embed=True),
):
    pid = None
    if req and (req.previewId or req.preview_id):
        pid = req.previewId or req.preview_id
    elif previewId:
        pid = previewId

    if not pid or not pid.strip():
        return get_envelope(
            False,
            "previewId is required",
            error={
                "code": "INVALID_PREVIEW_ID",
                "detail": "A valid preview ID is strictly required before changes can be applied.",
            },
        )

    pending_info = tool_runtime.pending_previews.get(pid.strip())
    preview_rel_path = (
        (pending_info.get("preview_data") or {}).get("filePath")
        if isinstance(pending_info, dict)
        else None
    )
    gov_err = _enforce_workspace_governance("apply", target_path=preview_rel_path)
    if gov_err is not None:
        return gov_err

    result = tool_runtime.apply_edit(pid.strip())
    if result.get("success"):
        _record_workspace_audit(
            "edit_apply",
            preview_rel_path or pid.strip(),
            f"Applied preview {pid.strip()}",
        )
        return get_envelope(
            True, result["message"], {"applied": True, "previewId": pid.strip()}
        )

    err_msg = result.get("error", "Failed to apply edit")
    err_code = "PREVIEW_EXPIRED" if "expired" in err_msg.lower() else "APPLY_REJECTED"
    return get_envelope(
        False, err_msg, error={"code": err_code, "detail": err_msg}
    )


@app.get("/git/status")
def git_status():
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err

    root_path = active_workspace["rootPath"]
    try:
        result = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=root_path,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            return get_envelope(
                True,
                "Not a git repository or git error",
                {"status": "untracked", "changes": []},
            )

        changes = []
        for line in result.stdout.splitlines():
            if len(line) > 3:
                state = line[:2].strip()
                file_path = line[3:].strip().strip('"')
                norm_file = file_path.replace("\\", "/").lstrip("./")
                if norm_file == ".intellego" or norm_file.startswith(".intellego/"):
                    continue
                changes.append({"file": file_path, "state": state})

        return get_envelope(
            True, "Git status retrieved", {"status": "tracked", "changes": changes}
        )
    except Exception as e:
        return get_envelope(
            False,
            "Failed to check git status",
            error={"code": "GIT_STATUS_FAILED", "detail": str(e)},
        )


@app.get("/git/diff")
def git_diff():
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err

    root_path = active_workspace["rootPath"]
    try:
        check_res = subprocess.run(
            ["git", "rev-parse", "--is-inside-work-tree"],
            cwd=root_path,
            capture_output=True,
            text=True,
            check=False,
        )
        if check_res.returncode != 0:
            return get_envelope(
                True,
                "Not a git repository",
                {"diff": "", "files": [], "isGit": False},
            )

        diff_res = subprocess.run(
            ["git", "diff", "HEAD", "--", ":^.intellego"],
            cwd=root_path,
            capture_output=True,
            text=True,
            check=False,
        )
        if diff_res.returncode != 0:
            diff_res = subprocess.run(
                ["git", "diff", "--", ":^.intellego"],
                cwd=root_path,
                capture_output=True,
                text=True,
                check=False,
            )

        diff_text = diff_res.stdout or ""
        files: List[str] = []
        for line in diff_text.splitlines():
            if line.startswith("diff --git a/"):
                parts = line.split(" b/", 1)
                if len(parts) == 2:
                    f = parts[1].strip()
                    norm_f = f.replace("\\", "/").lstrip("./")
                    if norm_f not in files and not norm_f.startswith(".intellego"):
                        files.append(norm_f)

        return get_envelope(
            True,
            "Working tree diff retrieved successfully",
            {"diff": diff_text, "files": files, "isGit": True},
        )
    except Exception as e:
        return get_envelope(
            False,
            "Failed to retrieve git diff",
            error={"code": "GIT_DIFF_FAILED", "detail": str(e)},
        )


def _is_git_repo(real_root: str) -> bool:
    check_res = subprocess.run(
        ["git", "rev-parse", "--is-inside-work-tree"],
        cwd=real_root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return check_res.returncode == 0


@app.get("/git/branches")
def git_branches():
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err

    real_root = os.path.realpath(active_workspace["rootPath"])
    try:
        if not _is_git_repo(real_root):
            return get_envelope(
                True,
                "Not a git repository",
                {"current": None, "branches": [], "detached": False, "isGit": False},
            )

        cur_res = subprocess.run(
            ["git", "branch", "--show-current"],
            cwd=real_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        current_branch = cur_res.stdout.strip() if cur_res.returncode == 0 else ""
        detached = False
        if not current_branch:
            head_res = subprocess.run(
                ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                cwd=real_root,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            head_ref = head_res.stdout.strip() if head_res.returncode == 0 else ""
            if head_ref == "HEAD":
                current_branch = "HEAD"
                detached = True
            elif head_ref:
                current_branch = head_ref

        list_res = subprocess.run(
            ["git", "for-each-ref", "--format=%(refname:short)", "refs/heads"],
            cwd=real_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        branches = (
            [b.strip() for b in list_res.stdout.splitlines() if b.strip()]
            if list_res.returncode == 0
            else []
        )

        return get_envelope(
            True,
            "Git branches retrieved",
            {
                "current": current_branch or None,
                "branches": branches,
                "detached": detached,
                "isGit": True,
            },
        )
    except Exception as e:
        return get_envelope(
            False,
            "Failed to retrieve git branches",
            error={"code": "GIT_BRANCHES_FAILED", "detail": str(e)},
        )


@app.get("/git/log")
def git_log(limit: int = 20):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err

    safe_limit = max(1, min(int(limit), 200))
    real_root = os.path.realpath(active_workspace["rootPath"])
    try:
        if not _is_git_repo(real_root):
            return get_envelope(
                True,
                "Not a git repository",
                {"commits": [], "isGit": False},
            )

        log_res = subprocess.run(
            [
                "git",
                "log",
                f"-n{safe_limit}",
                "--pretty=format:%H%x1f%h%x1f%an%x1f%aI%x1f%s",
            ],
            cwd=real_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if log_res.returncode != 0:
            return get_envelope(
                True,
                "No commits available",
                {"commits": [], "isGit": True},
            )

        commits: List[Dict[str, str]] = []
        for line in log_res.stdout.splitlines():
            if not line:
                continue
            parts = line.split("\x1f", 4)
            if len(parts) == 5:
                commits.append(
                    {
                        "hash": parts[0],
                        "shortHash": parts[1],
                        "author": parts[2],
                        "date": parts[3],
                        "subject": parts[4],
                    }
                )

        return get_envelope(
            True,
            "Git log retrieved",
            {"commits": commits, "isGit": True},
        )
    except Exception as e:
        return get_envelope(
            False,
            "Failed to retrieve git log",
            error={"code": "GIT_LOG_FAILED", "detail": str(e)},
        )


def _parse_git_blame_porcelain(output: str) -> List[Dict[str, Any]]:
    lines: List[Dict[str, Any]] = []
    commit_meta: Dict[str, Dict[str, str]] = {}
    current_sha: Optional[str] = None
    current_line = 0

    for raw in output.splitlines():
        if raw.startswith("\t"):
            if current_sha is not None:
                meta = commit_meta.get(current_sha, {})
                lines.append(
                    {
                        "line": current_line,
                        "hash": current_sha,
                        "shortHash": current_sha[:7],
                        "author": meta.get("author", ""),
                        "date": meta.get("date", ""),
                        "summary": meta.get("summary", ""),
                        "content": raw[1:],
                    }
                )
            continue

        parts = raw.split()
        if (
            len(parts) >= 3
            and len(parts[0]) == 40
            and all(ch in "0123456789abcdefABCDEF" for ch in parts[0])
            and parts[1].isdigit()
            and parts[2].isdigit()
        ):
            current_sha = parts[0]
            current_line = int(parts[2])
            commit_meta.setdefault(current_sha, {})
            continue

        if current_sha is None:
            continue

        meta = commit_meta.setdefault(current_sha, {})
        if raw.startswith("author "):
            meta["author"] = raw[len("author "):]
        elif raw.startswith("author-time "):
            ts_str = raw[len("author-time "):].strip()
            try:
                meta["date"] = datetime.fromtimestamp(
                    int(ts_str), tz=datetime.now().astimezone().tzinfo
                ).astimezone().isoformat()
            except (ValueError, OSError):
                meta["date"] = ts_str
        elif raw.startswith("summary "):
            meta["summary"] = raw[len("summary "):]

    return lines


@app.get("/git/blame")
def git_blame(path: Optional[str] = None):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err

    if not path or not path.strip():
        return JSONResponse(
            status_code=400,
            content=get_envelope(
                False,
                "File path is required",
                error={
                    "code": "MISSING_FILE_PATH",
                    "detail": "Query parameter 'path' is required.",
                },
            ),
        )

    real_root = os.path.realpath(active_workspace["rootPath"])
    try:
        validated_target = tool_runtime.validate_workspace_path(real_root, path)
        real_target = os.path.realpath(validated_target)
        if os.path.normcase(os.path.commonpath([real_root, real_target])) != os.path.normcase(real_root):
            raise ValueError(f"Path traversal detected: '{path}' is outside workspace root.")
    except ValueError as e:
        msg = str(e)
        lower_msg = msg.lower()
        if "traversal" in lower_msg or "outside" in lower_msg or "different drive" in lower_msg:
            return JSONResponse(
                status_code=403,
                content=get_envelope(
                    False,
                    "Path outside workspace root",
                    error={"code": "PATH_TRAVERSAL_DENIED", "detail": msg},
                ),
            )
        return JSONResponse(
            status_code=400,
            content=get_envelope(
                False,
                msg,
                error={"code": "INVALID_FILE_PATH", "detail": msg},
            ),
        )

    rel_path = os.path.relpath(real_target, real_root).replace("\\", "/")
    if not os.path.isfile(real_target):
        return JSONResponse(
            status_code=404,
            content=get_envelope(
                False,
                "File not found",
                error={
                    "code": "FILE_NOT_FOUND",
                    "detail": f"File '{rel_path}' does not exist in workspace.",
                },
            ),
        )

    try:
        if not _is_git_repo(real_root):
            return get_envelope(
                True,
                "Not a git repository",
                {"path": rel_path, "lines": [], "isGit": False},
            )

        blame_res = subprocess.run(
            ["git", "blame", "--porcelain", "--", rel_path],
            cwd=real_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if blame_res.returncode != 0:
            err_detail = (
                blame_res.stderr or blame_res.stdout or "Failed to run git blame."
            ).strip()
            return JSONResponse(
                status_code=400,
                content=get_envelope(
                    False,
                    "Git blame failed",
                    error={"code": "GIT_BLAME_FAILED", "detail": err_detail},
                ),
            )

        lines = _parse_git_blame_porcelain(blame_res.stdout)
        return get_envelope(
            True,
            "Git blame retrieved",
            {"path": rel_path, "lines": lines, "isGit": True},
        )
    except Exception as e:
        return get_envelope(
            False,
            "Failed to retrieve git blame",
            error={"code": "GIT_BLAME_ERROR", "detail": str(e)},
        )


_BRANCH_FORBIDDEN_RE = re.compile(r"[\s~^:?*\[\\`'\";&|<>()!\x00-\x1f\x7f]")
_STASH_REF_RE = re.compile(r"^stash@\{\d+\}$")
_ALLOWED_DOC_TARGETS: Set[str] = {
    "README.md",
    "ARCHITECTURE.md",
    "API_SPEC.md",
    "DIAGRAMS.md",
    "MIGRATION_GUIDE.md",
}


def _require_approval(approved: bool, action: str) -> Optional[JSONResponse]:
    if approved is not True:
        return JSONResponse(
            status_code=400,
            content=get_envelope(
                False,
                f"Explicit user approval is required to {action}",
                error={
                    "code": "APPROVAL_REQUIRED",
                    "detail": f"Pass approved=true after explicit user confirmation to {action}.",
                },
            ),
        )
    return None


def _validate_branch_name(raw_name: str, real_root: str) -> Tuple[Optional[str], Optional[str]]:
    name = (raw_name or "").strip()
    if not name:
        return None, "Branch name cannot be empty."
    if len(name) > 128:
        return None, "Branch name is too long (max 128 characters)."
    if name.startswith("-") or name.startswith("/") or name.endswith("/") or name.endswith("."):
        return None, f"Invalid branch name '{name}'."
    if ".." in name or "@{" in name or "//" in name or name.endswith(".lock"):
        return None, f"Invalid branch name '{name}'."
    if _BRANCH_FORBIDDEN_RE.search(name):
        return None, f"Branch name '{name}' contains forbidden characters."

    chk = subprocess.run(
        ["git", "check-ref-format", "--branch", name],
        cwd=real_root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if chk.returncode != 0:
        return None, (chk.stderr or chk.stdout or f"Invalid git branch name '{name}'.").strip()
    return name, None


@app.post("/git/branch/create")
def git_branch_create(req: GitBranchCreateRequest):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err
    gate_err = _require_approval(req.approved, "create a git branch")
    if gate_err is not None:
        return gate_err
    gov_err = _enforce_workspace_governance("git_mutate", target_path=".git")
    if gov_err is not None:
        return gov_err

    real_root = os.path.realpath(active_workspace["rootPath"])
    try:
        if not _is_git_repo(real_root):
            return JSONResponse(
                status_code=400,
                content=get_envelope(
                    False,
                    "Not a git repository",
                    error={"code": "NOT_A_GIT_REPO", "detail": "Workspace is not a git repository."},
                ),
            )

        branch_name, val_err = _validate_branch_name(req.name, real_root)
        if val_err or not branch_name:
            return JSONResponse(
                status_code=400,
                content=get_envelope(
                    False,
                    "Invalid branch name",
                    error={"code": "INVALID_BRANCH_NAME", "detail": val_err or "Invalid branch name."},
                ),
            )

        res = subprocess.run(
            ["git", "branch", "--", branch_name],
            cwd=real_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if res.returncode != 0:
            err_detail = (res.stderr or res.stdout or "Failed to create branch.").strip()
            return JSONResponse(
                status_code=400,
                content=get_envelope(
                    False,
                    "Git branch create failed",
                    error={"code": "GIT_BRANCH_CREATE_FAILED", "detail": err_detail},
                ),
            )

        return get_envelope(
            True,
            f"Branch '{branch_name}' created",
            {"branch": branch_name, "created": True},
        )
    except Exception as e:
        return get_envelope(
            False,
            "Failed to create git branch",
            error={"code": "GIT_BRANCH_CREATE_ERROR", "detail": str(e)},
        )


@app.post("/git/checkout")
def git_checkout(req: GitCheckoutRequest):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err
    gate_err = _require_approval(req.approved, "checkout a git branch")
    if gate_err is not None:
        return gate_err
    gov_err = _enforce_workspace_governance("git_mutate", target_path=".git")
    if gov_err is not None:
        return gov_err

    real_root = os.path.realpath(active_workspace["rootPath"])
    try:
        if not _is_git_repo(real_root):
            return JSONResponse(
                status_code=400,
                content=get_envelope(
                    False,
                    "Not a git repository",
                    error={"code": "NOT_A_GIT_REPO", "detail": "Workspace is not a git repository."},
                ),
            )

        branch_name, val_err = _validate_branch_name(req.branch, real_root)
        if val_err or not branch_name:
            return JSONResponse(
                status_code=400,
                content=get_envelope(
                    False,
                    "Invalid branch name",
                    error={"code": "INVALID_BRANCH_NAME", "detail": val_err or "Invalid branch name."},
                ),
            )

        exists_res = subprocess.run(
            ["git", "show-ref", "--verify", "--quiet", f"refs/heads/{branch_name}"],
            cwd=real_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if exists_res.returncode != 0:
            return JSONResponse(
                status_code=404,
                content=get_envelope(
                    False,
                    "Branch not found",
                    error={
                        "code": "BRANCH_NOT_FOUND",
                        "detail": f"Local branch '{branch_name}' does not exist.",
                    },
                ),
            )

        res = subprocess.run(
            ["git", "checkout", branch_name],
            cwd=real_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if res.returncode != 0:
            err_detail = (res.stderr or res.stdout or "Failed to checkout branch.").strip()
            return JSONResponse(
                status_code=400,
                content=get_envelope(
                    False,
                    "Git checkout failed",
                    error={"code": "GIT_CHECKOUT_FAILED", "detail": err_detail},
                ),
            )

        return get_envelope(
            True,
            f"Switched to branch '{branch_name}'",
            {"branch": branch_name, "checkedOut": True},
        )
    except Exception as e:
        return get_envelope(
            False,
            "Failed to checkout git branch",
            error={"code": "GIT_CHECKOUT_ERROR", "detail": str(e)},
        )


@app.get("/git/stashes")
def git_stashes():
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err

    real_root = os.path.realpath(active_workspace["rootPath"])
    try:
        if not _is_git_repo(real_root):
            return get_envelope(
                True,
                "Not a git repository",
                {"stashes": [], "isGit": False},
            )

        res = subprocess.run(
            ["git", "stash", "list", "--pretty=format:%gd%x1f%H%x1f%aI%x1f%gs"],
            cwd=real_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if res.returncode != 0:
            return get_envelope(
                True,
                "No stashes available",
                {"stashes": [], "isGit": True},
            )

        stashes: List[Dict[str, str]] = []
        for line in res.stdout.splitlines():
            if not line:
                continue
            parts = line.split("\x1f", 3)
            if len(parts) == 4:
                stashes.append(
                    {
                        "ref": parts[0],
                        "hash": parts[1],
                        "date": parts[2],
                        "message": parts[3],
                    }
                )

        return get_envelope(
            True,
            "Git stashes retrieved",
            {"stashes": stashes, "isGit": True},
        )
    except Exception as e:
        return get_envelope(
            False,
            "Failed to list git stashes",
            error={"code": "GIT_STASH_LIST_FAILED", "detail": str(e)},
        )


@app.post("/git/stash")
def git_stash_push(req: GitStashRequest):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err
    gate_err = _require_approval(req.approved, "stash working tree changes")
    if gate_err is not None:
        return gate_err
    gov_err = _enforce_workspace_governance("git_mutate", target_path=".git")
    if gov_err is not None:
        return gov_err

    real_root = os.path.realpath(active_workspace["rootPath"])
    try:
        if not _is_git_repo(real_root):
            return JSONResponse(
                status_code=400,
                content=get_envelope(
                    False,
                    "Not a git repository",
                    error={"code": "NOT_A_GIT_REPO", "detail": "Workspace is not a git repository."},
                ),
            )

        cmd = ["git", "stash", "push"]
        clean_msg = (req.message or "").strip()
        if clean_msg:
            cmd.extend(["-m", clean_msg])
        cmd.extend(["--", ":^.intellego"])

        res = subprocess.run(
            cmd,
            cwd=real_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if res.returncode != 0:
            err_detail = (res.stderr or res.stdout or "Failed to stash changes.").strip()
            return JSONResponse(
                status_code=400,
                content=get_envelope(
                    False,
                    "Git stash failed",
                    error={"code": "GIT_STASH_FAILED", "detail": err_detail},
                ),
            )

        out = (res.stdout or res.stderr or "").strip()
        if "no local changes to save" in out.lower():
            return JSONResponse(
                status_code=400,
                content=get_envelope(
                    False,
                    "No local changes to stash",
                    error={"code": "NOTHING_TO_STASH", "detail": out},
                ),
            )

        return get_envelope(
            True,
            "Changes stashed successfully",
            {"output": out, "message": clean_msg or None},
        )
    except Exception as e:
        return get_envelope(
            False,
            "Failed to stash changes",
            error={"code": "GIT_STASH_ERROR", "detail": str(e)},
        )


@app.post("/git/stash/pop")
def git_stash_pop(req: GitStashPopRequest):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err
    gate_err = _require_approval(req.approved, "pop a git stash")
    if gate_err is not None:
        return gate_err
    gov_err = _enforce_workspace_governance("git_mutate", target_path=".git")
    if gov_err is not None:
        return gov_err

    real_root = os.path.realpath(active_workspace["rootPath"])
    try:
        if not _is_git_repo(real_root):
            return JSONResponse(
                status_code=400,
                content=get_envelope(
                    False,
                    "Not a git repository",
                    error={"code": "NOT_A_GIT_REPO", "detail": "Workspace is not a git repository."},
                ),
            )

        cmd = ["git", "stash", "pop"]
        clean_ref = (req.ref or "").strip()
        if clean_ref:
            if not _STASH_REF_RE.match(clean_ref):
                return JSONResponse(
                    status_code=400,
                    content=get_envelope(
                        False,
                        "Invalid stash reference",
                        error={
                            "code": "INVALID_STASH_REF",
                            "detail": "Stash reference must match format stash@{N}.",
                        },
                    ),
                )
            cmd.append(clean_ref)

        res = subprocess.run(
            cmd,
            cwd=real_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if res.returncode != 0:
            err_detail = (res.stderr or res.stdout or "Failed to pop stash.").strip()
            return JSONResponse(
                status_code=400,
                content=get_envelope(
                    False,
                    "Git stash pop failed",
                    error={"code": "GIT_STASH_POP_FAILED", "detail": err_detail},
                ),
            )

        return get_envelope(
            True,
            "Stash popped successfully",
            {"ref": clean_ref or "stash@{0}", "output": (res.stdout or "").strip()},
        )
    except Exception as e:
        return get_envelope(
            False,
            "Failed to pop git stash",
            error={"code": "GIT_STASH_POP_ERROR", "detail": str(e)},
        )


def _detect_stack_from_workspace(real_root: str, file_paths: List[str]) -> List[str]:
    ext_labels = {
        ".py": "Python",
        ".js": "JavaScript",
        ".jsx": "React (JSX)",
        ".ts": "TypeScript",
        ".tsx": "React (TSX)",
        ".go": "Go",
        ".rs": "Rust",
        ".java": "Java",
        ".css": "CSS",
        ".html": "HTML",
    }
    detected: List[str] = []
    seen_ext = {os.path.splitext(fp)[1].lower() for fp in file_paths}
    for ext, label in ext_labels.items():
        if ext in seen_ext:
            detected.append(label)

    manifests = (
        ("package.json", "Node.js / npm"),
        ("requirements.txt", "Python pip"),
        ("pyproject.toml", "Python pyproject"),
        ("Cargo.toml", "Cargo"),
        ("go.mod", "Go Modules"),
    )
    lower_files = {fp.lower() for fp in file_paths}
    for fname, label in manifests:
        if any(fp == fname.lower() or fp.endswith(f"/{fname.lower()}") for fp in lower_files):
            detected.append(label)
        elif os.path.isfile(os.path.join(real_root, fname)):
            detected.append(label)

    # Deduplicate preserving order
    return list(dict.fromkeys(detected)) or ["General Repository"]


def _build_generated_doc(
    target: str,
    real_root: str,
    symbols: List[Dict[str, Any]],
    file_hashes: Dict[str, str],
    branch_name: Optional[str],
    recent_commits: List[Dict[str, str]],
) -> str:
    repo_name = os.path.basename(real_root) or "Repository"
    file_paths = sorted(
        {fp.replace("\\", "/") for fp in file_hashes.keys() if fp}
        | {
            (s.get("file_path") or s.get("filePath") or "").replace("\\", "/")
            for s in symbols
            if (s.get("file_path") or s.get("filePath"))
        }
    )
    stack = _detect_stack_from_workspace(real_root, file_paths)

    module_counts: Dict[str, int] = {}
    kind_counts: Dict[str, int] = {}
    for s in symbols:
        fp = (s.get("file_path") or s.get("filePath") or "").replace("\\", "/")
        if s.get("id") == f"{fp}::file":
            continue
        top = fp.split("/", 1)[0] if "/" in fp else "."
        module_counts[top] = module_counts.get(top, 0) + 1
        kind = s.get("kind") or "symbol"
        kind_counts[kind] = kind_counts.get(kind, 0) + 1

    real_sym_total = sum(kind_counts.values())
    top_modules = sorted(module_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:10]
    lines: List[str] = []

    if target == "ARCHITECTURE.md":
        lines.append(f"# {repo_name} — Architecture Summary")
        lines.append("")
        lines.append(f"Generated from the Intellego Semantic Knowledge Graph ({len(file_paths)} files, {real_sym_total} symbols).")
        if branch_name:
            lines.append(f"- Active branch: `{branch_name}`")
        lines.append(f"- Detected stack: {', '.join(stack)}")
        lines.append("")
        lines.append("## Top Modules")
        if top_modules:
            for mod, count in top_modules:
                lines.append(f"- `{mod}` — {count} indexed symbol(s)")
        else:
            lines.append("- No indexed modules detected yet.")
        lines.append("")
        lines.append("## Symbol Breakdown")
        if kind_counts:
            for kind, count in sorted(kind_counts.items(), key=lambda kv: (-kv[1], kv[0])):
                lines.append(f"- `{kind}`: {count}")
        else:
            lines.append("- No symbols indexed.")
        lines.append("")
        lines.append("## Recent Activity")
        if recent_commits:
            for c in recent_commits[:5]:
                lines.append(f"- `{c['shortHash']}` {c['subject']} ({c['author']})")
        else:
            lines.append("- No git commits available.")
    else:
        lines.append(f"# {repo_name}")
        lines.append("")
        lines.append(f"Repository overview generated from the Intellego Semantic Knowledge Graph ({len(file_paths)} indexed files, {real_sym_total} symbols).")
        lines.append("")
        lines.append("## Detected Stack")
        for item in stack:
            lines.append(f"- {item}")
        lines.append("")
        lines.append("## Repository Structure")
        if top_modules:
            for mod, count in top_modules:
                lines.append(f"- `{mod}` ({count} symbols)")
        else:
            for fp in file_paths[:12]:
                lines.append(f"- `{fp}`")
        lines.append("")
        lines.append("## Git Summary")
        lines.append(f"- Branch: `{branch_name or 'untracked'}`")
        if recent_commits:
            lines.append("- Recent commits:")
            for c in recent_commits[:5]:
                lines.append(f"  - `{c['shortHash']}` {c['subject']}")
        else:
            lines.append("- No git commits available.")

    lines.append("")
    return "\n".join(lines)


@app.post("/docs/generate")
def generate_docs_preview(req: DocsGenerateRequest):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err

    target = (req.target or "").strip()
    if target not in _ALLOWED_DOC_TARGETS:
        return JSONResponse(
            status_code=400,
            content=get_envelope(
                False,
                "Invalid documentation target",
                error={
                    "code": "INVALID_DOC_TARGET",
                    "detail": (
                        "target must be one of: "
                        + ", ".join(sorted(_ALLOWED_DOC_TARGETS))
                        + "."
                    ),
                },
            ),
        )

    real_root = os.path.realpath(active_workspace["rootPath"])
    conn = None
    symbols: List[Dict[str, Any]] = []
    file_hashes: Dict[str, str] = {}
    try:
        conn = db.get_connection(active_workspace["db_path"])
        symbols = db.get_symbols(conn, active_workspace["id"])
        file_hashes = db.get_file_hashes(conn, active_workspace["id"])
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass

    branch_name: Optional[str] = None
    recent_commits: List[Dict[str, str]] = []
    try:
        if _is_git_repo(real_root):
            br_res = subprocess.run(
                ["git", "branch", "--show-current"],
                cwd=real_root,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            if br_res.returncode == 0:
                branch_name = br_res.stdout.strip() or None
            log_res = subprocess.run(
                ["git", "log", "-n5", "--pretty=format:%H%x1f%h%x1f%an%x1f%aI%x1f%s"],
                cwd=real_root,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            if log_res.returncode == 0:
                for line in log_res.stdout.splitlines():
                    parts = line.split("\x1f", 4)
                    if len(parts) == 5:
                        recent_commits.append(
                            {
                                "hash": parts[0],
                                "shortHash": parts[1],
                                "author": parts[2],
                                "date": parts[3],
                                "subject": parts[4],
                            }
                        )
    except Exception:
        pass

    if target in ("API_SPEC.md", "DIAGRAMS.md", "MIGRATION_GUIDE.md"):
        doc_content = v2_v3.build_advanced_documentation(
            target, real_root, symbols, file_hashes, branch_name, recent_commits
        )
    else:
        doc_content = _build_generated_doc(
            target, real_root, symbols, file_hashes, branch_name, recent_commits
        )
    target_abs = os.path.join(real_root, target)
    op = "modify" if os.path.isfile(target_abs) else "create"
    preview = tool_runtime.create_edit_preview(
        workspace_root=real_root,
        file_path_rel=target,
        proposed_content=doc_content,
        operation=op,
    )
    if "error" in preview:
        return JSONResponse(
            status_code=400,
            content=get_envelope(
                False,
                preview["error"],
                error={"code": "PREVIEW_ERROR", "detail": preview["error"]},
            ),
        )

    payload = dict(preview)
    payload["previewId"] = preview["id"]
    payload["target"] = target
    return get_envelope(
        True,
        f"Documentation preview generated for {target}",
        payload,
    )


@app.post("/git/commit")
def git_commit(req: CommitRequest):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err
    gov_err = _enforce_workspace_governance("git_mutate", target_path=".git")
    if gov_err is not None:
        return gov_err

    if not req.message or not req.message.strip():
        return get_envelope(
            False,
            "Commit message cannot be empty",
            error={
                "code": "EMPTY_COMMIT_MESSAGE",
                "detail": "A descriptive commit message is required.",
            },
        )

    root_path = active_workspace["rootPath"]
    try:
        add_res = subprocess.run(
            ["git", "add", "-A", "--", ":^.intellego"],
            cwd=root_path,
            capture_output=True,
            text=True,
            check=False,
        )
        if add_res.returncode != 0:
            subprocess.run(["git", "add", "."], cwd=root_path, capture_output=True, check=False)
        subprocess.run(["git", "reset", "HEAD", "--", ".intellego"], cwd=root_path, capture_output=True, check=False)
        if add_res.returncode != 0:
            err_detail = (
                add_res.stderr or add_res.stdout or "Failed to stage changes with git add."
            ).strip()
            err_code = (
                "NOT_A_GIT_REPO"
                if "not a git repository" in err_detail.lower()
                else "GIT_ADD_FAILED"
            )
            return get_envelope(
                False, "Git add failed", error={"code": err_code, "detail": err_detail}
            )

        commit_res = subprocess.run(
            ["git", "commit", "-m", req.message.strip()],
            cwd=root_path,
            capture_output=True,
            text=True,
            check=False,
        )
        if commit_res.returncode != 0:
            err_detail = (
                commit_res.stderr or commit_res.stdout or "Git commit command failed."
            ).strip()
            err_code = (
                "NOTHING_TO_COMMIT"
                if "nothing to commit" in err_detail.lower()
                else "GIT_COMMIT_FAILED"
            )
            err_msg = (
                "Nothing to commit, working tree is clean"
                if err_code == "NOTHING_TO_COMMIT"
                else "Git commit failed"
            )
            return get_envelope(
                False, err_msg, error={"code": err_code, "detail": err_detail}
            )

        _record_workspace_audit(
            "git_commit",
            "HEAD",
            req.message.strip(),
        )
        return get_envelope(
            True,
            "Changes committed successfully",
            {"message": req.message.strip(), "output": commit_res.stdout.strip()},
        )
    except Exception as e:
        return get_envelope(
            False,
            "Failed to commit changes",
            error={"code": "GIT_COMMIT_ERROR", "detail": str(e)},
        )


@app.get("/workspace/symbols")
def get_workspace_symbols(kind: Optional[str] = None, query: Optional[str] = None):
    if not active_workspace.get("id") or not active_workspace.get("db_path"):
        return get_envelope(True, "No workspace open", {"symbols": [], "total": 0})

    db_path = active_workspace["db_path"]
    conn = None
    try:
        conn = db.get_connection(db_path)
        symbols = db.get_symbols(conn, active_workspace["id"], kind=kind, query=query)
        return get_envelope(
            True,
            "Symbols retrieved successfully",
            {"symbols": symbols, "total": len(symbols)},
        )
    except Exception as e:
        return get_envelope(
            False,
            "Failed to retrieve symbols",
            error={"code": "SYMBOLS_QUERY_FAILED", "detail": str(e)},
        )
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


_CODE_EXTS: Set[str] = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs",
    ".java", ".c", ".cpp", ".h", ".hpp", ".go", ".rs",
    ".rb", ".php", ".sh", ".ps1", ".bat", ".sql",
}
_DOC_EXTS: Set[str] = {".md", ".mdx", ".txt", ".rst", ".adoc", ".tex"}
_CONFIG_EXTS: Set[str] = {".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".xml", ".conf", ".env"}
_STYLE_EXTS: Set[str] = {".css", ".scss", ".sass", ".less", ".html", ".htm", ".svg"}


def _classify_file_type(rel_path: str) -> str:
    ext = os.path.splitext(rel_path)[1].lower()
    if ext in _CODE_EXTS:
        return "code"
    if ext in _DOC_EXTS:
        return "doc"
    if ext in _CONFIG_EXTS:
        return "config"
    if ext in _STYLE_EXTS:
        return "style"
    return "other"


def _build_workspace_graph(
    conn,
    workspace_id: str,
    granularity: str = "file",
    include_non_code: bool = True,
) -> Dict[str, Any]:
    symbols = db.get_symbols(conn, workspace_id)
    file_hashes = db.get_file_hashes(conn, workspace_id)
    saved_layout = db.get_graph_layout(conn, workspace_id)

    all_files = sorted(
        {fp.replace("\\", "/") for fp in file_hashes.keys() if fp}
        | {
            (s.get("file_path") or s.get("filePath") or "").replace("\\", "/")
            for s in symbols
            if (s.get("file_path") or s.get("filePath"))
        }
    )
    if not include_non_code:
        all_files = [fp for fp in all_files if _classify_file_type(fp) == "code"]
    allowed_files = set(all_files)

    symbols_by_file: Dict[str, List[Dict[str, Any]]] = {fp: [] for fp in all_files}
    sym_by_id: Dict[str, Dict[str, Any]] = {}
    for s in symbols:
        fp = (s.get("file_path") or s.get("filePath") or "").replace("\\", "/")
        if fp not in allowed_files:
            continue
        symbols_by_file.setdefault(fp, []).append(s)
        if s.get("id"):
            sym_by_id[s["id"]] = s

    # Build referentially intact symbol edges and aggregated cross-file edges
    symbol_edges: List[Dict[str, Any]] = []
    seen_symbol_edges: Set[Tuple[str, str]] = set()
    file_edge_weights: Dict[Tuple[str, str], int] = {}
    file_edge_kinds: Dict[Tuple[str, str], str] = {}

    empty_file_node_ids: Set[str] = {
        f"file::{fp}" for fp in all_files if not symbols_by_file.get(fp)
    }

    for s in sym_by_id.values():
        src_id = s["id"]
        src_file = (s.get("file_path") or s.get("filePath") or "").replace("\\", "/")
        for dep_id in s.get("depends_on") or s.get("dependsOn") or []:
            if dep_id == src_id:
                continue
            target_id = dep_id
            tgt = sym_by_id.get(dep_id)
            if tgt is not None:
                tgt_file = (tgt.get("file_path") or tgt.get("filePath") or "").replace("\\", "/")
                emit_symbol_edge = True
            elif isinstance(dep_id, str) and dep_id.startswith("file::"):
                tgt_file = dep_id[6:].replace("\\", "/")
                if tgt_file not in allowed_files:
                    continue
                target_id = f"file::{tgt_file}"
                emit_symbol_edge = target_id in empty_file_node_ids
            else:
                continue

            if emit_symbol_edge:
                pair = (src_id, target_id)
                if pair not in seen_symbol_edges:
                    seen_symbol_edges.add(pair)
                    edge_kind = "imports" if s.get("kind") == "import" else "depends_on"
                    symbol_edges.append(
                        {
                            "id": f"{src_id}->{target_id}",
                            "source": src_id,
                            "target": target_id,
                            "sourceFile": src_file,
                            "targetFile": tgt_file,
                            "kind": edge_kind,
                        }
                    )
            if src_file != tgt_file:
                fpair = (src_file, tgt_file)
                file_edge_weights[fpair] = file_edge_weights.get(fpair, 0) + 1
                if fpair not in file_edge_kinds:
                    file_edge_kinds[fpair] = (
                        "links" if _classify_file_type(src_file) != "code" else "imports"
                    )

    symbol_edges.sort(key=lambda e: e["id"])

    if granularity == "symbol":
        in_deg: Dict[str, int] = {}
        out_deg: Dict[str, int] = {}
        for e in symbol_edges:
            out_deg[e["source"]] = out_deg.get(e["source"], 0) + 1
            in_deg[e["target"]] = in_deg.get(e["target"], 0) + 1

        nodes: List[Dict[str, Any]] = []
        for sid in sorted(sym_by_id.keys()):
            s = sym_by_id[sid]
            fp = (s.get("file_path") or s.get("filePath") or "").replace("\\", "/")
            pos = saved_layout.get(sid)
            ind = in_deg.get(sid, 0)
            outd = out_deg.get(sid, 0)
            nodes.append(
                {
                    "id": sid,
                    "nodeType": "symbol",
                    "kind": s.get("kind", "symbol"),
                    "fileType": _classify_file_type(fp),
                    "extension": os.path.splitext(fp)[1].lower(),
                    "label": s.get("name", sid),
                    "name": s.get("name", sid),
                    "filePath": fp,
                    "directory": posixpath.dirname(fp) or ".",
                    "parentId": f"file::{fp}",
                    "degree": ind + outd,
                    "inDegree": ind,
                    "outDegree": outd,
                    "x": pos["x"] if pos else None,
                    "y": pos["y"] if pos else None,
                }
            )
        # Ensure empty files without any symbols still appear in symbol view
        for fp in all_files:
            if not symbols_by_file.get(fp):
                nid = f"file::{fp}"
                pos = saved_layout.get(nid)
                ind = in_deg.get(nid, 0)
                outd = out_deg.get(nid, 0)
                nodes.append(
                    {
                        "id": nid,
                        "nodeType": "file",
                        "kind": "file",
                        "fileType": _classify_file_type(fp),
                        "extension": os.path.splitext(fp)[1].lower(),
                        "label": os.path.basename(fp),
                        "name": os.path.basename(fp),
                        "filePath": fp,
                        "directory": posixpath.dirname(fp) or ".",
                        "degree": ind + outd,
                        "inDegree": ind,
                        "outDegree": outd,
                        "x": pos["x"] if pos else None,
                        "y": pos["y"] if pos else None,
                    }
                )
        edges = symbol_edges
    else:
        file_in_deg: Dict[str, int] = {}
        file_out_deg: Dict[str, int] = {}
        edges = []
        for (src_fp, tgt_fp) in sorted(file_edge_weights.keys()):
            file_out_deg[src_fp] = file_out_deg.get(src_fp, 0) + 1
            file_in_deg[tgt_fp] = file_in_deg.get(tgt_fp, 0) + 1
            src_nid = f"file::{src_fp}"
            tgt_nid = f"file::{tgt_fp}"
            edges.append(
                {
                    "id": f"{src_nid}->{tgt_nid}",
                    "source": src_nid,
                    "target": tgt_nid,
                    "kind": file_edge_kinds[(src_fp, tgt_fp)],
                    "weight": file_edge_weights[(src_fp, tgt_fp)],
                }
            )

        nodes = []
        for fp in all_files:
            nid = f"file::{fp}"
            pos = saved_layout.get(nid)
            ind = file_in_deg.get(fp, 0)
            outd = file_out_deg.get(fp, 0)
            child_symbols: List[Dict[str, Any]] = []
            for s in symbols_by_file.get(fp, []):
                if s["id"] == f"{fp}::file":
                    continue
                spos = saved_layout.get(s["id"])
                resolved_deps = [
                    d
                    for d in (s.get("depends_on") or s.get("dependsOn") or [])
                    if d in sym_by_id and d != s["id"]
                ]
                child_symbols.append(
                    {
                        "id": s["id"],
                        "nodeType": "symbol",
                        "kind": s.get("kind", "symbol"),
                        "label": s.get("name", s["id"]),
                        "name": s.get("name", s["id"]),
                        "filePath": fp,
                        "parentId": nid,
                        "dependsOn": resolved_deps,
                        "x": spos["x"] if spos else None,
                        "y": spos["y"] if spos else None,
                    }
                )

            nodes.append(
                {
                    "id": nid,
                    "nodeType": "file",
                    "kind": "file",
                    "fileType": _classify_file_type(fp),
                    "extension": os.path.splitext(fp)[1].lower(),
                    "label": os.path.basename(fp),
                    "name": os.path.basename(fp),
                    "filePath": fp,
                    "directory": posixpath.dirname(fp) or ".",
                    "symbolCount": len(child_symbols),
                    "degree": ind + outd,
                    "inDegree": ind,
                    "outDegree": outd,
                    "x": pos["x"] if pos else None,
                    "y": pos["y"] if pos else None,
                    "symbols": child_symbols,
                }
            )

    real_symbol_count = sum(
        1 for s in sym_by_id.values() if s["id"] != f"{s['file_path']}::file"
    )
    return {
        "workspaceId": workspace_id,
        "granularity": granularity,
        "nodes": nodes,
        "edges": edges,
        "symbolEdges": symbol_edges,
        "stats": {
            "fileCount": len(all_files),
            "symbolCount": real_symbol_count,
            "nodeCount": len(nodes),
            "edgeCount": len(edges),
            "orphanCount": sum(1 for n in nodes if n["degree"] == 0),
            "hasPersistedLayout": any(
                n.get("x") is not None and n.get("y") is not None for n in nodes
            ),
        },
    }


@app.get("/workspace/graph")
def get_workspace_graph(granularity: str = "file", includeNonCode: bool = True):
    clean_gran = (granularity or "file").strip().lower()
    if clean_gran not in ("file", "symbol"):
        return get_envelope(
            False,
            "Invalid granularity parameter",
            error={
                "code": "INVALID_GRANULARITY",
                "detail": "granularity must be 'file' or 'symbol'.",
            },
        )

    if not active_workspace.get("id") or not active_workspace.get("db_path"):
        return get_envelope(
            True,
            "No workspace open",
            {
                "workspaceId": None,
                "granularity": clean_gran,
                "nodes": [],
                "edges": [],
                "symbolEdges": [],
                "stats": {
                    "fileCount": 0,
                    "symbolCount": 0,
                    "nodeCount": 0,
                    "edgeCount": 0,
                    "orphanCount": 0,
                    "hasPersistedLayout": False,
                },
            },
        )

    db_path = active_workspace["db_path"]
    conn = None
    try:
        conn = db.get_connection(db_path)
        graph_data = _build_workspace_graph(
            conn,
            active_workspace["id"],
            granularity=clean_gran,
            include_non_code=includeNonCode,
        )
        return get_envelope(True, "Workspace graph retrieved successfully", graph_data)
    except Exception as e:
        return get_envelope(
            False,
            "Failed to build workspace graph",
            error={"code": "GRAPH_QUERY_FAILED", "detail": str(e)},
        )
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


@app.post("/workspace/graph/layout")
def save_workspace_graph_layout(req: SaveGraphLayoutRequest):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err

    if req.workspaceId and req.workspaceId != active_workspace.get("id"):
        return get_envelope(
            False,
            "Workspace mismatch for graph layout save",
            error={
                "code": "WORKSPACE_MISMATCH",
                "detail": "Layout coordinates belong to a different workspace than the currently active one.",
            },
        )

    payload: List[Dict[str, Any]] = []
    for p in req.positions:
        if not (math.isfinite(p.x) and math.isfinite(p.y)):
            return get_envelope(
                False,
                "Invalid non-finite graph coordinates",
                error={
                    "code": "INVALID_COORDINATES",
                    "detail": f"Node '{p.id}' has non-finite coordinates.",
                },
            )
        payload.append({"id": p.id, "x": p.x, "y": p.y})

    conn = None
    try:
        conn = db.get_connection(active_workspace["db_path"])
        saved_count = db.save_graph_layout(conn, active_workspace["id"], payload)
        return get_envelope(
            True,
            "Graph layout saved successfully",
            {"savedCount": saved_count},
        )
    except ValueError as e:
        return get_envelope(
            False,
            str(e),
            error={"code": "INVALID_COORDINATES", "detail": str(e)},
        )
    except Exception as e:
        return get_envelope(
            False,
            "Failed to save graph layout",
            error={"code": "GRAPH_LAYOUT_SAVE_FAILED", "detail": str(e)},
        )
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def _resolve_port(request: Optional[Request] = None) -> int:
    env_port = os.getenv("ENGINE_PORT")
    if env_port:
        try:
            return int(env_port)
        except ValueError:
            pass
    if request is not None and request.url.port:
        return int(request.url.port)
    return 8000


def _build_safe_config_data(request: Optional[Request] = None) -> Dict[str, Any]:
    active_pid = v2_v3.normalize_provider_id(agent.ACTIVE_PROVIDER)
    providers = v2_v3.get_provider_catalog(
        active_provider=active_pid,
        active_model=agent.MODEL_NAME,
        active_api_base=agent.API_URL,
        nemotron_key=agent.NEMOTRON_API_KEY,
    )
    return {
        "provider": active_pid,
        "modelName": agent.MODEL_NAME,
        "apiBase": agent.API_URL,
        "hasApiKey": bool(agent._get_effective_api_key(active_pid)) or not bool(
            v2_v3.PROVIDER_SPECS[active_pid]["requiresKey"]
        ),
        "providers": providers,
        "host": "127.0.0.1",
        "port": _resolve_port(request),
        "specVersion": SPEC_VERSION,
    }


@app.get("/config")
def get_config(request: Request):
    return get_envelope(True, "Configuration retrieved", _build_safe_config_data(request))


@app.post("/config")
def update_config(req: UpdateConfigRequest, request: Request):
    target_pid = v2_v3.normalize_provider_id(agent.ACTIVE_PROVIDER)
    if req.provider is not None:
        try:
            target_pid = v2_v3.normalize_provider_id(req.provider)
        except ValueError as e:
            return JSONResponse(
                status_code=400,
                content=get_envelope(
                    False,
                    str(e),
                    error={"code": "INVALID_PROVIDER", "detail": str(e)},
                ),
            )
    validated_api_base = None
    if req.apiBase:
        try:
            validated_api_base = v2_v3.validate_outbound_url(
                req.apiBase.strip(), allow_loopback_http=True
            )
        except ValueError as e:
            return JSONResponse(
                status_code=400,
                content=get_envelope(
                    False,
                    str(e),
                    error={"code": "UNSAFE_PROVIDER_URL", "detail": str(e)},
                ),
            )

    if req.provider is not None:
        provider_changed = target_pid != v2_v3.normalize_provider_id(agent.ACTIVE_PROVIDER)
        agent.ACTIVE_PROVIDER = target_pid
        spec = v2_v3.PROVIDER_SPECS[target_pid]
        if provider_changed and not req.modelName:
            agent.MODEL_NAME = spec["defaultModel"]
        if provider_changed and not validated_api_base:
            agent.API_URL = spec["defaultApiBase"]

    if req.modelName:
        agent.MODEL_NAME = req.modelName.strip()
    if validated_api_base:
        agent.API_URL = validated_api_base
    if req.apiKey:
        v2_v3.set_provider_api_key(target_pid, req.apiKey)
        if target_pid == "nemotron":
            agent.NEMOTRON_API_KEY = req.apiKey
            os.environ["NEMOTRON_API_KEY"] = req.apiKey

    _record_workspace_audit(
        "config_update",
        f"provider:{target_pid}",
        f"model={agent.MODEL_NAME}",
    )
    return get_envelope(
        True,
        "Configuration updated successfully",
        _build_safe_config_data(request),
    )


# ============================================================================
# V2 & V3 ENDPOINTS (LOOPBACK-ONLY, PREVIEW-GATED, GOVERNANCE-AWARE)
# ============================================================================

@app.get("/providers")
def list_providers(request: Request):
    cfg = _build_safe_config_data(request)
    return get_envelope(
        True,
        "LLM providers retrieved",
        {"activeProvider": cfg["provider"], "providers": cfg["providers"]},
    )


@app.get("/agents")
def list_agents():
    return get_envelope(
        True,
        "Multi-agent runtime topology retrieved",
        {
            "agents": agent.AGENT_ROLES,
            "supportedModes": ["core", "full", "architect", "debugger", "security_auditor", "tester", "documenter"],
        },
    )


@app.get("/skills")
def list_skills():
    root_path = active_workspace.get("rootPath")
    db_path = active_workspace.get("db_path")
    ws_id = active_workspace.get("id")
    conn = None
    try:
        if db_path and os.path.isfile(db_path):
            conn = db.get_connection(db_path)
        skills = v2_v3.get_all_skills(root_path=root_path, conn=conn, workspace_id=ws_id)
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    return get_envelope(
        True,
        "Skills retrieved",
        {"skills": skills, "total": len(skills)},
    )


@app.get("/plugins")
def get_plugins():
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err
    conn = None
    try:
        conn = db.get_connection(active_workspace["db_path"])
        plugins = v2_v3.discover_workspace_plugins(
            active_workspace["rootPath"], conn=conn, workspace_id=active_workspace["id"]
        )
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    return get_envelope(
        True,
        "Plugins retrieved",
        {"plugins": plugins, "total": len(plugins)},
    )


@app.post("/plugins/register")
def register_plugin(req: PluginRegisterRequest):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err
    gov_err = _enforce_workspace_governance("plugin_manage")
    if gov_err is not None:
        return gov_err

    try:
        norm = v2_v3.validate_and_normalize_plugin(req.manifest)
    except ValueError as e:
        return JSONResponse(
            status_code=400,
            content=get_envelope(
                False,
                str(e),
                error={"code": "INVALID_PLUGIN_MANIFEST", "detail": str(e)},
            ),
        )

    conn = None
    try:
        conn = db.get_connection(active_workspace["db_path"])
        saved = db.upsert_plugin(
            conn,
            active_workspace["id"],
            norm["id"],
            norm["name"],
            norm["version"],
            norm,
            enabled=True,
        )
        db.append_audit_log(
            conn,
            active_workspace["id"],
            "plugin_register",
            norm["id"],
            f"{norm['name']}@{norm['version']}",
        )
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    return get_envelope(True, f"Plugin '{norm['name']}' registered", saved)


@app.delete("/plugins/{plugin_id}")
def remove_plugin(plugin_id: str):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err
    gov_err = _enforce_workspace_governance("plugin_manage")
    if gov_err is not None:
        return gov_err

    clean_id = (plugin_id or "").strip().lower()
    conn = None
    try:
        conn = db.get_connection(active_workspace["db_path"])
        deleted = db.delete_plugin(conn, active_workspace["id"], clean_id)
        if deleted:
            db.append_audit_log(conn, active_workspace["id"], "plugin_delete", clean_id, "Removed plugin")
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    if not deleted:
        return JSONResponse(
            status_code=404,
            content=get_envelope(
                False,
                "Plugin not found",
                error={"code": "PLUGIN_NOT_FOUND", "detail": f"Plugin '{clean_id}' is not registered in SQLite."},
            ),
        )
    return get_envelope(True, f"Plugin '{clean_id}' removed", {"deleted": True, "id": clean_id})


@app.post("/security/scan")
def security_scan(req: Optional[SecurityScanRequest] = Body(default=None)):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err
    subpath = req.subpath if req else None
    max_findings = req.maxFindings if req else 200

    conn = None
    try:
        conn = db.get_connection(active_workspace["db_path"])
        report = v2_v3.scan_workspace_security(
            active_workspace["rootPath"],
            subpath=subpath,
            conn=conn,
            workspace_id=active_workspace["id"],
            max_findings=max_findings,
        )
        db.append_audit_log(
            conn,
            active_workspace["id"],
            "security_scan",
            subpath or ".",
            f"total={report['summary']['total']} critical={report['summary']['critical']}",
        )
    except ValueError as e:
        msg = str(e)
        status = 403 if ("traversal" in msg.lower() or "outside" in msg.lower()) else 400
        code = "PATH_TRAVERSAL_DENIED" if status == 403 else "SECURITY_SCAN_REJECTED"
        return JSONResponse(
            status_code=status,
            content=get_envelope(False, msg, error={"code": code, "detail": msg}),
        )
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    return get_envelope(True, "Security analysis completed", report)


@app.post("/testing/generate")
def testing_generate(req: TestGenerateRequest):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err
    conn = None
    try:
        conn = db.get_connection(active_workspace["db_path"])
        symbols = db.get_symbols(conn, active_workspace["id"])
        result = v2_v3.generate_test_preview(
            active_workspace["rootPath"],
            req.targetFile,
            symbols=symbols,
        )
        db.append_audit_log(
            conn,
            active_workspace["id"],
            "test_generate_preview",
            result["testFile"],
            f"source={result['sourceFile']}",
        )
    except FileNotFoundError as e:
        return JSONResponse(
            status_code=404,
            content=get_envelope(False, str(e), error={"code": "FILE_NOT_FOUND", "detail": str(e)}),
        )
    except ValueError as e:
        msg = str(e)
        status = 403 if ("traversal" in msg.lower() or "outside" in msg.lower()) else 400
        code = "PATH_TRAVERSAL_DENIED" if status == 403 else "TEST_GENERATION_REJECTED"
        return JSONResponse(
            status_code=status,
            content=get_envelope(False, msg, error={"code": code, "detail": msg}),
        )
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    return get_envelope(True, f"Test preview generated for {result['sourceFile']}", result)


@app.post("/testing/run")
def testing_run(req: TestRunRequest):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err
    gate_err = _require_approval(req.approved, "execute workspace test runner")
    if gate_err is not None:
        return gate_err
    gov_err = _enforce_workspace_governance("test_run", target_path=req.target)
    if gov_err is not None:
        return gov_err

    try:
        result = v2_v3.run_workspace_tests(
            active_workspace["rootPath"],
            runner=req.runner,
            target=req.target,
            approved=req.approved,
        )
        _record_workspace_audit(
            "test_run",
            req.target or req.runner,
            f"passed={result['passed']} exit={result['exitCode']}",
        )
    except FileNotFoundError as e:
        return JSONResponse(
            status_code=404,
            content=get_envelope(False, str(e), error={"code": "FILE_NOT_FOUND", "detail": str(e)}),
        )
    except TimeoutError as e:
        return JSONResponse(
            status_code=408,
            content=get_envelope(False, str(e), error={"code": "TEST_TIMEOUT", "detail": str(e)}),
        )
    except ValueError as e:
        msg = str(e)
        status = 403 if ("traversal" in msg.lower() or "outside" in msg.lower()) else 400
        code = "PATH_TRAVERSAL_DENIED" if status == 403 else "TEST_RUN_REJECTED"
        return JSONResponse(
            status_code=status,
            content=get_envelope(False, msg, error={"code": code, "detail": msg}),
        )
    return get_envelope(True, "Workspace test run completed", result)


@app.post("/refactor/preview")
def refactor_preview(req: RefactorPreviewRequest):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err

    conn = None
    try:
        conn = db.get_connection(active_workspace["db_path"])
        symbols = db.get_symbols(conn, active_workspace["id"])
        result = v2_v3.preview_multifile_refactor(
            root_path=active_workspace["rootPath"],
            operation=req.operation,
            symbols=symbols,
            old_name=req.oldName,
            new_name=req.newName,
            source_file=req.sourceFile,
            target_file=req.targetFile,
            symbol_name=req.symbolName,
        )
        db.append_audit_log(
            conn,
            active_workspace["id"],
            "refactor_preview",
            req.operation,
            f"previews={len(result.get('previews', []))}",
        )
    except FileNotFoundError as e:
        return JSONResponse(
            status_code=404,
            content=get_envelope(False, str(e), error={"code": "FILE_NOT_FOUND", "detail": str(e)}),
        )
    except ValueError as e:
        msg = str(e)
        status = 403 if ("traversal" in msg.lower() or "outside" in msg.lower()) else 400
        code = "PATH_TRAVERSAL_DENIED" if status == 403 else "REFACTOR_REJECTED"
        return JSONResponse(
            status_code=status,
            content=get_envelope(False, msg, error={"code": code, "detail": msg}),
        )
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    return get_envelope(True, f"Refactor '{req.operation}' preview generated", result)


@app.post("/project/generate")
def project_generate(req: ProjectGenerateRequest):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err
    try:
        result = v2_v3.generate_project_scaffold_previews(
            root_path=active_workspace["rootPath"],
            template=req.template,
            project_name=req.projectName,
            description=req.description,
        )
        _record_workspace_audit(
            "project_generate_preview",
            req.template,
            f"files={result['fileCount']}",
        )
    except ValueError as e:
        return JSONResponse(
            status_code=400,
            content=get_envelope(False, str(e), error={"code": "SCAFFOLD_REJECTED", "detail": str(e)}),
        )
    return get_envelope(
        True,
        f"Project scaffold preview generated ({result['fileCount']} files)",
        result,
    )


@app.get("/memory/sync/export")
def export_memory_sync(signingSecret: Optional[str] = None):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err
    conn = None
    try:
        conn = db.get_connection(active_workspace["db_path"])
        ws_name = os.path.basename(active_workspace["rootPath"]) or "workspace"
        bundle = v2_v3.export_team_memory_bundle(
            conn,
            active_workspace["id"],
            workspace_name=ws_name,
            signing_secret=signingSecret,
        )
        db.append_audit_log(
            conn,
            active_workspace["id"],
            "memory_sync_export",
            ws_name,
            f"items={bundle['itemCount']}",
        )
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    return get_envelope(True, "Team memory bundle exported", bundle)


@app.post("/memory/sync/import")
def import_memory_sync(req: TeamMemoryImportRequest):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err
    gate_err = _require_approval(req.approved, "import shared team memory bundle")
    if gate_err is not None:
        return gate_err
    gov_err = _enforce_workspace_governance("memory_sync")
    if gov_err is not None:
        return gov_err

    conn = None
    try:
        conn = db.get_connection(active_workspace["db_path"])
        result = v2_v3.import_team_memory_bundle(
            conn,
            active_workspace["id"],
            bundle=req.bundle,
            strategy=req.strategy,
            signing_secret=req.signingSecret,
            approved=req.approved,
        )
        context_engine.clear_cache(active_workspace["id"])
        db.append_audit_log(
            conn,
            active_workspace["id"],
            "memory_sync_import",
            req.strategy,
            f"imported={result['importedCount']} skipped={result['skippedCount']}",
        )
    except ValueError as e:
        return JSONResponse(
            status_code=400,
            content=get_envelope(False, str(e), error={"code": "SYNC_INTEGRITY_ERROR", "detail": str(e)}),
        )
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    return get_envelope(True, "Team memory bundle imported", result)


@app.post("/memory/sync/push")
async def push_memory_sync(req: TeamMemoryRemoteSyncRequest):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err
    gate_err = _require_approval(req.approved, "push team memory bundle to remote endpoint")
    if gate_err is not None:
        return gate_err
    gov_err = _enforce_workspace_governance("memory_sync")
    if gov_err is not None:
        return gov_err

    try:
        clean_url = v2_v3.validate_outbound_url(req.endpointUrl, allow_loopback_http=True)
    except ValueError as e:
        return JSONResponse(
            status_code=400,
            content=get_envelope(False, str(e), error={"code": "UNSAFE_SYNC_URL", "detail": str(e)}),
        )

    conn = db.get_connection(active_workspace["db_path"])
    try:
        ws_name = os.path.basename(active_workspace["rootPath"]) or "workspace"
        bundle = v2_v3.export_team_memory_bundle(
            conn, active_workspace["id"], workspace_name=ws_name, signing_secret=req.signingSecret
        )
    finally:
        conn.close()

    headers = {"Content-Type": "application/json"}
    if req.authToken:
        headers["Authorization"] = f"Bearer {req.authToken.strip()}"

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(clean_url, headers=headers, json=bundle)
        if resp.status_code >= 400:
            return JSONResponse(
                status_code=502,
                content=get_envelope(
                    False,
                    f"Remote sync server returned HTTP {resp.status_code}",
                    error={"code": "REMOTE_SYNC_HTTP_ERROR", "detail": f"HTTP {resp.status_code}"},
                ),
            )
    except Exception as e:
        return JSONResponse(
            status_code=502,
            content=get_envelope(
                False,
                "Failed to reach remote team sync endpoint",
                error={"code": "REMOTE_SYNC_UNREACHABLE", "detail": str(e)},
            ),
        )

    _record_workspace_audit("memory_sync_push", clean_url, f"items={bundle['itemCount']}")
    return get_envelope(
        True,
        "Team memory bundle pushed successfully",
        {"endpointUrl": clean_url, "pushedItems": bundle["itemCount"], "sha256": bundle["sha256"]},
    )


@app.post("/memory/sync/pull")
async def pull_memory_sync(req: TeamMemoryRemoteSyncRequest):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err
    gate_err = _require_approval(req.approved, "pull team memory bundle from remote endpoint")
    if gate_err is not None:
        return gate_err
    gov_err = _enforce_workspace_governance("memory_sync")
    if gov_err is not None:
        return gov_err

    try:
        clean_url = v2_v3.validate_outbound_url(req.endpointUrl, allow_loopback_http=True)
    except ValueError as e:
        return JSONResponse(
            status_code=400,
            content=get_envelope(False, str(e), error={"code": "UNSAFE_SYNC_URL", "detail": str(e)}),
        )

    headers = {"Accept": "application/json"}
    if req.authToken:
        headers["Authorization"] = f"Bearer {req.authToken.strip()}"

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(clean_url, headers=headers)
        if resp.status_code >= 400:
            return JSONResponse(
                status_code=502,
                content=get_envelope(
                    False,
                    f"Remote sync server returned HTTP {resp.status_code}",
                    error={"code": "REMOTE_SYNC_HTTP_ERROR", "detail": f"HTTP {resp.status_code}"},
                ),
            )
        bundle = resp.json()
    except Exception as e:
        return JSONResponse(
            status_code=502,
            content=get_envelope(
                False,
                "Failed to fetch remote team memory bundle",
                error={"code": "REMOTE_SYNC_UNREACHABLE", "detail": str(e)},
            ),
        )

    conn = db.get_connection(active_workspace["db_path"])
    try:
        result = v2_v3.import_team_memory_bundle(
            conn,
            active_workspace["id"],
            bundle=bundle,
            strategy=req.strategy,
            signing_secret=req.signingSecret,
            approved=True,
        )
        context_engine.clear_cache(active_workspace["id"])
        db.append_audit_log(
            conn,
            active_workspace["id"],
            "memory_sync_pull",
            clean_url,
            f"imported={result['importedCount']}",
        )
    except ValueError as e:
        return JSONResponse(
            status_code=400,
            content=get_envelope(False, str(e), error={"code": "SYNC_INTEGRITY_ERROR", "detail": str(e)}),
        )
    finally:
        conn.close()

    return get_envelope(True, "Team memory bundle pulled and merged", result)


@app.get("/governance/policy")
def get_governance():
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err
    conn = db.get_connection(active_workspace["db_path"])
    try:
        policy = db.get_governance_policy(conn, active_workspace["id"])
    finally:
        conn.close()
    return get_envelope(True, "Governance policy retrieved", policy)


@app.post("/governance/policy")
def update_governance(req: GovernancePolicyUpdateRequest):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err
    gov_err = _enforce_workspace_governance("policy_manage")
    if gov_err is not None:
        return gov_err

    clean_role = (req.activeRole or "admin").strip().lower()
    if clean_role not in v2_v3.VALID_ROLES:
        return JSONResponse(
            status_code=400,
            content=get_envelope(
                False,
                f"Invalid role '{req.activeRole}'",
                error={
                    "code": "INVALID_GOVERNANCE_ROLE",
                    "detail": f"Supported roles: {', '.join(v2_v3.VALID_ROLES)}.",
                },
            ),
        )

    conn = db.get_connection(active_workspace["db_path"])
    try:
        saved = db.save_governance_policy(
            conn,
            active_workspace["id"],
            active_role=clean_role,
            active_actor=(req.activeActor or "local-owner").strip()[:80] or "local-owner",
            protected_globs=req.protectedGlobs,
            require_review=req.requireReview,
            sso_issuer=req.ssoIssuer,
            sso_audience=req.ssoAudience,
        )
        db.append_audit_log(
            conn,
            active_workspace["id"],
            "governance_policy_update",
            f"role:{clean_role}",
            f"actor={saved['activeActor']} globs={len(saved['protectedGlobs'])}",
        )
    finally:
        conn.close()
    return get_envelope(True, "Governance policy updated", saved)


@app.get("/governance/audit")
def get_governance_audit(limit: int = 50):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err
    conn = db.get_connection(active_workspace["db_path"])
    try:
        audit_data = db.get_audit_logs(conn, active_workspace["id"], limit=limit)
    finally:
        conn.close()
    return get_envelope(True, "Audit trail retrieved", audit_data)


@app.post("/governance/sso/verify")
def verify_sso(req: SsoVerifyRequest):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err

    secret = (req.secret or os.getenv("SSO_JWT_SECRET") or "").strip()
    conn = db.get_connection(active_workspace["db_path"])
    try:
        current_policy = db.get_governance_policy(conn, active_workspace["id"])
        pinned_iss = current_policy.get("ssoIssuer")
        pinned_aud = current_policy.get("ssoAudience")
        exp_iss = pinned_iss or req.expectedIssuer
        exp_aud = pinned_aud or req.expectedAudience
        verified = v2_v3.verify_sso_jwt(
            token=req.token,
            secret=secret,
            expected_issuer=exp_iss,
            expected_audience=exp_aud,
        )
        if req.activateSeat:
            updated_policy = db.save_governance_policy(
                conn,
                active_workspace["id"],
                active_role=verified["role"],
                active_actor=verified["subject"],
                protected_globs=current_policy.get("protectedGlobs") or [],
                require_review=current_policy.get("requireReview", True),
                sso_issuer=pinned_iss,
                sso_audience=pinned_aud,
            )
            verified["policy"] = updated_policy
        db.append_audit_log(
            conn,
            active_workspace["id"],
            "sso_seat_verified",
            verified["subject"],
            f"role={verified['role']}",
            actor=verified["subject"],
            role=verified["role"],
        )
    except ValueError as e:
        return JSONResponse(
            status_code=401,
            content=get_envelope(
                False,
                str(e),
                error={"code": "SSO_VERIFICATION_FAILED", "detail": str(e)},
            ),
        )
    finally:
        conn.close()
    return get_envelope(True, "Enterprise SSO token verified", verified)


@app.get("/ide/companions")
def ide_companions(request: Request):
    port = _resolve_port(request)
    return get_envelope(
        True,
        "IDE companion bridge metadata retrieved",
        v2_v3.get_ide_companions_metadata("127.0.0.1", port),
    )


@app.post("/ide/context")
def ide_context(req: IdeContextRequest):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err
    conn = db.get_connection(active_workspace["db_path"])
    try:
        symbols = db.get_symbols(conn, active_workspace["id"])
        ctx = v2_v3.query_ide_context(
            active_workspace["rootPath"],
            symbols=symbols,
            file_path=req.filePath,
            symbol_name=req.symbolName,
            line=req.line,
        )
    except ValueError as e:
        msg = str(e)
        status = 403 if ("traversal" in msg.lower() or "outside" in msg.lower()) else 400
        code = "PATH_TRAVERSAL_DENIED" if status == 403 else "IDE_CONTEXT_REJECTED"
        return JSONResponse(
            status_code=status,
            content=get_envelope(False, msg, error={"code": code, "detail": msg}),
        )
    finally:
        conn.close()
    return get_envelope(True, "IDE symbol context retrieved", ctx)


@app.post("/cicd/workflow/preview")
def cicd_workflow_preview():
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err
    real_root = os.path.realpath(active_workspace["rootPath"])
    conn = db.get_connection(active_workspace["db_path"])
    try:
        file_hashes = db.get_file_hashes(conn, active_workspace["id"])
        stack = _detect_stack_from_workspace(real_root, list(file_hashes.keys()))
        result = v2_v3.generate_cicd_workflow_preview(real_root, stack)
        db.append_audit_log(
            conn,
            active_workspace["id"],
            "cicd_workflow_preview",
            result["workflowPath"],
            ",".join(stack),
        )
    except ValueError as e:
        return JSONResponse(
            status_code=400,
            content=get_envelope(False, str(e), error={"code": "CICD_PREVIEW_FAILED", "detail": str(e)}),
        )
    finally:
        conn.close()
    return get_envelope(True, "CI/CD GitHub Actions workflow preview generated", result)


@app.post("/integrations/payload")
def integrations_payload(req: IntegrationPayloadRequest):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err
    findings: List[Dict[str, Any]] = []
    if req.includeSecurityFindings:
        conn = db.get_connection(active_workspace["db_path"])
        try:
            scan = v2_v3.scan_workspace_security(
                active_workspace["rootPath"],
                conn=conn,
                workspace_id=active_workspace["id"],
                max_findings=10,
            )
            findings = scan["findings"]
        finally:
            conn.close()
    try:
        built = v2_v3.build_integration_payload(
            provider=req.provider,
            title=req.title,
            summary=req.summary,
            project_key=req.projectKey,
            severity=req.severity,
            findings=findings,
        )
    except ValueError as e:
        return JSONResponse(
            status_code=400,
            content=get_envelope(False, str(e), error={"code": "INVALID_INTEGRATION_PROVIDER", "detail": str(e)}),
        )
    return get_envelope(True, f"{built['provider'].upper()} integration payload prepared", built)


@app.post("/integrations/dispatch")
async def integrations_dispatch(req: IntegrationDispatchRequest):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err
    gate_err = _require_approval(req.approved, f"dispatch {req.provider} webhook")
    if gate_err is not None:
        return gate_err
    gov_err = _enforce_workspace_governance("webhook_dispatch")
    if gov_err is not None:
        return gov_err

    try:
        clean_url = v2_v3.validate_outbound_url(req.webhookUrl, allow_loopback_http=True)
        built = v2_v3.build_integration_payload(
            provider=req.provider,
            title=req.title,
            summary=req.summary,
            project_key=req.projectKey,
            severity=req.severity,
        )
    except ValueError as e:
        return JSONResponse(
            status_code=400,
            content=get_envelope(False, str(e), error={"code": "WEBHOOK_DISPATCH_REJECTED", "detail": str(e)}),
        )

    headers = {"Content-Type": "application/json"}
    if req.authToken:
        headers["Authorization"] = f"Bearer {req.authToken.strip()}"

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(clean_url, headers=headers, json=built["payload"])
        if resp.status_code >= 400:
            return JSONResponse(
                status_code=502,
                content=get_envelope(
                    False,
                    f"Integration endpoint returned HTTP {resp.status_code}",
                    error={"code": "WEBHOOK_HTTP_ERROR", "detail": f"HTTP {resp.status_code}"},
                ),
            )
    except Exception as e:
        return JSONResponse(
            status_code=502,
            content=get_envelope(
                False,
                "Failed to reach integration webhook endpoint",
                error={"code": "WEBHOOK_UNREACHABLE", "detail": str(e)},
            ),
        )

    _record_workspace_audit("integration_dispatch", built["provider"], clean_url)
    return get_envelope(
        True,
        f"Dispatched payload to {built['provider']}",
        {"provider": built["provider"], "statusCode": resp.status_code},
    )


@app.get("/analytics/dashboard")
def analytics_dashboard():
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err
    conn = db.get_connection(active_workspace["db_path"])
    try:
        dashboard = v2_v3.compute_repository_analytics(
            conn,
            active_workspace["id"],
            active_workspace["rootPath"],
            workspace_state=active_workspace.get("state", "READY"),
        )
    finally:
        conn.close()
    return get_envelope(True, "Repository analytics dashboard computed", dashboard)


@app.get("/collab/state")
def collab_state(targetPath: Optional[str] = None):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err
    ws_id = active_workspace["id"]
    conn = db.get_connection(active_workspace["db_path"])
    try:
        annotations = db.list_collab_annotations(conn, ws_id, target_path=targetPath)
    finally:
        conn.close()
    peers = v2_v3.COLLAB_HUB.get_peers(ws_id)
    return get_envelope(
        True,
        "Collaboration state retrieved",
        {"workspaceId": ws_id, "peers": peers, "annotations": annotations},
    )


@app.post("/collab/annotations")
async def collab_create_annotation(req: CollabAnnotationCreateRequest):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err
    ws_id = active_workspace["id"]
    try:
        tool_runtime.validate_workspace_path(active_workspace["rootPath"], req.targetPath)
    except ValueError as e:
        msg = str(e)
        lower_msg = msg.lower()
        status = 403 if ("traversal" in lower_msg or "outside" in lower_msg or "different drive" in lower_msg) else 400
        code = "PATH_TRAVERSAL_DENIED" if status == 403 else "INVALID_TARGET_PATH"
        return JSONResponse(
            status_code=status,
            content=get_envelope(False, msg, error={"code": code, "detail": msg}),
        )

    conn = db.get_connection(active_workspace["db_path"])
    try:
        ann = db.add_collab_annotation(
            conn,
            ws_id,
            author=req.author,
            target_path=req.targetPath,
            content=req.content,
            line=req.line,
            preview_id=req.previewId,
        )
    except ValueError as e:
        return JSONResponse(
            status_code=400,
            content=get_envelope(False, str(e), error={"code": "INVALID_ANNOTATION", "detail": str(e)}),
        )
    finally:
        conn.close()

    await v2_v3.COLLAB_HUB.broadcast(ws_id, {"type": "annotation_added", "annotation": ann})
    return get_envelope(True, "Collaboration annotation added", ann)


@app.post("/collab/annotations/resolve")
async def collab_resolve_annotation(req: CollabAnnotationResolveRequest):
    ws_err = ensure_active_workspace()
    if ws_err:
        return ws_err
    ws_id = active_workspace["id"]
    conn = db.get_connection(active_workspace["db_path"])
    try:
        ok = db.resolve_collab_annotation(conn, ws_id, req.annotationId, resolved=req.resolved)
    finally:
        conn.close()
    if not ok:
        return JSONResponse(
            status_code=404,
            content=get_envelope(
                False,
                "Annotation not found",
                error={"code": "ANNOTATION_NOT_FOUND", "detail": f"Annotation '{req.annotationId}' not found."},
            ),
        )
    await v2_v3.COLLAB_HUB.broadcast(
        ws_id,
        {"type": "annotation_resolved", "annotationId": req.annotationId, "resolved": req.resolved},
    )
    return get_envelope(
        True,
        "Annotation updated",
        {"annotationId": req.annotationId, "resolved": req.resolved},
    )


@app.websocket("/collab/room")
async def websocket_collab_room(websocket: WebSocket):
    await websocket.accept()
    ws_err = ensure_active_workspace()
    if ws_err:
        await websocket.send_json({"type": "error", "error": ws_err["error"]})
        await websocket.close()
        return

    ws_id = active_workspace["id"]
    peer_id = str(uuid.uuid4())[:8]
    joined = False
    try:
        init_data = await websocket.receive_json()
        display_name = str(init_data.get("displayName") or "Engineer")
        role = str(init_data.get("role") or "developer")
        await v2_v3.COLLAB_HUB.join(ws_id, peer_id, display_name, websocket, role=role)
        joined = True

        while True:
            msg = await websocket.receive_json()
            mtype = msg.get("type")
            if mtype == "cursor":
                await v2_v3.COLLAB_HUB.update_cursor(
                    ws_id,
                    peer_id,
                    active_file=msg.get("activeFile"),
                    cursor_line=msg.get("cursorLine"),
                )
            elif mtype == "ping":
                await websocket.send_json({"type": "pong", "peerId": peer_id})
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        if joined:
            await v2_v3.COLLAB_HUB.leave(ws_id, peer_id)


def hashlib_path(path: str) -> str:
    """Generate a unique deterministic ID for a workspace path."""
    return hashlib.md5(path.lower().encode("utf-8")).hexdigest()


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="127.0.0.1",
        port=int(os.getenv("ENGINE_PORT", "8000")),
    )
