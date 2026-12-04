#!/usr/bin/env python3
"""OmniRoute に、.env の鍵からプロバイダの接続を登録する（標準ライブラリだけ。冪等）。

やること
- INITIAL_PASSWORD で管理 API にログインし、いまある接続とノードを読む
- 下の PROVIDERS にある変数が .env に入っていて、そのプロバイダの接続がまだ無ければ、POST /api/providers で足す
- NODES（OpenAI 互換のカスタムノード）も同じ。ノードが無ければ POST /api/provider-nodes で作り、鍵を接続に登録する
- 既にある接続は触らない（鍵を入れ替えるときはダッシュボードで消してから、もう一度流す）

鍵は表示しない。--apply を付けないときは、何をするかだけ表示する（既定は何も書かない）。
    python3 scripts/provision.py            # 計画だけ
    python3 scripts/provision.py --apply    # 登録する
Google AI Pro（Antigravity / Gemini CLI の OAuth）はここでは扱わない（README の「Google AI Pro について」）。
"""
import http.cookiejar
import json
import os
import re
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# (OmniRoute のプロバイダ ID, .env の変数名, 接続の表示名)
PROVIDERS = [
    ("deepseek", "DEEPSEEK_API_KEY", "DeepSeek"),
    ("openrouter", "OPENROUTER_API_KEY", "OpenRouter"),
    ("opencode-go", "OPENCODE_GO_API_KEY", "OpenCode Go"),
    ("gemini", "GEMINI_API_KEY", "Gemini (Google AI Studio)"),
    ("nvidia", "NVIDIA_API_KEY", "NVIDIA NIM"),
    ("huggingface", "HF_TOKEN", "HuggingFace"),
]

# OpenAI 互換のカスタムノード。ノードの ID は openai-compatible-<apiType>-<providerIdSuffix>
NODES = [
    {
        "suffix": "sarashina",
        "name": "Sarashina",
        "prefix": "sarashina",
        "apiType": "chat",
        "baseUrl": "https://api.sarashina.ai/v1",
        "env": "SARASHINA_API_KEY",
        # カスタムノードはモデルを自動で取り込まないので、公式の一覧（docs.sarashina.ai/models）のチャット用を足す。
        # sarashina3-guard は安全性の判定専用なので入れない
        "models": ["sarashina3.2-mini-thinking", "sarashina3.2v-nano-thinking", "sarashina3-nano"],
    },
]


def read_env(path):
    env = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            m = re.match(r"\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)=(.*)$", line.rstrip("\n"))
            if m:
                v = m.group(2).strip()
                if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
                    v = v[1:-1]
                env[m.group(1)] = v
    return env


class Api:
    def __init__(self, base):
        self.base = base
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        )

    def call(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method)
        req.add_header("Content-Type", "application/json")
        try:
            with self.opener.open(req, timeout=60) as r:
                raw = r.read()
                return r.status, (json.loads(raw) if raw else {})
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                return e.code, json.loads(raw)
            except Exception:
                return e.code, {"raw": raw[:200].decode("utf-8", "replace")}


def redact(obj, secrets):
    s = json.dumps(obj, ensure_ascii=False)
    for sec in secrets:
        if sec:
            s = s.replace(sec, "<redacted>")
    return s[:300]


def main():
    apply = "--apply" in sys.argv[1:]
    env = read_env(os.path.join(HERE, ".env"))
    secrets = [env.get(k, "") for k in env if k.endswith("_KEY") or k.endswith("_PASSWORD") or k.endswith("_SECRET")]
    api = Api(f"http://127.0.0.1:{env.get('DASHBOARD_PORT', '20128')}")
    code, _ = api.call("POST", "/api/auth/login", {"password": env.get("INITIAL_PASSWORD", "")})
    if code != 200:
        print(f"login failed: HTTP {code}")
        return 1
    code, body = api.call("GET", "/api/providers")
    have = {c.get("provider") for c in body.get("connections", [])} if code == 200 else None
    code2, nbody = api.call("GET", "/api/provider-nodes")
    nodes = {n.get("id") for n in nbody.get("nodes", [])} if code2 == 200 else None
    if have is None or nodes is None:
        print(f"list failed: providers HTTP {code}, nodes HTTP {code2}")
        return 1
    status = 0
    for pid, var, label in PROVIDERS:
        if pid in have:
            print(f"{pid}: 接続あり（触らない）")
        elif not env.get(var):
            print(f"{pid}: .env に {var} が無い")
        elif not apply:
            print(f"{pid}: 登録する予定（{var}）")
        else:
            c, b = api.call("POST", "/api/providers", {"provider": pid, "apiKey": env[var], "name": label})
            ok = c in (200, 201)
            status |= 0 if ok else 1
            print(f"{pid}: {'登録した' if ok else '失敗'} HTTP {c}" + ("" if ok else " " + redact(b, secrets)))
    for n in NODES:
        nid = f"openai-compatible-{n['apiType']}-{n['suffix']}"
        if nid not in nodes:
            if not apply:
                print(f"{nid}: ノードを作る予定（{n['baseUrl']}）")
            else:
                c, b = api.call("POST", "/api/provider-nodes", {
                    "name": n["name"], "prefix": n["prefix"], "apiType": n["apiType"],
                    "baseUrl": n["baseUrl"], "providerIdSuffix": n["suffix"],
                })
                ok = c in (200, 201)
                status |= 0 if ok else 1
                print(f"{nid}: ノード{'を作った' if ok else 'の作成に失敗'} HTTP {c}" + ("" if ok else " " + redact(b, secrets)))
                if not ok:
                    continue
        else:
            print(f"{nid}: ノードあり")
        if nid in have:
            print(f"{nid}: 接続あり（触らない）")
        elif not env.get(n["env"]):
            print(f"{nid}: .env に {n['env']} が無い")
        elif not apply:
            print(f"{nid}: 接続を登録する予定（{n['env']}）")
        else:
            c, b = api.call("POST", "/api/providers", {"provider": nid, "apiKey": env[n["env"]], "name": n["name"]})
            ok = c in (200, 201)
            status |= 0 if ok else 1
            print(f"{nid}: 接続{'を登録した' if ok else 'の登録に失敗'} HTTP {c}" + ("" if ok else " " + redact(b, secrets)))
        # モデル（カスタムモデルとして登録）
        c, mb = api.call("GET", f"/api/provider-models?provider={nid}")
        raw = mb.get("models", mb) if isinstance(mb, dict) else mb
        known = set()
        for m in raw if isinstance(raw, list) else []:
            if isinstance(m, dict):
                known.add(str(m.get("id") or m.get("modelId") or ""))
        for mid in n.get("models", []):
            if mid in known or f"{n['prefix']}/{mid}" in known:
                print(f"{nid}: モデル {mid} あり")
            elif not apply:
                print(f"{nid}: モデル {mid} を足す予定")
            else:
                c, b = api.call("POST", "/api/provider-models", {"provider": nid, "modelId": mid, "modelName": mid})
                ok = c in (200, 201)
                status |= 0 if ok else 1
                print(f"{nid}: モデル {mid} {'を足した' if ok else 'の追加に失敗'} HTTP {c}" + ("" if ok else " " + redact(b, secrets)))
    return status


if __name__ == "__main__":
    sys.exit(main())
