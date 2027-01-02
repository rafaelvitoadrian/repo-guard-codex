"""Uji interaksi dan pengukuran WSGI di loopback, hanya dengan data sintetis."""

from contextlib import contextmanager
from pathlib import Path
import os
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from wsgiref.simple_server import make_server

from playwright.sync_api import sync_playwright
from prepare import prepare

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "plugins/repo-guard/skills/review-repo/scripts"
sys.path.insert(0, str(SCRIPTS))
from repo_guard.organization import application


@contextmanager
def serve():
    def authenticated(environ, respond):
        environ["REMOTE_USER"] = "qa"
        return application(environ, respond)

    with make_server("127.0.0.1", 0, authenticated) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/"
        finally:
            server.shutdown()
            thread.join(timeout=3)


def main(temp, output):
    cfg = temp / "projects.json"
    os.environ["REPO_GUARD_DASHBOARD"] = str(cfg)
    projects = {
        name: {
            "root": str(temp / name),
            "readers": ["qa"],
            "days": 1,
            "metrics": name == "Pustaka",
        }
        for name in ("Pustaka", "Katalog")
    }
    cfg.write_text(json.dumps(projects))
    for project in projects:
        work = temp / project
        prepare(work)
        if project == "Katalog":
            (work / "empty.json").write_text("[]")
            subprocess.check_call(["git", "add", "empty.json"], cwd=work)
            subprocess.check_call(
                [
                    "git",
                    "-c",
                    "user.name=Demo",
                    "-c",
                    "user.email=demo@example.org",
                    "commit",
                    "-qm",
                    "Laporan kosong",
                ],
                cwd=work,
            )
        for command in (
            ["triage", "reports" if project == "Pustaka" else "empty.json"],
            ["organization", cfg, project, "--sync", "latest"],
        ):
            subprocess.check_call(
                [sys.executable, "-IB", SCRIPTS / "guard.py", *command], cwd=work
            )
    with serve() as url, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        for theme, width in (("light", 1200), ("dark", 360)):
            page = browser.new_page(
                viewport=dict(width=width, height=920),
                color_scheme=theme,
                reduced_motion="reduce",
            )
            page.set_default_timeout(5000)
            start = time.monotonic()
            page.goto(url)
            assert page.locator("article").count() == 2
            print(
                "Chromium",
                browser.version,
                theme,
                "muat (detik)",
                round(time.monotonic() - start, 3),
            )
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.screenshot(path=str(output / f"org-{theme}.png"), full_page=True)
            page.keyboard.press("Tab")
            assert page.locator("select:focus").get_attribute("name") == "project"
            page.get_by_label("Proyek").select_option("Katalog")
            page.get_by_role("button").click()
            page.wait_for_url("**/?project=Katalog*")
            assert page.locator("article").count() == 1
            page.get_by_label("Status").select_option("needs-review")
            page.get_by_role("button").click()
            page.wait_for_url("**/*status=needs-review")
            assert page.locator("article").count() == 0
            page.get_by_role("link", name="Atur ulang").click()
            page.wait_for_url(lambda current: current.rstrip("?") == url)
            page.get_by_label("Status").select_option("needs-review")
            page.get_by_role("button").click()
            page.wait_for_url("**/*status=needs-review")
            assert page.locator("article").count() == 1
            page.get_by_role("link", name="Lihat laporan Pustaka").click()
            page.wait_for_url("**/?report=Pustaka*")
            assert len(page.locator("code").inner_text()) == 40
            page.get_by_role("link", name="Semua proyek").click()
            page.wait_for_url(lambda current: current.rstrip("?") == url)
            page.close()
        projects["Pustaka"]["readers"] = []
        cfg.write_text(json.dumps(projects))
        page = browser.new_page()
        page.goto(url)
        assert "Pustaka" not in page.content() and page.locator("aside").count() == 0
        cfg.write_text("{}c")
        assert page.reload().status == 503
        assert "Katalog" not in page.content()
        browser.close()
    print("PASS dua proyek, filter, keyboard, detail, pencabutan, galat")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        main(Path(folder).resolve(), Path(sys.argv[1]))
