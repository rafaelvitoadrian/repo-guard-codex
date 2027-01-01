"""Codex app-server plus a local Chromium MCP Apps host harness. No turn/start."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / "plugins/repo-guard/skills/review-repo/scripts/guard.py"
HOST = """<iframe title="Repo Guard" style="width:100%;height:100vh;border:none"></iframe>
<style>body{margin:0}</style>
<script>
window.addEventListener('message',async e=>{
 const msg=e.data;if(e.source!==frames[0]||!msg.method||!msg.id)return;
 const result=msg.method==="ui/initialize"?{protocolVersion:msg.params.protocolVersion,hostInfo:{name:"qa",version:"1"},hostCapabilities:{serverTools:{}},hostContext:{}}:await window.tool(msg.params);
 e.source.postMessage({jsonrpc:"2.0",id:msg.id,result},"*");
});
</script>"""


@contextmanager
def app(cwd, env):
    p = subprocess.Popen(
        ["codex", "app-server"],
        cwd=cwd,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    seq = 0

    def rpc(method, params):
        nonlocal seq
        seq += 1
        p.stdin.write(
            json.dumps({"id": seq, "method": method, "params": params}) + "\n"
        )
        p.stdin.flush()
        for line in p.stdout:
            msg = json.loads(line)
            if msg.get("id") != seq:
                continue
            if "error" in msg:
                raise RuntimeError("Codex rejected " + method)
            return msg["result"]
        raise RuntimeError("Codex stopped")

    try:
        rpc(
            "initialize",
            {
                "clientInfo": {"name": "guard_qa", "version": "1.0"},
                "capabilities": {"experimentalApi": True},
            },
        )
        p.stdin.write('{"method":"initialized"}\n')
        p.stdin.flush()
        yield rpc
    finally:
        p.terminate()
        try:
            p.wait(timeout=8)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()


def run(base, shot):
    home = base / "user"
    (home / ".codex").mkdir(parents=True)
    env = {
        "HOME": str(home),
        "CODEX_HOME": str(home / ".codex"),
        "PATH": os.environ["PATH"],
        "LANG": "C.UTF-8",
    }
    demo = base / "demo"

    def command(*args, cwd=demo):
        return subprocess.check_output(
            args, cwd=cwd, env=env, stderr=subprocess.DEVNULL, text=True
        )

    def guard(*args):
        return command(sys.executable, "-IB", str(CLI), *args)

    command(
        sys.executable,
        "-IB",
        str(ROOT / "tests/qualification/prepare.py"),
        str(demo),
        cwd=base,
    )
    command("codex", "plugin", "marketplace", "add", str(ROOT))
    command("codex", "plugin", "add", "repo-guard@rafael-tools")
    guard(
        "triage",
        "reports/retention.sarif",
        "--source",
        "--doc",
        "POLICY.md",
        "--agents",
        "1",
        "--rounds",
        "1",
        "--budget",
        "30000",
    )
    with app(demo, env) as rpc:
        skills = rpc("skills/list", {"cwds": [str(demo)], "forceReload": True})
        assert any(
            k["name"] == "repo-guard:review-repo" and k["enabled"]
            for group in skills["data"]
            for k in group["skills"]
        )
        servers = rpc("mcpServerStatus/list", {})["data"]
        server = next(s for s in servers if s["name"] == "repo-guard")
        assert set(server["tools"]) == {
            "guard_panel",
            "guard_settings_update",
            "guard_settings_read",
            "guard_status",
        }
        tid = rpc(
            "thread/start",
            {
                "ephemeral": True,
                "cwd": str(demo),
                "sandbox": "read-only",
                "approvalPolicy": "never",
            },
        )["thread"]["id"]

        def tool(params):
            assert params["name"] in server["tools"]
            return rpc(
                "mcpServer/tool/call",
                {
                    "threadId": tid,
                    "server": "repo-guard",
                    "tool": params["name"],
                    "arguments": params.get("arguments", {}),
                },
            )

        resource = rpc(
            "mcpServer/resource/read",
            {
                "threadId": tid,
                "server": "repo-guard",
                "uri": "ui://repo-guard/review.html",
            },
        )["contents"][0]
        assert resource["mimeType"] == "text/html;profile=mcp-app"
        assert (
            tool({"name": "guard_panel"})["structuredContent"]["status"] == "unlinked"
        )
        guard("link-panel", "latest")
        data = tool({"name": "guard_panel"})["structuredContent"]
        assert data["pending"] == 1 and data["sessions"] == 0, data
        assert (
            tool({"name": "guard_settings_read"})["structuredContent"]["values"][
                "theme"
            ]
            == "auto"
        )
        print(
            "PASS Codex skill, MCP discovery, read resource, panel, user-selected run and settings"
        )
        if shot:
            from playwright.sync_api import expect, sync_playwright

            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
                page = browser.new_page(viewport={"width": 430, "height": 650})
                page.route("**/*", lambda route: route.abort())
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.expose_function("tool", tool)
                page.set_content(HOST)
                page.evaluate(
                    "html=>document.querySelector('iframe').srcdoc=html",
                    resource["text"],
                )
                frame = page.frame_locator("iframe")
                expect(frame.locator("#pending")).to_have_text("1")
                expect(frame.locator("#mode option")).to_have_count(7)
                frame.locator("#mode").select_option("5")
                expect(frame.locator("#action")).to_contain_text("triage reports")
                page.screenshot(path=str(shot))
                frame.locator("#gear").click()
                frame.locator("#theme").select_option("dark")
                frame.locator("#save").click()
                expect(frame.locator("html")).to_have_attribute("data-theme", "dark")
                assert json.loads(guard("preferences"))["theme"] == "dark"
                frame.locator("#collapse").press("Alt+Shift+g")
                expect(frame.locator("#review")).to_be_hidden()
                frame.locator("#collapse").click()
                expect(frame.locator("#review")).to_be_visible()
                page.set_viewport_size({"width": 320, "height": 590})
                assert frame.locator("body").evaluate("n=>n.scrollWidth<=n.clientWidth")
                guard("link-panel", "--disconnect")
                expect(frame.locator("#empty")).to_be_visible(timeout=9000)
                assert not errors, errors
                browser.close()
                print(
                    "PASS local Chromium harness, settings, shortcut, narrow screen, auto-refresh after disconnect"
                )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshot", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as td:
        run(Path(td), args.screenshot)
