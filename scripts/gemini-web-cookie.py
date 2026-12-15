#!/usr/bin/env python3
"""gemini-web の接続に、Chrome のプロファイルの Google のセッションのクッキーを入れる（標準ライブラリだけ）。

~/opt/chrome-devtools-mcp-compose の、プロファイルを残す人の Chrome（ログイン済み）を1回だけ起こして gemini.google.com を開き、
CDP の Storage.getCookies で __Secure-1PSID、__Secure-1PSIDTS（あれば __Secure-1PSIDCC）を読み、管理 API で gemini-web の接続に登録して
接続テストを撃つ。クッキーの値は表示しない（変数の中だけを通る）。gemini-web の接続が既にあれば、--replace のときだけ消して入れ直す。

    python3 scripts/gemini-web-cookie.py <プロファイルの持ち主のメールアドレス>             # 計画だけ（クッキーの名前と有無を出す）
    python3 scripts/gemini-web-cookie.py <メールアドレス> --apply [--replace]               # 登録して接続テスト

その人の gateway の Chrome が動いているときは、同じプロファイルを2つで開かないよう起こさずに断る。
写したクッキーは、Google がセッションを切ることがある（~/opt/chrome-devtools-mcp-compose の README）。切られたら、その人の login.sh で入り直す。
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "scripts"))
from provision import Api, read_env, redact  # noqa: E402  管理 API のログインと呼び出しは provision.py と同じ

CHROME = os.path.expanduser("~/opt/chrome-devtools-mcp-compose")
IMAGE = "chrome-devtools-mcp-compose:local"
CDP_PORT = "9333"
WANT = ("__Secure-1PSID", "__Secure-1PSIDTS", "__Secure-1PSIDCC")
NODE = """
const [port] = process.argv.slice(1);
const v = await (await fetch(`http://127.0.0.1:${port}/json/version`)).json();
const ws = new WebSocket(v.webSocketDebuggerUrl);
ws.onopen = () => ws.send(JSON.stringify({id: 1, method: "Storage.getCookies"}));
ws.onmessage = (m) => {
  const d = JSON.parse(m.data);
  if (d.id !== 1) return;
  const want = new Set(%s);
  const got = (d.result?.cookies || []).filter((c) => want.has(c.name) && c.domain === ".google.com");
  process.stdout.write(JSON.stringify(Object.fromEntries(got.map((c) => [c.name, c.value]))));
  ws.close();
};
""" % json.dumps(list(WANT))


def read_cookies(email: str) -> dict:
    key = email.strip().lower()
    h = hashlib.sha256(key.encode()).hexdigest()[:16]
    prof = os.path.join(CHROME, "profiles", h)
    if not os.path.isdir(prof):
        raise SystemExit(f"プロファイルが無い: {prof}")
    busy = subprocess.run(["docker", "ps", "-q", "--filter", f"label=chrome-devtools-mcp.user={h[:8]}"],
                          capture_output=True, text=True, check=False).stdout.strip()
    if busy:
        raise SystemExit(f"その人の Chrome が動いている（{busy}）ので起こさない。止まってから撃ち直す")
    name = f"chrome-cookie-{h[:8]}"
    args = ["docker", "run", "-i", "--rm", "--init", "--name", name, "--memory", "2g", "--pids-limit", "512",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--label", "chrome-devtools-mcp.owner=login", "--label", f"chrome-devtools-mcp.user={h[:8]}",
            "--mount", f"type=bind,source={prof},target=/home/node/chrome-profile", "-e", "CHROME_PROFILE_DIR=/home/node/chrome-profile",
            "-e", f"CDP_PORT={CDP_PORT}",
            IMAGE, "--headless", "--chromeArg=--no-sandbox", "--no-usage-statistics", "--no-performance-crux"]
    p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    n = 0

    def call(method: str, params: dict | None = None, notify: bool = False) -> dict:
        nonlocal n
        msg: dict = {"jsonrpc": "2.0", "method": method, **({"params": params} if params is not None else {})}
        if not notify:
            n += 1
            msg["id"] = n
        p.stdin.write(json.dumps(msg) + "\n")
        p.stdin.flush()
        while not notify:
            line = p.stdout.readline()
            if not line:
                raise RuntimeError("MCP が閉じた")
            d = json.loads(line)
            if d.get("id") == n:
                return d
        return {}

    try:
        call("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "gemini-web-cookie", "version": "0"}})
        call("notifications/initialized", notify=True)
        call("tools/call", {"name": "new_page", "arguments": {"url": "https://gemini.google.com/app"}})
        time.sleep(6)  # 開いたときに __Secure-1PSIDTS などが書き直される
        r = subprocess.run(["docker", "exec", name, "node", "--input-type=module", "-e", NODE, CDP_PORT],
                           capture_output=True, text=True, timeout=60, check=False)
        if r.returncode != 0:
            raise SystemExit(f"CDP でクッキーが読めない（終了 {r.returncode}）")
        return json.loads(r.stdout or "{}")
    finally:
        p.stdin.close()
        p.wait(timeout=60)


def main() -> int:
    argv = sys.argv[1:]
    emails = [a for a in argv if not a.startswith("--")]
    if len(emails) != 1:
        print(__doc__)
        return 2
    apply, replace = "--apply" in argv, "--replace" in argv
    cookies = read_cookies(emails[0])
    print("読めたクッキー:", "、".join(f"{k}（{'あり' if k in cookies else '無し'}）" for k in WANT))
    if "__Secure-1PSID" not in cookies:
        print("__Secure-1PSID が無いので登録しない（その人のプロファイルが Google にログインしていない）")
        return 1
    header = "; ".join(f"{k}={cookies[k]}" for k in WANT if k in cookies)
    env = read_env(os.path.join(HERE, ".env"))
    secrets = [*cookies.values(), env.get("INITIAL_PASSWORD", "")]
    api = Api(f"http://127.0.0.1:{env.get('DASHBOARD_PORT', '20128')}")
    code, _ = api.call("POST", "/api/auth/login", {"password": env.get("INITIAL_PASSWORD", "")})
    if code != 200:
        print(f"管理 API にログインできない: HTTP {code}")
        return 1
    code, body = api.call("GET", "/api/providers")
    conns = body.get("connections", body if isinstance(body, list) else [])
    mine = [c for c in conns if isinstance(c, dict) and c.get("provider") == "gemini-web"]
    if mine and not replace:
        print(f"gemini-web の接続が既に {len(mine)} 本ある（入れ直すなら --replace）")
        return 0
    if not apply:
        print("計画: gemini-web の接続を" + ("消して入れ直す" if mine else "足す") + "（--apply で当てる）")
        return 0
    for c in mine:
        dc, db = api.call("DELETE", f"/api/providers/{c.get('id')}")
        print("前の接続を消した" if dc in (200, 204) else f"前の接続が消せない: HTTP {dc} {redact(db, secrets)}")
    code, body = api.call("POST", "/api/providers", {"provider": "gemini-web", "apiKey": header, "name": "Gemini Web"})
    if code not in (200, 201):
        print(f"登録できない: HTTP {code} {redact(body, secrets)}")
        return 1
    cid = (body.get("connection") or body).get("id")
    print(f"登録した（接続 {cid}）")
    tc, tb = api.call("POST", f"/api/providers/{cid}/test")
    print(f"接続テスト: HTTP {tc} {redact(tb, secrets)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
