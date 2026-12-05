#!/usr/bin/env python3
"""Headless Chromium UI & layout verification for the public/ static workbench."""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import re
import socketserver
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

ROOT = Path(__file__).resolve().parent.parent
VIEWPORTS: Tuple[Tuple[int, int], ...] = ((1280, 800), (1440, 900), (390, 844))


def _load_csp_header(public_dir: Path) -> str:
    headers_file = public_dir / "_headers"
    if not headers_file.is_file():
        return "default-src 'self'; script-src 'self'; style-src 'self'; object-src 'none'"
    for line in headers_file.read_text(encoding="utf-8").splitlines():
        if line.strip().lower().startswith("content-security-policy:"):
            return line.split(":", 1)[1].strip()
    return "default-src 'self'; script-src 'self'; style-src 'self'; object-src 'none'"


class _QuietCSPStaticHandler(http.server.SimpleHTTPRequestHandler):
    csp_value: str = ""

    def end_headers(self) -> None:
        if self.csp_value:
            self.send_header("Content-Security-Policy", self.csp_value)
        super().end_headers()

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return


class _ReusableTCPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def _start_server(public_dir: Path, port: int) -> Tuple[_ReusableTCPServer, threading.Thread]:
    csp = _load_csp_header(public_dir)

    class _BoundHandler(_QuietCSPStaticHandler):
        csp_value = csp

    handler = functools.partial(_BoundHandler, directory=str(public_dir))
    httpd = _ReusableTCPServer(("127.0.0.1", port), handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd, thread


def run_ui_checks(
    public_dir: Path,
    screenshots_dir: Path,
    port: int = 8788,
) -> Dict[str, Any]:
    from playwright.sync_api import sync_playwright

    screenshots_dir.mkdir(parents=True, exist_ok=True)
    httpd, _ = _start_server(public_dir, port)
    base_url = f"http://127.0.0.1:{port}/"
    results: Dict[str, Any] = {"url": base_url, "viewports": [], "failures": []}

    try:
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(headless=True)
            except Exception:
                chrome_bin = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
                if chrome_bin.is_file():
                    browser = p.chromium.launch(headless=True, executable_path=str(chrome_bin))
                else:
                    raise
            try:
                for width, height in VIEWPORTS:
                    context = browser.new_context(viewport={"width": width, "height": height})
                    page = context.new_page()
                    console_errors: List[str] = []
                    page_errors: List[str] = []
                    failed_requests: List[str] = []

                    page.add_init_script(
                        """
                        window.__cspViolations = [];
                        document.addEventListener('securitypolicyviolation', (e) => {
                          window.__cspViolations.push({
                            violatedDirective: e.violatedDirective,
                            blockedURI: e.blockedURI,
                          });
                        });
                        """
                    )
                    page.on(
                        "console",
                        lambda msg: console_errors.append(msg.text) if msg.type == "error" else None,
                    )
                    page.on("pageerror", lambda err: page_errors.append(str(err)))
                    page.on(
                        "requestfailed",
                        lambda req: failed_requests.append(f"{req.url}: {req.failure}"),
                    )

                    page.goto(base_url, wait_until="networkidle")
                    page.wait_for_function(
                        """() => {
                            const el = document.getElementById('kpi-validity-headline');
                            return el && !el.textContent.includes('Loading');
                        }""",
                        timeout=10000,
                    )

                    forbidden_scope = "line-" + "scoped"
                    initial_text = page.evaluate("() => document.body.innerText")
                    if forbidden_scope in initial_text.lower():
                        results["failures"].append(f"{width}x{height}: '{forbidden_scope}' found on initial view")

                    page.click('button[data-tab="leaderboard"]')
                    page.wait_for_selector('#panel-leaderboard:not([hidden])', timeout=5000)
                    page.wait_for_timeout(350)

                    shot_path = screenshots_dir / f"leaderboard_{width}x{height}.png"
                    page.screenshot(path=str(shot_path), full_page=True)

                    metrics = page.evaluate(
                        """() => {
                            const docScrollW = document.documentElement.scrollWidth;
                            const innerW = window.innerWidth;
                            const bodyText = document.body.innerText || '';
                            const cspViolations = window.__cspViolations || [];
                            const wrappers = Array.from(document.querySelectorAll('#panel-leaderboard .table-scroll-wrapper')).map((w) => {
                              const id = w.id || '';
                              const hint = id ? document.querySelector(`[data-scroll-hint-for="${id}"]`) : null;
                              const hintStyle = hint ? window.getComputedStyle(hint) : null;
                              const hintVisible = Boolean(
                                hint && !hint.hidden && hintStyle && hintStyle.display !== 'none' && hint.offsetWidth > 0
                              );
                              const rect = w.getBoundingClientRect();
                              return {
                                id,
                                scrollWidth: w.scrollWidth,
                                clientWidth: w.clientWidth,
                                overflows: w.scrollWidth > w.clientWidth + 2,
                                hintVisible,
                                hasOverflowClass: w.classList.contains('has-horizontal-overflow'),
                                rectRight: Math.round(rect.right),
                              };
                            });
                            const tierHeaders = Array.from(document.querySelectorAll('#model-tier-heatmap thead th')).map((th) => {
                              const r = th.getBoundingClientRect();
                              const wrapR = document.getElementById('model-tier-heatmap').getBoundingClientRect();
                              return {
                                text: th.textContent.trim(),
                                visibleInContainer: r.right <= wrapR.right + 2 && r.width > 0,
                              };
                            });
                            const stickyCheck = (() => {
                              const th = document.querySelector('#leaderboard-scroll-wrap thead th:first-child');
                              const td = document.querySelector('#leaderboard-scroll-wrap tbody td:first-child');
                              return {
                                thPos: th ? window.getComputedStyle(th).position : null,
                                tdPos: td ? window.getComputedStyle(td).position : null,
                              };
                            })();
                            return {
                              docScrollW,
                              innerW,
                              hasLineScoped: new RegExp("line-" + "scoped", "i").test(bodyText),
                              cspViolations,
                              wrappers,
                              tierHeaders,
                              stickyCheck,
                            };
                        }"""
                    )

                    vp_failures: List[str] = []
                    if metrics["docScrollW"] > metrics["innerW"]:
                        vp_failures.append(
                            f"Horizontal body overflow: docScrollW={metrics['docScrollW']} > innerW={metrics['innerW']}"
                        )
                    if console_errors:
                        vp_failures.append(f"Console errors: {console_errors}")
                    if page_errors:
                        vp_failures.append(f"Page errors: {page_errors}")
                    if failed_requests:
                        vp_failures.append(f"Failed requests: {failed_requests}")
                    if metrics["cspViolations"]:
                        vp_failures.append(f"CSP violations: {metrics['cspViolations']}")
                    if metrics["hasLineScoped"]:
                        vp_failures.append(f"Found forbidden '{forbidden_scope}' text in rendered leaderboard DOM")
                    if metrics["stickyCheck"]["thPos"] != "sticky" or metrics["stickyCheck"]["tdPos"] != "sticky":
                        vp_failures.append(f"Leaderboard Model ID column not sticky: {metrics['stickyCheck']}")

                    overflowing_wrappers = [w for w in metrics["wrappers"] if w["overflows"]]
                    if not overflowing_wrappers:
                        vp_failures.append("Expected at least the wide leaderboard table to report scrollable overflow")
                    for w in overflowing_wrappers:
                        if not w["hintVisible"] or not w["hasOverflowClass"]:
                            vp_failures.append(f"Overflowing table {w['id']} missing visible scroll hint: {w}")

                    if width >= 1280:
                        hidden_tiers = [th for th in metrics["tierHeaders"] if not th["visibleInContainer"]]
                        hm_wrap = next((w for w in metrics["wrappers"] if w["id"] == "model-tier-heatmap"), None)
                        if hidden_tiers and not (hm_wrap and hm_wrap["hintVisible"]):
                            vp_failures.append(
                                f"Tier columns clipped without visible scroll hint at {width}px: {hidden_tiers}"
                            )

                    results["failures"].extend([f"{width}x{height}: {msg}" for msg in vp_failures])
                    results["viewports"].append(
                        {
                            "viewport": f"{width}x{height}",
                            "screenshot": str(shot_path.relative_to(ROOT)),
                            "docScrollW": metrics["docScrollW"],
                            "innerW": metrics["innerW"],
                            "consoleErrors": len(console_errors),
                            "cspViolations": len(metrics["cspViolations"]),
                            "wrappers": metrics["wrappers"],
                            "stickyCheck": metrics["stickyCheck"],
                            "tierHeadersVisibleCount": sum(1 for t in metrics["tierHeaders"] if t["visibleInContainer"]),
                            "tierHeadersTotal": len(metrics["tierHeaders"]),
                            "passed": len(vp_failures) == 0,
                        }
                    )
                    context.close()
            finally:
                browser.close()
    finally:
        httpd.shutdown()
        httpd.server_close()

    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify rendered static UI in Playwright Chromium across 3 viewports.")
    parser.add_argument("--port", type=int, default=8788, help="Local port to serve public/ (default: 8788)")
    parser.add_argument("--public-dir", type=Path, default=ROOT / "public", help="Static bundle directory")
    parser.add_argument(
        "--screenshots-dir",
        type=Path,
        default=ROOT / "artifacts" / "ui_checks",
        help="Directory for viewport screenshots",
    )
    args = parser.parse_args()

    res = run_ui_checks(args.public_dir, args.screenshots_dir, port=args.port)
    print(json.dumps(res, indent=2))
    if res["failures"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
