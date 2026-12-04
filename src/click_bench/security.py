"""Security utilities: password hashing, signed sessions, AST code validation, and env isolation."""

from __future__ import annotations

import ast
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from dataclasses import dataclass
from pathlib import Path
import textwrap
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple


# ---------------------------------------------------------------------------
# Password Hashing (scrypt + constant-time comparison)
# ---------------------------------------------------------------------------
_SCRYPT_N = 16384
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32


def hash_password(password: str, salt: Optional[bytes] = None) -> str:
    """Hash a password with a random 16-byte salt using memory-hard scrypt."""
    if not password or len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    raw_salt = salt if salt is not None else secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=raw_salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    salt_b64 = base64.urlsafe_b64encode(raw_salt).decode("ascii")
    hash_b64 = base64.urlsafe_b64encode(digest).decode("ascii")
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt_b64}${hash_b64}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored scrypt or pbkdf2_sha256 hash."""
    if not password or not stored_hash:
        return False

    parts = stored_hash.strip().split("$")
    try:
        scheme = parts[0]
        if scheme == "scrypt" and len(parts) == 6:
            n = int(parts[1])
            r = int(parts[2])
            p = int(parts[3])
            if n < 1024 or r < 1 or p < 1:
                return False
            salt = base64.urlsafe_b64decode(parts[4].encode("ascii"))
            expected = base64.urlsafe_b64decode(parts[5].encode("ascii"))
            derived = hashlib.scrypt(
                password.encode("utf-8"),
                salt=salt,
                n=n,
                r=r,
                p=p,
                dklen=len(expected),
            )
            return hmac.compare_digest(derived, expected)

        if scheme == "pbkdf2_sha256" and len(parts) == 4:
            iterations = int(parts[1])
            if iterations < 100_000:
                return False
            salt = base64.urlsafe_b64decode(parts[2].encode("ascii"))
            expected = base64.urlsafe_b64decode(parts[3].encode("ascii"))
            derived = hashlib.pbkdf2_hmac(
                "sha256",
                password.encode("utf-8"),
                salt,
                iterations,
                dklen=len(expected),
            )
            return hmac.compare_digest(derived, expected)
    except Exception:
        return False

    return False


# ---------------------------------------------------------------------------
# Subprocess Environment Isolation & Secret Redaction
# ---------------------------------------------------------------------------
_SAFE_ENV_KEYS = (
    "PATH",
    "LANG",
    "LC_ALL",
    "LC_CTYPE",
    "TMPDIR",
    "TEMP",
    "TMP",
    "SYSTEMROOT",
    "WINDIR",
)

_SECRET_PATTERN = re.compile(
    r"(?:sk-[A-Za-z0-9_-]{16,}|AIza[0-9A-Za-z\-_]{30,}|"
    r"(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}|"
    r"(?:AKIA|ASIA)[0-9A-Z]{16}|Bearer\s+[A-Za-z0-9\-_\.=]{16,})"
)


def build_clean_subprocess_env(
    sandbox_dir: str,
    pythonpath_entries: Iterable[str],
    disable_pytest_plugins: bool = False,
) -> Dict[str, str]:
    """Construct a minimal subprocess env stripped of API keys and secrets."""
    clean_env: Dict[str, str] = {}
    for key in _SAFE_ENV_KEYS:
        val = os.environ.get(key)
        if val is not None:
            clean_env[key] = val

    clean_env["HOME"] = sandbox_dir
    clean_env["TMPDIR"] = sandbox_dir
    clean_env["PYTHONDONTWRITEBYTECODE"] = "1"
    clean_env["PYTHONIOENCODING"] = "utf-8"
    clean_env["PYTHONPATH"] = os.pathsep.join(str(p) for p in pythonpath_entries if p)
    if disable_pytest_plugins:
        clean_env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    return clean_env


def redact_secrets(text: str) -> str:
    """Mask common credential/token patterns before persisting logs or errors."""
    if not text:
        return text
    return _SECRET_PATTERN.sub("[REDACTED]", text)


# ---------------------------------------------------------------------------
# Signed Admin Sessions & Role-Based Access Control
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class AuthPrincipal:
    """Represents the authenticated identity attached to a request."""

    authenticated: bool
    role: str  # "admin" | "viewer"
    method: str  # "cookie" | "bearer" | "anonymous"


def _b64u_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64u_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode((data + padding).encode("ascii"))


class SecurityManager:
    """Manages admin password/key verification, HMAC session cookies, and RBAC."""

    COOKIE_NAME = "click_bench_session"
    SESSION_TTL_SECONDS = 3600

    def __init__(self, is_production: Optional[bool] = None):
        env_mode = os.environ.get("CLICK_BENCH_ENV", "development").strip().lower()
        self.is_production = is_production if is_production is not None else (env_mode == "production")

        self.api_key = os.environ.get("CLICK_BENCH_API_KEY", "").strip()
        self.admin_password_hash = os.environ.get("CLICK_BENCH_ADMIN_PASSWORD_HASH", "").strip()
        self.require_auth_for_audit = os.environ.get("CLICK_BENCH_REQUIRE_AUTH_FOR_AUDIT", "").strip().lower() in {
            "1",
            "true",
            "yes",
        }

        # Derive session signing secret from env or secure random bytes for this instance
        raw_secret = os.environ.get("CLICK_BENCH_SESSION_SECRET", "").strip()
        if raw_secret:
            self._signing_key = hashlib.sha256(raw_secret.encode("utf-8")).digest()
        else:
            self._signing_key = secrets.token_bytes(32)

        # Fail closed: if neither API key nor password hash is set in dev/test,
        # generate an ephemeral random admin token stored as SHA-256 digest only.
        self._ephemeral_token: Optional[str] = None
        self._ephemeral_token_digest: Optional[bytes] = None
        if not self.api_key and not self.admin_password_hash and not self.is_production:
            self._ephemeral_token = secrets.token_urlsafe(32)
            self._ephemeral_token_digest = hashlib.sha256(self._ephemeral_token.encode("utf-8")).digest()

        self._api_key_digest: Optional[bytes] = (
            hashlib.sha256(self.api_key.encode("utf-8")).digest() if self.api_key else None
        )
        self._revoked_jtis: Set[str] = set()

    @property
    def auth_configured(self) -> bool:
        """True if explicit credentials exist or ephemeral local token is active."""
        return bool(self.api_key or self.admin_password_hash or self._ephemeral_token_digest)

    @property
    def local_dev_token(self) -> Optional[str]:
        """Expose ephemeral dev token ONLY in non-production when unconfigured."""
        return None if self.is_production else self._ephemeral_token

    def verify_api_key(self, candidate_key: str) -> bool:
        """Constant-time verification against configured API key or ephemeral local token."""
        if not candidate_key:
            return False
        cand_digest = hashlib.sha256(candidate_key.strip().encode("utf-8")).digest()
        if self._api_key_digest and hmac.compare_digest(cand_digest, self._api_key_digest):
            return True
        if self._ephemeral_token_digest and hmac.compare_digest(cand_digest, self._ephemeral_token_digest):
            return True
        return False

    def verify_admin_credentials(self, password: str = "", api_key: str = "") -> bool:
        """Verify admin login attempt via password hash or API key."""
        if api_key and self.verify_api_key(api_key):
            return True
        if password and self.admin_password_hash and verify_password(password, self.admin_password_hash):
            return True
        return False

    def create_session_token(self, role: str = "admin", ttl_seconds: Optional[int] = None) -> str:
        """Mint a signed HMAC-SHA256 stateless session token."""
        ttl = ttl_seconds or self.SESSION_TTL_SECONDS
        now = int(time.time())
        payload = {
            "sub": "admin" if role == "admin" else "user",
            "role": role,
            "iat": now,
            "exp": now + ttl,
            "jti": secrets.token_hex(12),
        }
        payload_b64 = _b64u_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
        sig = hmac.new(self._signing_key, payload_b64.encode("ascii"), hashlib.sha256).digest()
        return f"{payload_b64}.{_b64u_encode(sig)}"

    def verify_session_token(self, token: str) -> Optional[Dict[str, Any]]:
        """Validate HMAC signature, expiration, and revocation list."""
        if not token or "." not in token:
            return None
        try:
            payload_b64, sig_b64 = token.split(".", 1)
            expected_sig = hmac.new(self._signing_key, payload_b64.encode("ascii"), hashlib.sha256).digest()
            got_sig = _b64u_decode(sig_b64)
            if not hmac.compare_digest(expected_sig, got_sig):
                return None

            payload = json.loads(_b64u_decode(payload_b64).decode("utf-8"))
            now = int(time.time())
            if int(payload.get("exp", 0)) < now:
                return None
            if int(payload.get("iat", 0)) > now + 60:
                return None
            jti = payload.get("jti", "")
            if jti in self._revoked_jtis:
                return None
            return payload
        except Exception:
            return None

    def revoke_session_token(self, token: str) -> None:
        """Add session token JTI to bounded revocation set on logout."""
        payload = self.verify_session_token(token)
        if payload and payload.get("jti"):
            if len(self._revoked_jtis) >= 5000:
                self._revoked_jtis.clear()
            self._revoked_jtis.add(str(payload["jti"]))

    def authenticate_headers_and_cookies(
        self, authorization: str = "", cookie_token: str = ""
    ) -> AuthPrincipal:
        """Resolve AuthPrincipal from Bearer header or signed session cookie."""
        if authorization.startswith("Bearer "):
            bearer = authorization[7:].strip()
            if self.verify_api_key(bearer):
                return AuthPrincipal(authenticated=True, role="admin", method="bearer")
            payload = self.verify_session_token(bearer)
            if payload:
                role = str(payload.get("role", "viewer"))
                return AuthPrincipal(authenticated=True, role=role, method="bearer")

        if cookie_token:
            payload = self.verify_session_token(cookie_token)
            if payload:
                role = str(payload.get("role", "viewer"))
                return AuthPrincipal(authenticated=True, role=role, method="cookie")

        return AuthPrincipal(authenticated=False, role="viewer", method="anonymous")


# ---------------------------------------------------------------------------
# AST-Based Security Validator for User-Submitted Python Code
# ---------------------------------------------------------------------------
MAX_CODE_LENGTH = 50_000  # 50 KB per code field
MAX_TOTAL_CODE_LENGTH = 120_000  # 120 KB total payload
_MAX_AST_NODES = 4000
_MAX_POWER_EXPONENT = 1000

_ALLOWED_MODULES = frozenset({
    "target_module",
    "module",
    "pytest",
    "click",
    "typing",
    "collections",
    "dataclasses",
    "enum",
    "functools",
    "itertools",
    "json",
    "math",
    "re",
    "string",
    "datetime",
    "decimal",
    "fractions",
    "numbers",
    "operator",
    "random",
    "statistics",
    "copy",
    "bisect",
    "heapq",
    "array",
    "uuid",
    "hashlib",
    "abc",
    "contextlib",
    "textwrap",
})

_BLOCKED_NAMES = frozenset({
    "__import__",
    "eval",
    "exec",
    "compile",
    "open",
    "breakpoint",
    "input",
    "globals",
    "locals",
    "vars",
    "dir",
    "getattr",
    "setattr",
    "delattr",
    "memoryview",
    "__builtins__",
    "builtins",
    "__loader__",
    "__spec__",
})

_BLOCKED_ATTRS = frozenset({
    "__subclasses__",
    "__mro__",
    "__bases__",
    "__base__",
    "__class__",
    "__globals__",
    "__code__",
    "__closure__",
    "__builtins__",
    "__dict__",
    "__getattribute__",
    "__import__",
    "__reduce__",
    "__reduce_ex__",
    # Click filesystem/process helpers that should not be invoked in untrusted audits
    "launch",
    "edit",
    "open_file",
    "get_text_stream",
    "get_binary_stream",
    "get_os_args",
    "get_app_dir",
})

_BLOCKED_PYTEST_FIXTURES = frozenset({
    "request",
    "pytestconfig",
    "monkeypatch",
    "tmp_path",
    "tmpdir",
    "tmp_path_factory",
    "tmpdir_factory",
    "pytester",
    "cache",
})


def validate_user_python_code(code: str, field_name: str, is_test_file: bool = False) -> Optional[str]:
    """Parse and statically audit user-submitted Python code before execution.

    Returns None when valid, or an error string (safe to return in HTTP 400).
    """
    if "\x00" in code:
        return f"Invalid NUL byte in {field_name}."

    try:
        tree = ast.parse(code, filename=f"{field_name}.py")
    except SyntaxError as exc:
        return f"Syntax error in {field_name}: {exc}"

    node_count = 0
    for node in ast.walk(tree):
        node_count += 1
        if node_count > _MAX_AST_NODES:
            return f"Code complexity in {field_name} exceeds {_MAX_AST_NODES} AST nodes."

        if isinstance(node, ast.Import):
            for alias in node.names:
                root_mod = alias.name.split(".", 1)[0]
                if root_mod not in _ALLOWED_MODULES:
                    return (
                        f"Disallowed import '{alias.name}' in {field_name}: "
                        "only target_module, click, pytest, and safe pure-Python stdlib modules are permitted."
                    )

        elif isinstance(node, ast.ImportFrom):
            if node.level and node.level > 0:
                return f"Relative imports are not allowed in {field_name}."
            mod_name = node.module or ""
            root_mod = mod_name.split(".", 1)[0]
            if root_mod not in _ALLOWED_MODULES:
                return (
                    f"Disallowed import '{mod_name}' in {field_name}: "
                    "only target_module, click, pytest, and safe pure-Python stdlib modules are permitted."
                )

        elif isinstance(node, ast.Name):
            if node.id in _BLOCKED_NAMES:
                return f"Disallowed identifier '{node.id}' in {field_name}."

        elif isinstance(node, ast.Attribute):
            if node.attr in _BLOCKED_ATTRS:
                return f"Disallowed attribute '{node.attr}' in {field_name}."

        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
            if isinstance(node.right, ast.Constant) and isinstance(node.right.value, (int, float)):
                if abs(node.right.value) > _MAX_POWER_EXPONENT:
                    return f"Exponent exceeds maximum allowed bound ({_MAX_POWER_EXPONENT}) in {field_name}."

        elif is_test_file and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name.startswith("test_"):
                arg_names = {a.arg for a in node.args.args} | {a.arg for a in node.args.kwonlyargs}
                blocked_fixtures = sorted(arg_names & _BLOCKED_PYTEST_FIXTURES)
                if blocked_fixtures:
                    return f"Disallowed pytest fixture(s) {', '.join(blocked_fixtures)} in {field_name}."

    return None


# ---------------------------------------------------------------------------
# Gate 0: Pre-Sandbox AST Security Scanner for Unified Diff Patches
# ---------------------------------------------------------------------------
class ASTSecurityScanner:
    """Static AST security scanner for LLM-generated solution and test patches."""

    BLOCKED_IMPORTS: frozenset[str] = frozenset({
        "os",
        "subprocess",
        "shutil",
        "socket",
        "ctypes",
        "pickle",
        "marshal",
        "importlib",
        "urllib",
        "http",
        "requests",
        "ftplib",
        "telnetlib",
        "pty",
        "commands",
    })

    BLOCKED_CALLS: frozenset[str] = frozenset({
        "eval",
        "exec",
        "compile",
        "__import__",
    })

    DUNDER_REFLECTION_CALLS: frozenset[str] = frozenset({
        "getattr",
        "setattr",
        "delattr",
    })

    BLOCKED_ESCAPE_ATTRS: frozenset[str] = frozenset({
        "__subclasses__",
        "__globals__",
        "__builtins__",
        "__code__",
        "__bases__",
    })

    WRITE_MODES: frozenset[str] = frozenset({"w", "a", "x", "+"})

    @staticmethod
    def _extract_file_added_blocks(patch_text: str) -> List[Tuple[str, str]]:
        """Extract (target_rel_path, added_python_code) pairs from a unified diff."""
        if not patch_text:
            return []

        blocks: List[Tuple[str, List[str]]] = []
        current_path: Optional[str] = None
        current_lines: List[str] = []

        for line in patch_text.splitlines():
            if line.startswith("+++ "):
                if current_path is not None and current_lines:
                    blocks.append((current_path, current_lines))
                raw = line[4:].strip()
                if raw.startswith("b/"):
                    raw = raw[2:]
                current_path = raw
                current_lines = []
            elif line.startswith("--- ") or line.startswith("@@") or line.startswith("diff ") or line.startswith("index "):
                continue
            elif line.startswith("+") and not line.startswith("+++"):
                if current_path is None:
                    current_path = "<patch>.py"
                current_lines.append(line[1:])

        if current_path is not None and current_lines:
            blocks.append((current_path, current_lines))

        return [(path, "\n".join(lines) + "\n") for path, lines in blocks]

    @staticmethod
    def _collect_existing_imports(file_path: Path) -> Set[str]:
        """Collect root module names already imported by an existing target file."""
        if not file_path.exists() or not file_path.is_file():
            return set()
        try:
            tree = ast.parse(file_path.read_text(encoding="utf-8"), filename=str(file_path))
        except Exception:
            return set()
        imports: Set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.add(alias.name.split(".", 1)[0])
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module.split(".", 1)[0])
        return imports

    @staticmethod
    def _parse_snippet_ast(code: str, filename: str) -> ast.AST:
        """Parse a Python code snippet, dedenting or wrapping partial method hunks."""
        try:
            return ast.parse(code, filename=filename)
        except IndentationError:
            dedented = textwrap.dedent(code)
            try:
                return ast.parse(dedented, filename=filename)
            except IndentationError:
                wrapped = "class _PatchScope:\n" + textwrap.indent(dedented, "    ")
                return ast.parse(wrapped, filename=filename)

    def scan_source(
        self,
        source: str,
        filename: str = "<patch>.py",
        allowed_existing_imports: Optional[Set[str]] = None,
    ) -> List[str]:
        """Scan Python source code and return a list of security violations."""
        if not source or not source.strip():
            return []

        if "\x00" in source:
            return [f"{filename}: NUL byte detected in source."]

        try:
            tree = self._parse_snippet_ast(source, filename)
        except SyntaxError as exc:
            return [f"{filename}: SyntaxError during Gate 0 AST scan: {exc}"]

        existing = allowed_existing_imports or set()
        violations: List[str] = []

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root_mod = alias.name.split(".", 1)[0]
                    if root_mod in self.BLOCKED_IMPORTS and root_mod not in existing:
                        violations.append(
                            f"{filename}: Blocked import '{alias.name}' (line {getattr(node, 'lineno', '?')})."
                        )

            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    root_mod = node.module.split(".", 1)[0]
                    if root_mod in self.BLOCKED_IMPORTS and root_mod not in existing:
                        violations.append(
                            f"{filename}: Blocked import from '{node.module}' (line {getattr(node, 'lineno', '?')})."
                        )

            elif isinstance(node, ast.Attribute):
                if node.attr in self.BLOCKED_ESCAPE_ATTRS:
                    violations.append(
                        f"{filename}: Blocked attribute escape '.{node.attr}' (line {getattr(node, 'lineno', '?')})."
                    )

            elif isinstance(node, ast.Call):
                func = node.func
                if isinstance(func, ast.Name):
                    if func.id in self.BLOCKED_CALLS:
                        violations.append(
                            f"{filename}: Blocked builtin call '{func.id}()' (line {getattr(node, 'lineno', '?')})."
                        )
                    elif func.id in self.DUNDER_REFLECTION_CALLS and len(node.args) >= 2:
                        attr_arg = node.args[1]
                        if (
                            isinstance(attr_arg, ast.Constant)
                            and isinstance(attr_arg.value, str)
                            and attr_arg.value.startswith("__")
                            and attr_arg.value.endswith("__")
                        ):
                            violations.append(
                                f"{filename}: Blocked dunder {func.id}(..., {attr_arg.value!r}) (line {getattr(node, 'lineno', '?')})."
                            )
                    elif func.id == "open":
                        mode_node = node.args[1] if len(node.args) >= 2 else None
                        if mode_node is None:
                            for kw in node.keywords:
                                if kw.arg == "mode":
                                    mode_node = kw.value
                                    break
                        if isinstance(mode_node, ast.Constant) and isinstance(mode_node.value, str):
                            if any(ch in mode_node.value for ch in self.WRITE_MODES):
                                violations.append(
                                    f"{filename}: Blocked open(..., mode={mode_node.value!r}) write/append mode (line {getattr(node, 'lineno', '?')})."
                                )

        return violations

    def scan_patch(self, patch_text: str, repo_path: Optional[Path] = None) -> Tuple[bool, List[str]]:
        """Scan all added Python code in a unified diff patch."""
        all_violations: List[str] = []
        blocks = self._extract_file_added_blocks(patch_text)

        for rel_path, added_code in blocks:
            if not rel_path.endswith(".py"):
                continue
            allowed_existing: Set[str] = set()
            orig_file = Path(repo_path) / rel_path if repo_path is not None else None
            if orig_file is not None and orig_file.exists():
                allowed_existing = self._collect_existing_imports(orig_file)
                try:
                    self._parse_snippet_ast(added_code, rel_path)
                except SyntaxError:
                    # Partial hunk (e.g. multi-line signature or indented branch):
                    # verify the patched file parses cleanly and diff security violations.
                    from click_bench.sandbox import _apply_unified_diff_in_memory

                    orig_src = orig_file.read_text(encoding="utf-8")
                    patched_src = _apply_unified_diff_in_memory(orig_src, patch_text, target_file=rel_path)
                    orig_v = {
                        re.sub(r" \(line [^)]+\)\.", ".", v)
                        for v in self.scan_source(orig_src, filename=rel_path, allowed_existing_imports=allowed_existing)
                    }
                    patched_v = self.scan_source(patched_src, filename=rel_path, allowed_existing_imports=allowed_existing)
                    all_violations.extend(
                        v for v in patched_v if re.sub(r" \(line [^)]+\)\.", ".", v) not in orig_v
                    )
                    continue
            all_violations.extend(
                self.scan_source(
                    added_code,
                    filename=rel_path,
                    allowed_existing_imports=allowed_existing,
                )
            )

        return (len(all_violations) == 0, all_violations)

    def scan_patches(
        self,
        patches: Iterable[str],
        repo_path: Optional[Path] = None,
    ) -> Dict[str, Any]:
        """Scan multiple patches (e.g. solution.patch + test.patch) and return Gate 0 summary."""
        violations: List[str] = []
        for patch_text in patches:
            _, patch_violations = self.scan_patch(patch_text, repo_path=repo_path)
            violations.extend(patch_violations)
        return {
            "passed": len(violations) == 0,
            "violations": violations,
        }

