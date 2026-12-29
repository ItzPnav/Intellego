import hashlib
import json
import os
import posixpath
import re
import threading
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

import tree_sitter_javascript
import tree_sitter_python
import tree_sitter_typescript
from tree_sitter import Language, Node, Parser, Query, QueryCursor  # noqa: F401
from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

IGNORED_DIRS: Set[str] = {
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

IGNORED_EXTS: Set[str] = {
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
    ".7z",
    ".rar",
    ".tar",
    ".gz",
    ".docx",
    ".xlsx",
    ".pptx",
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
    ".lock",
}

_PY_LANGUAGE = Language(tree_sitter_python.language())
_JS_LANGUAGE = Language(tree_sitter_javascript.language())
_TS_LANGUAGE = Language(tree_sitter_typescript.language_typescript())
_TSX_LANGUAGE = Language(tree_sitter_typescript.language_tsx())

_PYTHON_BUILTINS: Set[str] = {
    "self",
    "cls",
    "True",
    "False",
    "None",
    "print",
    "len",
    "str",
    "int",
    "float",
    "bool",
    "list",
    "dict",
    "set",
    "tuple",
    "range",
    "enumerate",
    "zip",
    "isinstance",
    "issubclass",
    "hasattr",
    "getattr",
    "setattr",
    "super",
    "Exception",
    "ValueError",
    "TypeError",
    "KeyError",
    "RuntimeError",
    "OSError",
    "FileNotFoundError",
    "Any",
    "Dict",
    "List",
    "Optional",
    "Set",
    "Tuple",
    "Callable",
}

_JS_BUILTINS: Set[str] = {
    "this",
    "super",
    "undefined",
    "null",
    "true",
    "false",
    "console",
    "window",
    "document",
    "Promise",
    "Array",
    "Object",
    "String",
    "Number",
    "Boolean",
    "Map",
    "Set",
    "Error",
    "JSON",
    "Math",
    "Date",
    "RegExp",
    "setTimeout",
    "clearTimeout",
    "setInterval",
    "clearInterval",
    "fetch",
    "require",
    "module",
    "exports",
    "process",
}


def get_relative_path(root_path: str, absolute_path: str) -> str:
    """Get the relative path of a file with forward slashes for cross-platform safety."""
    rel = os.path.relpath(absolute_path, root_path)
    return rel.replace("\\", "/")


def compute_file_sha256(file_path: str) -> str:
    """Compute SHA-256 hex digest of a file."""
    digest = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def is_ignored_relative_path(rel_path: str) -> bool:
    """Return True if any segment or extension of rel_path should be ignored."""
    norm = rel_path.replace("\\", "/").strip("/")
    if not norm or norm == "." or norm.startswith(".."):
        return True
    parts = norm.split("/")
    for part in parts[:-1]:
        if part in IGNORED_DIRS or part.startswith("."):
            return True
    filename = parts[-1]
    if filename.startswith("."):
        return True
    _, ext = os.path.splitext(filename)
    if ext.lower() in IGNORED_EXTS:
        return True
    return False


def _node_text(node: Optional[Node], source: bytes) -> str:
    if node is None:
        return ""
    return source[node.start_byte:node.end_byte].decode("utf-8", errors="ignore")


def _strip_quotes(text: str) -> str:
    if len(text) >= 2 and text[0] in ("'", '"', "`") and text[-1] == text[0]:
        return text[1:-1]
    return text


def _make_symbol(rel_path: str, sym_id: str, kind: str, name: str) -> Dict[str, Any]:
    return {
        "id": sym_id,
        "file_path": rel_path,
        "filePath": rel_path,
        "kind": kind,
        "name": name,
        "depends_on": [],
        "dependsOn": [],
    }


class _FileExtractionResult:
    def __init__(self, rel_path: str):
        self.rel_path = rel_path
        self.symbols: List[Dict[str, Any]] = []
        self._seen_ids: Set[str] = set()
        self.refs_by_symbol: Dict[str, List[str]] = {}
        self.qualified_refs_by_symbol: Dict[str, List[Tuple[str, str]]] = {}
        self.import_aliases: Dict[str, str] = {}
        self.import_bindings: Dict[str, Tuple[str, Optional[str]]] = {}
        self.import_targets: Dict[str, Tuple[str, List[Optional[str]]]] = {}
        self.file_links: List[str] = []
        self.default_export_name: Optional[str] = None

    def add_symbol(self, sym_id: str, kind: str, name: str) -> Dict[str, Any]:
        unique_id = sym_id
        if unique_id in self._seen_ids:
            counter = 2
            while f"{sym_id}#{counter}" in self._seen_ids:
                counter += 1
            unique_id = f"{sym_id}#{counter}"
        self._seen_ids.add(unique_id)
        sym = _make_symbol(self.rel_path, unique_id, kind, name)
        self.symbols.append(sym)
        self.refs_by_symbol.setdefault(unique_id, [])
        self.qualified_refs_by_symbol.setdefault(unique_id, [])
        return sym

    def add_ref(self, scope_id: Optional[str], name: str) -> None:
        if not scope_id or not name:
            return
        refs = self.refs_by_symbol.setdefault(scope_id, [])
        if name not in refs:
            refs.append(name)

    def add_qualified_ref(self, scope_id: Optional[str], obj_name: str, attr_name: str) -> None:
        if not scope_id or not obj_name or not attr_name:
            return
        qrefs = self.qualified_refs_by_symbol.setdefault(scope_id, [])
        pair = (obj_name, attr_name)
        if pair not in qrefs:
            qrefs.append(pair)

    def add_file_link(self, target_spec: str) -> None:
        clean = (target_spec or "").strip()
        if clean and clean not in self.file_links:
            self.file_links.append(clean)


def _collect_python_refs(
    node: Node,
    source: bytes,
    res: _FileExtractionResult,
    scope_id: str,
) -> None:
    """Collect call and identifier references inside a Python CST subtree."""
    ntype = node.type
    if ntype in ("class_definition", "function_definition", "decorated_definition"):
        return
    if ntype == "call":
        fn_node = node.child_by_field_name("function")
        if fn_node is not None:
            if fn_node.type == "identifier":
                name = _node_text(fn_node, source)
                if name and name not in _PYTHON_BUILTINS:
                    res.add_ref(scope_id, name)
            elif fn_node.type == "attribute":
                obj_node = fn_node.child_by_field_name("object")
                attr_node = fn_node.child_by_field_name("attribute")
                obj_name = _node_text(obj_node, source)
                attr_name = _node_text(attr_node, source)
                if obj_name and "." not in obj_name:
                    if obj_name in ("self", "cls"):
                        if attr_name and attr_name not in _PYTHON_BUILTINS:
                            res.add_ref(scope_id, attr_name)
                    elif obj_name not in _PYTHON_BUILTINS:
                        res.add_ref(scope_id, obj_name)
                        if attr_name and attr_name not in _PYTHON_BUILTINS:
                            res.add_qualified_ref(scope_id, obj_name, attr_name)
                elif obj_node is not None:
                    _collect_python_refs(obj_node, source, res, scope_id)
        args_node = node.child_by_field_name("arguments")
        if args_node is not None:
            _collect_python_refs(args_node, source, res, scope_id)
        return
    if ntype == "attribute":
        obj_node = node.child_by_field_name("object")
        attr_node = node.child_by_field_name("attribute")
        obj_name = _node_text(obj_node, source)
        attr_name = _node_text(attr_node, source)
        if obj_name and "." not in obj_name:
            if obj_name in ("self", "cls"):
                if attr_name and attr_name not in _PYTHON_BUILTINS:
                    res.add_ref(scope_id, attr_name)
            elif obj_name not in _PYTHON_BUILTINS:
                res.add_ref(scope_id, obj_name)
                if attr_name and attr_name not in _PYTHON_BUILTINS:
                    res.add_qualified_ref(scope_id, obj_name, attr_name)
        elif obj_node is not None:
            _collect_python_refs(obj_node, source, res, scope_id)
        return
    if ntype == "identifier":
        name = _node_text(node, source)
        if name and name not in _PYTHON_BUILTINS:
            res.add_ref(scope_id, name)
        return

    for child in node.children:
        _collect_python_refs(child, source, res, scope_id)


def _extract_python_cst(
    root_node: Node,
    source: bytes,
    rel_path: str,
) -> _FileExtractionResult:
    res = _FileExtractionResult(rel_path)
    seen_import_ids: Set[str] = set()

    def add_import(mod_spec: str, imported_item: Optional[str], local_alias: Optional[str]) -> None:
        display_name = (
            f"{mod_spec}{imported_item}"
            if mod_spec.endswith(".") and imported_item
            else (f"{mod_spec}.{imported_item}" if mod_spec and imported_item else (imported_item or mod_spec))
        )
        sym_id = f"{rel_path}::import::{display_name}"
        if sym_id not in seen_import_ids:
            seen_import_ids.add(sym_id)
            res.add_symbol(sym_id, "import", display_name)
            res.import_targets[sym_id] = (mod_spec, [imported_item] if imported_item else [])
        else:
            _, items = res.import_targets[sym_id]
            if imported_item and imported_item not in items:
                items.append(imported_item)
        if local_alias:
            res.import_aliases[local_alias] = imported_item or mod_spec.split(".")[-1]
            res.import_bindings[local_alias] = (mod_spec, imported_item)

    def walk(node: Node, in_function: bool = False, extra_refs: Optional[List[str]] = None) -> None:
        ntype = node.type

        if ntype == "decorated_definition":
            dec_refs: List[str] = []
            inner: Optional[Node] = None
            for child in node.children:
                if child.type == "decorator":
                    tmp = _FileExtractionResult(rel_path)
                    _collect_python_refs(child, source, tmp, "__dec__")
                    dec_refs.extend(tmp.refs_by_symbol.get("__dec__", []))
                elif child.type in ("class_definition", "function_definition"):
                    inner = child
            if inner is not None:
                walk(inner, in_function=in_function, extra_refs=dec_refs)
            return

        if ntype == "class_definition":
            name_node = node.child_by_field_name("name")
            name = _node_text(name_node, source)
            if name:
                sym_id = res.add_symbol(f"{rel_path}::{name}", "class", name)["id"]
                for r in (extra_refs or []):
                    res.add_ref(sym_id, r)
                supers = node.child_by_field_name("superclasses")
                if supers is not None:
                    _collect_python_refs(supers, source, res, sym_id)
                body = node.child_by_field_name("body")
                if body is not None:
                    walk(body, in_function=False)
            return

        if ntype == "function_definition":
            name_node = node.child_by_field_name("name")
            name = _node_text(name_node, source)
            if name:
                sym_id = res.add_symbol(f"{rel_path}::{name}", "function", name)["id"]
                for r in (extra_refs or []):
                    res.add_ref(sym_id, r)
                params = node.child_by_field_name("parameters")
                if params is not None:
                    for pchild in params.children:
                        type_node = pchild.child_by_field_name("type")
                        if type_node is not None:
                            _collect_python_refs(type_node, source, res, sym_id)
                ret_type = node.child_by_field_name("return_type")
                if ret_type is not None:
                    _collect_python_refs(ret_type, source, res, sym_id)
                body = node.child_by_field_name("body")
                if body is not None:
                    _collect_python_refs(body, source, res, sym_id)
                    walk(body, in_function=True)
            return

        if ntype == "import_statement":
            for child in node.children:
                if child.type == "dotted_name":
                    mod = _node_text(child, source)
                    add_import(mod, None, mod.split(".")[0])
                elif child.type == "aliased_import":
                    mod_node = child.child_by_field_name("name")
                    alias_node = child.child_by_field_name("alias")
                    mod = _node_text(mod_node, source)
                    alias = _node_text(alias_node, source)
                    add_import(mod, None, alias or mod.split(".")[0])
            return

        if ntype == "import_from_statement":
            mod_node = node.child_by_field_name("module_name")
            mod_spec = _node_text(mod_node, source)
            after_import = False
            for child in node.children:
                if child == mod_node:
                    continue
                if not child.is_named and _node_text(child, source) == "import":
                    after_import = True
                    continue
                if not after_import:
                    continue
                if child.type == "dotted_name":
                    item = _node_text(child, source)
                    add_import(mod_spec, item, item)
                elif child.type == "aliased_import":
                    item_node = child.child_by_field_name("name")
                    alias_node = child.child_by_field_name("alias")
                    item = _node_text(item_node, source)
                    alias = _node_text(alias_node, source)
                    add_import(mod_spec, item, alias or item)
                elif child.type == "wildcard_import":
                    add_import(mod_spec, "*", None)
            return

        if not in_function and ntype in ("assignment", "augmented_assignment"):
            left = node.child_by_field_name("left")
            right = node.child_by_field_name("right")
            if left is not None and left.type == "identifier":
                vname = _node_text(left, source)
                if vname == "__all__" and right is not None:
                    for item_child in right.children:
                        if item_child.type == "string":
                            exp_name = _strip_quotes(_node_text(item_child, source))
                            if exp_name:
                                exp_id = f"{rel_path}::export::{exp_name}"
                                res.add_symbol(exp_id, "export", exp_name)
                                res.add_ref(exp_id, exp_name)
                elif vname and vname != "_":
                    sym_id = f"{rel_path}::{vname}"
                    res.add_symbol(sym_id, "variable", vname)
                    type_node = node.child_by_field_name("type")
                    if type_node is not None:
                        _collect_python_refs(type_node, source, res, sym_id)
                    if right is not None:
                        _collect_python_refs(right, source, res, sym_id)
            return

        for child in node.children:
            walk(child, in_function=in_function)

    walk(root_node, in_function=False)
    return res


def _collect_jsts_refs(
    node: Node,
    source: bytes,
    res: _FileExtractionResult,
    scope_id: str,
) -> None:
    """Collect call, JSX component, type, and identifier references inside JS/TS CST."""
    ntype = node.type
    if ntype in (
        "class_declaration",
        "abstract_class_declaration",
        "function_declaration",
        "generator_function_declaration",
        "method_definition",
        "interface_declaration",
        "type_alias_declaration",
        "enum_declaration",
    ):
        return

    if ntype == "call_expression":
        fn_node = node.child_by_field_name("function")
        if fn_node is not None:
            if fn_node.type == "identifier":
                name = _node_text(fn_node, source)
                if name and name not in _JS_BUILTINS:
                    res.add_ref(scope_id, name)
            elif fn_node.type == "member_expression":
                obj_node = fn_node.child_by_field_name("object")
                prop_node = fn_node.child_by_field_name("property")
                obj_name = _node_text(obj_node, source)
                prop_name = _node_text(prop_node, source)
                if obj_name and "." not in obj_name:
                    if obj_name == "this":
                        if prop_name and prop_name not in _JS_BUILTINS:
                            res.add_ref(scope_id, prop_name)
                    elif obj_name not in _JS_BUILTINS:
                        res.add_ref(scope_id, obj_name)
                        if prop_name and prop_name not in _JS_BUILTINS:
                            res.add_qualified_ref(scope_id, obj_name, prop_name)
                elif obj_node is not None:
                    _collect_jsts_refs(obj_node, source, res, scope_id)
        args = node.child_by_field_name("arguments")
        if args is not None:
            _collect_jsts_refs(args, source, res, scope_id)
        return

    if ntype == "new_expression":
        ctor = node.child_by_field_name("constructor")
        if ctor is not None:
            _collect_jsts_refs(ctor, source, res, scope_id)
        args = node.child_by_field_name("arguments")
        if args is not None:
            _collect_jsts_refs(args, source, res, scope_id)
        return

    if ntype in ("jsx_self_closing_element", "jsx_opening_element"):
        tag = node.child_by_field_name("name")
        if tag is not None:
            tag_name = _node_text(tag, source)
            if tag_name and tag_name[0].isupper():
                parts = tag_name.split(".")
                res.add_ref(scope_id, parts[0])
                if len(parts) > 1:
                    res.add_qualified_ref(scope_id, parts[0], parts[-1])
        for child in node.children:
            if child != tag:
                _collect_jsts_refs(child, source, res, scope_id)
        return

    if ntype == "member_expression":
        obj_node = node.child_by_field_name("object")
        prop_node = node.child_by_field_name("property")
        obj_name = _node_text(obj_node, source)
        prop_name = _node_text(prop_node, source)
        if obj_name and "." not in obj_name:
            if obj_name == "this":
                if prop_name and prop_name not in _JS_BUILTINS:
                    res.add_ref(scope_id, prop_name)
            elif obj_name not in _JS_BUILTINS:
                res.add_ref(scope_id, obj_name)
                if prop_name and prop_name not in _JS_BUILTINS:
                    res.add_qualified_ref(scope_id, obj_name, prop_name)
        elif obj_node is not None:
            _collect_jsts_refs(obj_node, source, res, scope_id)
        return

    if ntype in ("identifier", "type_identifier", "shorthand_property_identifier"):
        name = _node_text(node, source)
        if name and name not in _JS_BUILTINS:
            res.add_ref(scope_id, name)
        return

    if ntype in ("pair", "property_signature"):
        val_node = node.child_by_field_name("value") or node.child_by_field_name("type")
        if val_node is not None:
            _collect_jsts_refs(val_node, source, res, scope_id)
        return

    for child in node.children:
        _collect_jsts_refs(child, source, res, scope_id)


def _extract_jsts_cst(
    root_node: Node,
    source: bytes,
    rel_path: str,
) -> _FileExtractionResult:
    res = _FileExtractionResult(rel_path)
    seen_import_ids: Set[str] = set()
    seen_export_ids: Set[str] = set()

    def add_import(mod_spec: str, imported_item: Optional[str], local_alias: Optional[str]) -> None:
        if not mod_spec:
            return
        sym_id = f"{rel_path}::import::{mod_spec}"
        if sym_id not in seen_import_ids:
            seen_import_ids.add(sym_id)
            res.add_symbol(sym_id, "import", mod_spec)
            res.import_targets[sym_id] = (mod_spec, [imported_item] if imported_item else [])
        else:
            _, items = res.import_targets[sym_id]
            if imported_item and imported_item not in items:
                items.append(imported_item)
        if local_alias:
            res.import_aliases[local_alias] = imported_item or local_alias
            res.import_bindings[local_alias] = (mod_spec, imported_item)

    def add_export(export_name: str, ref_target: Optional[str] = None) -> None:
        if not export_name:
            return
        exp_id = f"{rel_path}::export::{export_name}"
        if exp_id not in seen_export_ids:
            seen_export_ids.add(exp_id)
            res.add_symbol(exp_id, "export", export_name)
        if ref_target:
            res.add_ref(exp_id, ref_target)

    def extract_require_spec(val_node: Optional[Node]) -> Optional[str]:
        if val_node is None or val_node.type != "call_expression":
            return None
        fn = val_node.child_by_field_name("function")
        if fn is None or _node_text(fn, source) != "require":
            return None
        args = val_node.child_by_field_name("arguments")
        if args is None:
            return None
        for c in args.children:
            if c.type == "string":
                return _strip_quotes(_node_text(c, source))
        return None

    def walk(
        node: Node,
        in_function: bool = False,
        exported: bool = False,
        default_exported: bool = False,
    ) -> None:
        ntype = node.type

        if ntype == "export_statement":
            src_node = node.child_by_field_name("source")
            reexport_mod = _strip_quotes(_node_text(src_node, source)) if src_node else None
            if reexport_mod:
                add_import(reexport_mod, None, None)

            has_default = any(not c.is_named and _node_text(c, source) == "default" for c in node.children)

            decl_node = node.child_by_field_name("declaration")
            if decl_node is not None:
                walk(decl_node, in_function=in_function, exported=True, default_exported=has_default)
                return

            handled_child = False
            for child in node.children:
                if child.type in (
                    "class_declaration",
                    "abstract_class_declaration",
                    "function_declaration",
                    "generator_function_declaration",
                    "lexical_declaration",
                    "variable_declaration",
                    "interface_declaration",
                    "type_alias_declaration",
                    "enum_declaration",
                ):
                    walk(child, in_function=in_function, exported=True, default_exported=has_default)
                    handled_child = True
                elif child.type == "export_clause":
                    for spec in child.children:
                        if spec.type == "export_specifier":
                            orig = _node_text(spec.child_by_field_name("name"), source)
                            alias = _node_text(spec.child_by_field_name("alias"), source)
                            add_export(alias or orig, orig)
                    handled_child = True

            if has_default and not handled_child:
                val = node.child_by_field_name("value")
                if val is not None and val.type == "identifier":
                    ident = _node_text(val, source)
                    res.default_export_name = ident
                    add_export(ident, ident)
                else:
                    for child in node.children:
                        if child.is_named and child.type == "identifier":
                            ident = _node_text(child, source)
                            res.default_export_name = ident
                            add_export(ident, ident)
                            handled_child = True
                            break
                    if not handled_child:
                        res.default_export_name = "default"
                        add_export("default", None)
            return

        if ntype in ("class_declaration", "abstract_class_declaration"):
            name_node = node.child_by_field_name("name")
            name = _node_text(name_node, source)
            if name:
                sym_id = res.add_symbol(f"{rel_path}::{name}", "class", name)["id"]
                if exported:
                    add_export(name, name)
                if default_exported:
                    res.default_export_name = name
                for child in node.children:
                    if child.type in ("class_heritage", "extends_clause", "implements_clause"):
                        _collect_jsts_refs(child, source, res, sym_id)
                body = node.child_by_field_name("body")
                if body is not None:
                    walk(body, in_function=False, exported=False)
            return

        if ntype in ("function_declaration", "generator_function_declaration"):
            name_node = node.child_by_field_name("name")
            name = _node_text(name_node, source)
            if name:
                sym_id = res.add_symbol(f"{rel_path}::{name}", "function", name)["id"]
                if exported:
                    add_export(name, name)
                if default_exported:
                    res.default_export_name = name
                params = node.child_by_field_name("parameters")
                if params is not None:
                    _collect_jsts_refs(params, source, res, sym_id)
                ret = node.child_by_field_name("return_type")
                if ret is not None:
                    _collect_jsts_refs(ret, source, res, sym_id)
                body = node.child_by_field_name("body")
                if body is not None:
                    _collect_jsts_refs(body, source, res, sym_id)
                    walk(body, in_function=True, exported=False)
            return

        if ntype == "method_definition":
            name_node = node.child_by_field_name("name")
            name = _node_text(name_node, source)
            if name:
                sym_id = res.add_symbol(f"{rel_path}::{name}", "function", name)["id"]
                params = node.child_by_field_name("parameters")
                if params is not None:
                    _collect_jsts_refs(params, source, res, sym_id)
                ret = node.child_by_field_name("return_type")
                if ret is not None:
                    _collect_jsts_refs(ret, source, res, sym_id)
                body = node.child_by_field_name("body")
                if body is not None:
                    _collect_jsts_refs(body, source, res, sym_id)
                    walk(body, in_function=True, exported=False)
            return

        if ntype in ("interface_declaration", "enum_declaration"):
            name_node = node.child_by_field_name("name")
            name = _node_text(name_node, source)
            if name:
                sym_id = res.add_symbol(f"{rel_path}::{name}", "class", name)["id"]
                if exported:
                    add_export(name, name)
                if default_exported:
                    res.default_export_name = name
                body = node.child_by_field_name("body")
                if body is not None:
                    _collect_jsts_refs(body, source, res, sym_id)
            return

        if ntype == "type_alias_declaration":
            name_node = node.child_by_field_name("name")
            name = _node_text(name_node, source)
            if name:
                sym_id = res.add_symbol(f"{rel_path}::{name}", "variable", name)["id"]
                if exported:
                    add_export(name, name)
                val = node.child_by_field_name("value")
                if val is not None:
                    _collect_jsts_refs(val, source, res, sym_id)
            return

        if not in_function and ntype in ("lexical_declaration", "variable_declaration"):
            for child in node.children:
                if child.type != "variable_declarator":
                    continue
                name_node = child.child_by_field_name("name")
                val_node = child.child_by_field_name("value")
                type_node = child.child_by_field_name("type")
                req_spec = extract_require_spec(val_node)

                if name_node is not None and name_node.type == "identifier":
                    vname = _node_text(name_node, source)
                    if req_spec:
                        add_import(req_spec, None, vname)
                    if val_node is not None and val_node.type in (
                        "arrow_function",
                        "function_expression",
                        "function",
                        "generator_function",
                    ):
                        sym_id = res.add_symbol(f"{rel_path}::{vname}", "function", vname)["id"]
                        if exported:
                            add_export(vname, vname)
                        if default_exported:
                            res.default_export_name = vname
                        _collect_jsts_refs(val_node, source, res, sym_id)
                        body = val_node.child_by_field_name("body")
                        if body is not None:
                            walk(body, in_function=True, exported=False)
                    elif vname:
                        sym_id = res.add_symbol(f"{rel_path}::{vname}", "variable", vname)["id"]
                        if exported:
                            add_export(vname, vname)
                        if default_exported:
                            res.default_export_name = vname
                        if type_node is not None:
                            _collect_jsts_refs(type_node, source, res, sym_id)
                        if val_node is not None:
                            _collect_jsts_refs(val_node, source, res, sym_id)
                elif name_node is not None and name_node.type in ("object_pattern", "array_pattern"):
                    for sub in name_node.children:
                        if sub.type in ("identifier", "shorthand_property_identifier_pattern"):
                            bname = _node_text(sub, source)
                            if req_spec:
                                add_import(req_spec, bname, bname)
                            else:
                                sym_id = res.add_symbol(f"{rel_path}::{bname}", "variable", bname)["id"]
                                if exported:
                                    add_export(bname, bname)
            return

        if ntype == "import_statement":
            src_node = node.child_by_field_name("source")
            mod_spec = _strip_quotes(_node_text(src_node, source))
            imported_items: List[Tuple[Optional[str], Optional[str]]] = []

            def collect_import_clause(cnode: Node) -> None:
                if cnode.type == "identifier":
                    ident = _node_text(cnode, source)
                    imported_items.append(("__default__", ident))
                elif cnode.type == "import_specifier":
                    orig = _node_text(cnode.child_by_field_name("name"), source)
                    alias = _node_text(cnode.child_by_field_name("alias"), source)
                    imported_items.append((orig, alias or orig))
                elif cnode.type == "namespace_import":
                    for nc in cnode.children:
                        if nc.type == "identifier":
                            ident = _node_text(nc, source)
                            imported_items.append((None, ident))
                else:
                    for nc in cnode.children:
                        collect_import_clause(nc)

            for child in node.children:
                if child.type == "import_clause":
                    collect_import_clause(child)

            if imported_items:
                for orig, alias in imported_items:
                    add_import(mod_spec, orig, alias)
            else:
                add_import(mod_spec, None, None)
            return

        if not in_function and ntype == "assignment_expression":
            left = node.child_by_field_name("left")
            right = node.child_by_field_name("right")
            left_text = _node_text(left, source)
            if left_text == "module.exports" and right is not None:
                if right.type == "identifier":
                    ident = _node_text(right, source)
                    add_export(ident, ident)
                elif right.type == "object":
                    for oc in right.children:
                        if oc.type == "shorthand_property_identifier":
                            ident = _node_text(oc, source)
                            add_export(ident, ident)
                        elif oc.type == "pair":
                            key_n = oc.child_by_field_name("key")
                            val_n = oc.child_by_field_name("value")
                            kname = _node_text(key_n, source)
                            vname = _node_text(val_n, source) if val_n and val_n.type == "identifier" else None
                            add_export(kname, vname)
                return
            if left_text.startswith("exports."):
                exp_name = left_text.split(".", 1)[1]
                vname = _node_text(right, source) if right and right.type == "identifier" else None
                add_export(exp_name, vname)
                return

        for child in node.children:
            walk(child, in_function=in_function, exported=False)

    walk(root_node, in_function=False, exported=False)
    return res


_MD_LINK_RE = re.compile(r"(?<!!)\[[^\]]+\]\(([^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\)")
_WIKI_LINK_RE = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]*)?\]\]")
_CSS_IMPORT_RE = re.compile(r"""@import\s+(?:url\(\s*)?["']([^"']+)["']""")
_HTML_REF_RE = re.compile(r"""(?:src|href)\s*=\s*["']([^"']+)["']""", re.IGNORECASE)


def _extract_non_code_links(source: bytes, rel_path: str, ext: str, res: _FileExtractionResult) -> None:
    """Extract explicit path-scoped file references from Markdown, CSS, HTML, and package.json."""
    try:
        text = source.decode("utf-8", errors="ignore")
    except Exception:
        return

    if ext in (".md", ".mdx"):
        for match in _MD_LINK_RE.finditer(text):
            target = match.group(1).strip().strip("<>")
            if target and not target.startswith(("#", "http://", "https://", "mailto:", "data:")):
                res.add_file_link(target)
        for match in _WIKI_LINK_RE.finditer(text):
            target = match.group(1).strip()
            if target:
                res.add_file_link(target)
    elif ext in (".css", ".scss", ".sass", ".less"):
        for match in _CSS_IMPORT_RE.finditer(text):
            target = match.group(1).strip()
            if target and not target.startswith(("http://", "https://", "data:")):
                res.add_file_link(target)
    elif ext in (".html", ".htm"):
        for match in _HTML_REF_RE.finditer(text):
            target = match.group(1).strip()
            if target and not target.startswith(("#", "http://", "https://", "//", "mailto:", "data:", "javascript:")):
                res.add_file_link(target)
    elif ext == ".json" and os.path.basename(rel_path).lower() == "package.json":
        try:
            pkg = json.loads(text)
            if isinstance(pkg, dict):
                for key in ("main", "module"):
                    val = pkg.get(key)
                    if isinstance(val, str) and val.strip():
                        res.add_file_link(val.strip())
        except Exception:
            pass


def _parse_file(file_path: str, rel_path: str, ext: str) -> _FileExtractionResult:
    try:
        with open(file_path, "rb") as f:
            source = f.read()
    except OSError:
        return _FileExtractionResult(rel_path)

    if ext == ".py":
        parser = Parser(_PY_LANGUAGE)
        tree = parser.parse(source)
        return _extract_python_cst(tree.root_node, source, rel_path)
    if ext in (".js", ".jsx", ".mjs", ".cjs"):
        parser = Parser(_JS_LANGUAGE)
        tree = parser.parse(source)
        return _extract_jsts_cst(tree.root_node, source, rel_path)
    if ext in (".ts", ".mts", ".cts"):
        parser = Parser(_TS_LANGUAGE)
        tree = parser.parse(source)
        return _extract_jsts_cst(tree.root_node, source, rel_path)
    if ext == ".tsx":
        parser = Parser(_TSX_LANGUAGE)
        tree = parser.parse(source)
        return _extract_jsts_cst(tree.root_node, source, rel_path)

    res = _FileExtractionResult(rel_path)
    res.add_symbol(f"{rel_path}::file", "export", os.path.basename(rel_path))
    _extract_non_code_links(source, rel_path, ext, res)
    return res


def _resolve_module_file(
    from_file: str,
    mod_spec: str,
    all_files: Set[str],
) -> Optional[str]:
    if not mod_spec:
        return None
    clean_spec = mod_spec.split("#", 1)[0].split("?", 1)[0].strip()
    if not clean_spec or clean_spec.startswith(
        ("http://", "https://", "mailto:", "data:", "javascript:", "node:")
    ):
        return None

    from_dir = posixpath.dirname(from_file)
    from_ext = posixpath.splitext(from_file)[1].lower()
    is_py = from_ext == ".py"
    is_jsts = from_ext in (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")

    # 1. Explicit relative paths (e.g. './calc', '../lib/helper', '.', '..', './doc-surface.css')
    if clean_spec.startswith(".") and ("/" in clean_spec or not is_py):
        base = posixpath.normpath(posixpath.join(from_dir, clean_spec))
        if base != ".." and not base.startswith("../"):
            norm_base = "" if base == "." else base
            candidates: List[str] = []
            if norm_base:
                candidates.append(norm_base)
                candidates.extend(
                    f"{norm_base}{ext}"
                    for ext in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".json", ".py", ".css", ".md")
                )
                candidates.extend(
                    f"{norm_base}/index{ext}"
                    for ext in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")
                )
            else:
                candidates.extend(
                    f"index{ext}"
                    for ext in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")
                )
            for cand in candidates:
                if cand in all_files:
                    return cand

    # 2. Root-relative paths (e.g. Vite '/src/main.jsx' from 'app/index.html')
    if clean_spec.startswith("/") and not is_py:
        stripped = clean_spec.lstrip("/")
        roots = [from_dir, ""] if from_dir else [""]
        for root_prefix in roots:
            base = posixpath.normpath(posixpath.join(root_prefix, stripped)) if root_prefix else stripped
            if base == ".." or base.startswith("../"):
                continue
            for cand in [base] + [
                f"{base}{ext}" for ext in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".json", ".css", ".md")
            ]:
                if cand in all_files:
                    return cand
        return None

    # 3. Python relative imports (e.g. '.utils', '..pkg.mod')
    if is_py and clean_spec.startswith("."):
        dots = 0
        while dots < len(clean_spec) and clean_spec[dots] == ".":
            dots += 1
        rest = clean_spec[dots:].replace(".", "/")
        base_dir = from_dir
        climbed_out = False
        for _ in range(max(0, dots - 1)):
            if not base_dir:
                climbed_out = True
                break
            base_dir = posixpath.dirname(base_dir)
        if not climbed_out:
            base = posixpath.normpath(posixpath.join(base_dir, rest)) if rest else base_dir
            if base != ".." and not base.startswith("../"):
                for cand in (f"{base}.py", f"{base}/__init__.py", base):
                    norm_cand = cand.lstrip("./")
                    if norm_cand in all_files:
                        return norm_cand
        return None

    # 4. Python dotted module imports (root-relative first, then sibling/package-root dirs)
    if is_py:
        mod_path = clean_spec.replace(".", "/")
        for cand in (f"{mod_path}.py", f"{mod_path}/__init__.py"):
            if cand in all_files:
                return cand
        cur_dir = from_dir
        while cur_dir:
            for cand in (
                posixpath.join(cur_dir, f"{mod_path}.py"),
                posixpath.join(cur_dir, f"{mod_path}/__init__.py"),
            ):
                if cand in all_files:
                    return cand
            parent = posixpath.dirname(cur_dir)
            if parent == cur_dir:
                break
            cur_dir = parent
        return None

    # 5. Bare JS/TS package specifiers ('react', 'd3-force', 'electron') must NOT resolve to workspace files
    if is_jsts:
        return None

    # 6. Non-code file links (Markdown, CSS, HTML, package.json): path-scoped relative or workspace-root match
    rel_base = posixpath.normpath(posixpath.join(from_dir, clean_spec)) if from_dir else posixpath.normpath(clean_spec)
    for cand in (rel_base, f"{rel_base}.md", clean_spec.lstrip("./"), f"{clean_spec.lstrip('./')}.md"):
        if cand != ".." and not cand.startswith("../") and cand in all_files:
            return cand
    # Unique basename match for Obsidian-style wikilinks without directory (e.g. [[SPEC]] -> docs/SPEC.md)
    if "/" not in clean_spec:
        target_lower = clean_spec.lower()
        stem_matches = [
            f for f in all_files
            if os.path.basename(f).lower() == target_lower
            or os.path.splitext(os.path.basename(f))[0].lower() == target_lower
        ]
        if len(stem_matches) == 1:
            return stem_matches[0]
    return None


def _deduplicate_symbols(raw_symbols: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    unique: List[Dict[str, Any]] = []
    seen_ids: Set[str] = set()
    for s in raw_symbols:
        sid = s["id"]
        if sid in seen_ids:
            counter = 2
            candidate = f"{sid}#{counter}"
            while candidate in seen_ids:
                counter += 1
                candidate = f"{sid}#{counter}"
            s["id"] = candidate
        seen_ids.add(s["id"])
        unique.append(s)
    return unique


def _pick_primary_file_symbol(
    target_file: str,
    by_file: Dict[str, List[Dict[str, Any]]],
    exclude_id: Optional[str] = None,
    all_files: Optional[Set[str]] = None,
    default_export_by_file: Optional[Dict[str, str]] = None,
    by_file_and_name: Optional[Dict[Tuple[str, str], str]] = None,
    by_file_and_export: Optional[Dict[Tuple[str, str], str]] = None,
) -> Optional[str]:
    """Choose a deterministic representative symbol ID inside target_file (supports entrypoints, barrels & empty files)."""
    if default_export_by_file and target_file in default_export_by_file:
        def_name = default_export_by_file[target_file]
        if by_file_and_name:
            cand = by_file_and_name.get((target_file, def_name))
            if cand and cand != exclude_id:
                return cand
        if by_file_and_export:
            cand = by_file_and_export.get((target_file, def_name))
            if cand and cand != exclude_id:
                return cand

    candidates = by_file.get(target_file, [])
    for ts in candidates:
        if ts["kind"] not in ("import", "export") and ts["id"] != exclude_id:
            return ts["id"]
    file_sym_id = f"{target_file}::file"
    for ts in candidates:
        if ts["id"] == file_sym_id and ts["id"] != exclude_id:
            return ts["id"]
    for ts in candidates:
        if ts["kind"] == "export" and ts["id"] != exclude_id:
            return ts["id"]
    # Fallback for entrypoint / barrel code files containing only import statements (e.g. src/main.jsx)
    for ts in candidates:
        if ts["id"] != exclude_id:
            return ts["id"]
    # Fallback for empty or side-effect-only code files with zero extracted AST symbols
    if all_files and target_file in all_files:
        return f"file::{target_file}"
    return None


def _resolve_dependencies(
    file_results: List[_FileExtractionResult],
    all_files: Set[str],
    existing_symbols: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    raw_symbols: List[Dict[str, Any]] = []
    refs_map: Dict[str, List[str]] = {}
    qrefs_map: Dict[str, List[Tuple[str, str]]] = {}
    import_bindings_by_file: Dict[str, Dict[str, Tuple[str, Optional[str]]]] = {}
    import_targets_by_file: Dict[str, Dict[str, Tuple[str, List[Optional[str]]]]] = {}
    file_links_by_file: Dict[str, List[str]] = {}
    default_export_by_file: Dict[str, str] = {}

    for fr in file_results:
        raw_symbols.extend(fr.symbols)
        refs_map.update(fr.refs_by_symbol)
        qrefs_map.update(fr.qualified_refs_by_symbol)
        import_bindings_by_file[fr.rel_path] = fr.import_bindings
        import_targets_by_file[fr.rel_path] = fr.import_targets
        if fr.file_links:
            file_links_by_file[fr.rel_path] = fr.file_links
        if fr.default_export_name:
            default_export_by_file[fr.rel_path] = fr.default_export_name

    unique_symbols = _deduplicate_symbols(raw_symbols)

    # Combine newly parsed symbols with unchanged workspace symbols for edge resolution
    lookup_pool: List[Dict[str, Any]] = list(unique_symbols)
    if existing_symbols:
        scanned_ids = {s["id"] for s in unique_symbols}
        for es in existing_symbols:
            if es.get("id") and es["id"] not in scanned_ids:
                lookup_pool.append(es)

    by_file_and_name: Dict[Tuple[str, str], str] = {}
    by_file_and_export: Dict[Tuple[str, str], str] = {}
    by_file: Dict[str, List[Dict[str, Any]]] = {}

    for s in lookup_pool:
        fpath = s.get("file_path") or s.get("filePath") or ""
        by_file.setdefault(fpath, []).append(s)
        if s["kind"] not in ("import", "export"):
            by_file_and_name.setdefault((fpath, s["name"]), s["id"])
        elif s["kind"] == "export":
            by_file_and_export.setdefault((fpath, s["name"]), s["id"])

    def resolve_symbol_in_file(
        target_file: str,
        item_name: Optional[str],
        exclude_id: str,
        fallback_alias: Optional[str] = None,
    ) -> Optional[str]:
        if item_name == "__default__":
            def_name = default_export_by_file.get(target_file)
            if def_name:
                cand = by_file_and_name.get((target_file, def_name)) or by_file_and_export.get((target_file, def_name))
                if cand and cand != exclude_id:
                    return cand
            cand_def = by_file_and_export.get((target_file, "default"))
            if cand_def and cand_def != exclude_id:
                return cand_def
            if fallback_alias:
                cand_alias = by_file_and_name.get((target_file, fallback_alias)) or by_file_and_export.get((target_file, fallback_alias))
                if cand_alias and cand_alias != exclude_id:
                    return cand_alias
            return None
        if item_name:
            cand = by_file_and_name.get((target_file, item_name))
            if cand and cand != exclude_id:
                return cand
            exp_cand = by_file_and_export.get((target_file, item_name))
            if exp_cand and exp_cand != exclude_id:
                return exp_cand
        return None

    def pick_primary(target_file: str, exclude_id: Optional[str] = None) -> Optional[str]:
        return _pick_primary_file_symbol(
            target_file,
            by_file,
            exclude_id=exclude_id,
            all_files=all_files,
            default_export_by_file=default_export_by_file,
            by_file_and_name=by_file_and_name,
            by_file_and_export=by_file_and_export,
        )

    def resolve_submodule_file(fpath: str, mod_spec: str, item_name: Optional[str]) -> Optional[str]:
        if not item_name or item_name in ("*", "__default__"):
            return None
        sub_spec = (
            f"{mod_spec}{item_name}"
            if mod_spec.endswith(".")
            else f"{mod_spec}.{item_name}"
        )
        return _resolve_module_file(fpath, sub_spec, all_files)

    imported_files_by_file: Dict[str, List[str]] = {}
    wildcard_files_by_file: Dict[str, List[str]] = {}
    resolved_bindings_by_file: Dict[str, Dict[str, Tuple[str, Optional[str]]]] = {}

    # Pass 1: Resolve explicit import statements strictly via path/module resolution
    for fpath, bindings in import_bindings_by_file.items():
        resolved_bindings: Dict[str, Tuple[str, Optional[str]]] = {}
        for local_alias, (mod_spec, item_name) in bindings.items():
            target_file = _resolve_module_file(fpath, mod_spec, all_files)
            if item_name and item_name not in ("*", "__default__"):
                # For Python `from pkg import submod` / `from . import submod`, prefer submodule file
                # over `pkg/__init__.py` unless `item_name` is actually declared in `pkg/__init__.py`.
                if target_file is None or (
                    resolve_symbol_in_file(target_file, item_name, "") is None
                    and (target_file.endswith("/__init__.py") or target_file == "__init__.py")
                ):
                    sub_file = resolve_submodule_file(fpath, mod_spec, item_name)
                    if sub_file:
                        resolved_bindings[local_alias] = (sub_file, None)
                        continue
            if target_file:
                resolved_bindings[local_alias] = (target_file, item_name)
        resolved_bindings_by_file[fpath] = resolved_bindings

    for s in unique_symbols:
        fpath = s["file_path"]
        if s["kind"] == "import":
            mod_spec, items = import_targets_by_file.get(fpath, {}).get(
                s["id"], (s["name"], [])
            )
            target_file = _resolve_module_file(fpath, mod_spec, all_files)
            matched_any = False

            if target_file:
                if "*" in items:
                    wildcard_files_by_file.setdefault(fpath, [])
                    if target_file not in wildcard_files_by_file[fpath]:
                        wildcard_files_by_file[fpath].append(target_file)

                matched_target_directly = False
                for item_name in items:
                    if not item_name or item_name == "*":
                        continue
                    tid = resolve_symbol_in_file(target_file, item_name, s["id"])
                    if tid is None:
                        sub_file = resolve_submodule_file(fpath, mod_spec, item_name)
                        if sub_file:
                            imported_files_by_file.setdefault(fpath, [])
                            if sub_file not in imported_files_by_file[fpath]:
                                imported_files_by_file[fpath].append(sub_file)
                            tid = pick_primary(sub_file, exclude_id=s["id"])
                        elif item_name == "__default__":
                            tid = pick_primary(target_file, exclude_id=s["id"])
                            if tid:
                                matched_target_directly = True
                    else:
                        matched_target_directly = True
                    if tid and tid not in s["depends_on"]:
                        s["depends_on"].append(tid)
                        matched_any = True

                if matched_target_directly or not matched_any:
                    imported_files_by_file.setdefault(fpath, [])
                    if target_file not in imported_files_by_file[fpath]:
                        imported_files_by_file[fpath].append(target_file)

                if not matched_any:
                    primary_tid = pick_primary(target_file, exclude_id=s["id"])
                    if primary_tid and primary_tid not in s["depends_on"]:
                        s["depends_on"].append(primary_tid)
            else:
                # Try Python `from pkg import submodule` where `pkg` has no __init__.py
                for item_name in items:
                    if not item_name or item_name in ("*", "__default__"):
                        continue
                    sub_file = resolve_submodule_file(fpath, mod_spec, item_name)
                    if sub_file:
                        imported_files_by_file.setdefault(fpath, [])
                        if sub_file not in imported_files_by_file[fpath]:
                            imported_files_by_file[fpath].append(sub_file)
                        primary_tid = pick_primary(sub_file, exclude_id=s["id"])
                        if primary_tid and primary_tid not in s["depends_on"]:
                            s["depends_on"].append(primary_tid)

    # Pass 2: Resolve explicit non-code file links (Markdown, CSS @import, HTML, package.json)
    by_id_unique = {s["id"]: s for s in unique_symbols}
    for fpath, links in file_links_by_file.items():
        file_sym = by_id_unique.get(f"{fpath}::file")
        if file_sym is None:
            continue
        for link_spec in links:
            target_file = _resolve_module_file(fpath, link_spec, all_files)
            if target_file and target_file != fpath:
                primary_tid = pick_primary(target_file, exclude_id=file_sym["id"])
                if primary_tid and primary_tid not in file_sym["depends_on"]:
                    file_sym["depends_on"].append(primary_tid)

    # Pass 3: Resolve symbol references strictly within import/file scope (no naive global name matching)
    for s in unique_symbols:
        if s["kind"] == "import":
            s["dependsOn"] = s["depends_on"]
            s["filePath"] = s["file_path"]
            continue

        sid = s["id"]
        fpath = s["file_path"]
        resolved_bindings = resolved_bindings_by_file.get(fpath, {})
        imported_files = imported_files_by_file.get(fpath, [])
        wildcard_files = wildcard_files_by_file.get(fpath, [])
        qualified_objs_resolved: Set[str] = set()

        # 3a. Qualified references (e.g. db.init_db, scanner.scan_workspace)
        for obj_name, attr_name in qrefs_map.get(sid, []):
            target_id: Optional[str] = None
            if obj_name in resolved_bindings:
                bound_file, _ = resolved_bindings[obj_name]
                target_id = resolve_symbol_in_file(bound_file, attr_name, sid)
                if target_id is None:
                    target_id = pick_primary(bound_file, exclude_id=sid)
                if target_id:
                    qualified_objs_resolved.add(obj_name)
            elif (fpath, obj_name) in by_file_and_name:
                target_id = by_file_and_name[(fpath, obj_name)]
                if target_id == sid:
                    target_id = None
            if target_id and target_id not in s["depends_on"]:
                s["depends_on"].append(target_id)

        # 3b. Unqualified references scoped to explicit imports -> same file -> wildcard imports
        for ref in refs_map.get(sid, []):
            target_id = None

            if ref in resolved_bindings:
                bound_file, bound_item = resolved_bindings[ref]
                if bound_item is None and ref in qualified_objs_resolved:
                    continue
                if bound_item:
                    target_id = resolve_symbol_in_file(bound_file, bound_item, sid, fallback_alias=ref)
                if target_id is None:
                    target_id = pick_primary(bound_file, exclude_id=sid)

            if target_id is None:
                cand = by_file_and_name.get((fpath, ref))
                if cand and cand != sid:
                    target_id = cand

            if target_id is None:
                for wfile in wildcard_files:
                    cand = resolve_symbol_in_file(wfile, ref, sid)
                    if cand:
                        target_id = cand
                        break

            if target_id is None and s["kind"] == "export":
                # Re-exports like `export { foo }` may reference an imported symbol
                for imp_file in imported_files:
                    cand = resolve_symbol_in_file(imp_file, ref, sid)
                    if cand:
                        target_id = cand
                        break

            if target_id and target_id not in s["depends_on"]:
                s["depends_on"].append(target_id)

        s["dependsOn"] = s["depends_on"]
        s["filePath"] = s["file_path"]

    return unique_symbols


def _discover_workspace_files(root_path: str) -> List[Tuple[str, str, str]]:
    """Return sorted list of (rel_path, abs_path, ext) for all eligible files."""
    abs_root = os.path.abspath(root_path)
    discovered: List[Tuple[str, str, str]] = []
    for root, dirs, files in os.walk(abs_root, followlinks=False):
        dirs[:] = sorted(
            d
            for d in dirs
            if d not in IGNORED_DIRS
            and not d.startswith(".")
            and not os.path.islink(os.path.join(root, d))
        )
        for fname in sorted(files):
            abs_file = os.path.join(root, fname)
            if os.path.islink(abs_file):
                continue
            rel_path = get_relative_path(abs_root, abs_file)
            if is_ignored_relative_path(rel_path):
                continue
            _, ext = os.path.splitext(fname)
            discovered.append((rel_path, abs_file, ext.lower()))
    return discovered


def scan_workspace(root_path: str) -> List[Dict[str, Any]]:
    """Walk the workspace, parse files with Tree-sitter, and resolve symbol dependencies."""
    files = _discover_workspace_files(root_path)
    all_rel_files = {rel for rel, _, _ in files}
    results = [_parse_file(abs_file, rel, ext) for rel, abs_file, ext in files]
    return _resolve_dependencies(results, all_rel_files)


def scan_workspace_incremental(
    root_path: str,
    existing_hashes: Dict[str, str],
    existing_symbols: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Incrementally scan only files whose SHA-256 hash changed or are newly added."""
    norm_existing = {k.replace("\\", "/"): v for k, v in (existing_hashes or {}).items()}
    files = _discover_workspace_files(root_path)
    all_rel_files = {rel for rel, _, _ in files}

    updated_hashes: Dict[str, str] = {}
    scanned_files: List[str] = []
    skipped_files: List[str] = []
    parsed_results: List[_FileExtractionResult] = []

    for rel, abs_file, ext in files:
        try:
            sha = compute_file_sha256(abs_file)
        except OSError:
            continue
        updated_hashes[rel] = sha
        if norm_existing.get(rel) == sha:
            skipped_files.append(rel)
        else:
            scanned_files.append(rel)
            parsed_results.append(_parse_file(abs_file, rel, ext))

    removed_files = sorted(set(norm_existing.keys()) - all_rel_files)

    active_existing: Optional[List[Dict[str, Any]]] = None
    if existing_symbols is not None:
        changed_or_removed = set(scanned_files) | set(removed_files)
        active_existing = [
            s
            for s in existing_symbols
            if (s.get("file_path") or s.get("filePath") or "") not in changed_or_removed
        ]

    resolved_symbols = _resolve_dependencies(
        parsed_results, all_rel_files, existing_symbols=active_existing
    )

    symbols_by_file: Dict[str, List[Dict[str, Any]]] = {rel: [] for rel in scanned_files}
    for sym in resolved_symbols:
        symbols_by_file.setdefault(sym["file_path"], []).append(sym)

    return {
        "symbols_by_file": symbols_by_file,
        "removed_files": removed_files,
        "updated_hashes": updated_hashes,
        "all_symbols": resolved_symbols,
        "skipped_files": skipped_files,
        "scanned_files": scanned_files,
    }


class WorkspaceWatcher:
    """Debounced watchdog observer that tracks workspace file changes without handle leaks."""

    def __init__(
        self,
        root_path: str,
        on_files_changed: Callable[[List[str]], None],
        debounce_seconds: float = 0.4,
    ):
        self.root_path = os.path.abspath(root_path)
        self.on_files_changed = on_files_changed
        self.debounce_seconds = debounce_seconds
        self._lock = threading.Lock()
        self._pending_paths: Set[str] = set()
        self._timer: Optional[threading.Timer] = None
        self._observer: Optional[Observer] = None
        self._stopped = False

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._observer is not None and not self._stopped

    def _to_eligible_rel(self, path: str) -> Optional[str]:
        if not path:
            return None
        try:
            rel = get_relative_path(self.root_path, os.path.abspath(path))
        except ValueError:
            return None
        if is_ignored_relative_path(rel):
            return None
        return rel

    def _enqueue_path(self, path: str) -> None:
        rel = self._to_eligible_rel(path)
        if not rel:
            return
        with self._lock:
            if self._stopped:
                return
            self._pending_paths.add(rel)
            if self._timer is not None:
                self._timer.cancel()
            timer = threading.Timer(self.debounce_seconds, self._flush)
            timer.daemon = True
            self._timer = timer
            timer.start()

    def _flush(self) -> None:
        with self._lock:
            if self._stopped or not self._pending_paths:
                self._timer = None
                return
            changed = sorted(self._pending_paths)
            self._pending_paths.clear()
            self._timer = None
        try:
            self.on_files_changed(changed)
        except Exception:
            pass

    def start(self) -> None:
        with self._lock:
            if self._observer is not None and not self._stopped:
                return
            self._stopped = False
            watcher_ref = self

            class _Handler(FileSystemEventHandler):
                def on_created(self, event: FileSystemEvent) -> None:
                    if not event.is_directory:
                        watcher_ref._enqueue_path(event.src_path)

                def on_modified(self, event: FileSystemEvent) -> None:
                    if not event.is_directory:
                        watcher_ref._enqueue_path(event.src_path)

                def on_deleted(self, event: FileSystemEvent) -> None:
                    if not event.is_directory:
                        watcher_ref._enqueue_path(event.src_path)

                def on_moved(self, event: FileSystemEvent) -> None:
                    if not event.is_directory:
                        watcher_ref._enqueue_path(event.src_path)
                        dest = getattr(event, "dest_path", None)
                        if dest:
                            watcher_ref._enqueue_path(dest)

            observer = Observer()
            observer.schedule(_Handler(), self.root_path, recursive=True)
            observer.start()
            self._observer = observer

    def stop(self, timeout: float = 3.0) -> None:
        with self._lock:
            self._stopped = True
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
            self._pending_paths.clear()
            obs = self._observer
            self._observer = None

        if obs is not None:
            try:
                obs.stop()
            except Exception:
                pass
            try:
                obs.join(timeout=timeout)
            except Exception:
                pass
