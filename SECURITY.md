# Security Policy — click-bench-gen

## Defense-in-Depth Architecture

1. **Strict `'self'`-Only Content Security Policy (`public/_headers`):**
   - `Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'none'; frame-ancestors 'none'; upgrade-insecure-requests`
   - Zero `'unsafe-inline'`, zero `'unsafe-eval'`, and zero inline `<script>` / `<style>` blocks or attributes in `public/index.html`.
   - `diff2html.min.js` and `diff2html.min.css` (`v3.4.56`) are self-hosted in `public/vendor/` with zero external CDN requests.
   - Enforces `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Cross-Origin-Opener-Policy: same-origin`, `Cross-Origin-Resource-Policy: same-origin`, and HSTS `preload`.
2. **Pre-Sandbox AST Security Gate (`Gate 0: ASTSecurityScanner`):**
   - Scans candidate patches before container execution, blocking unsafe imports (`os`, `subprocess`, `shutil`, `socket`, `ctypes`, `pickle`, `importlib`, `urllib`, `http`, `requests`, `pty`), dynamic execution (`eval`, `exec`, `compile`, `__import__`), write-mode `open()`, and dunder reflection escapes.
3. **Harbor Container Anti-Cheating & Isolation:**
   - Every task `environment/Dockerfile` uses a single-commit shallow fetch followed by `rm -rf .git` so agents cannot inspect future commits.
   - `task.toml` enforces `[verifier] environment_mode = "separate"`.
4. **Archive Integrity & Zip-Slip Protection (`scripts/build_static.py`):**
   - Rejects symlinks, `..` traversal, leading `/`, and backslashes before writing `public/harbor_click_benchmark.zip`.
   - Verifies `ZipFile.testzip() is None` and publishes deterministic `public/SHA256SUMS.txt`.
5. **DOM XSS Prevention (`public/app.js`):**
   - Validates `task_id` against `^task_[a-zA-Z0-9_-]+$` and escapes dynamic strings with `escapeHtml()`.

## Reporting a Vulnerability
Please report security issues privately via GitHub Security Advisories on `rohanjha48/click-bench-gen`.
