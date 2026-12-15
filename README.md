# omniroute-compose

[OmniRoute](https://github.com/cheaper-inference/OmniRoute)（MIT、旧 diegosouzapw/OmniRoute）を立てる。
OpenAI 互換の入口（`/v1`）を1つ置いて、契約している LLM をその後ろにまとめる自前のゲートウェイ。
公式の [`docker-compose.selfhost.yml`](https://github.com/cheaper-inference/OmniRoute/blob/main/docker-compose.selfhost.yml) と
[セルフホストガイド](https://github.com/cheaper-inference/OmniRoute/blob/main/docs/getting-started/SELF_HOST_GUIDE.md) をもとに、この箱の流儀（127.0.0.1 だけ、`.env` は 600、UID 1001）に合わせた。

イメージは `cheaperinference/omniroute:3.8.54`（Docker Hub、amd64 と arm64、535MB。`.env` の `OMNIROUTE_VERSION` で変える）。

## 形

```
手元の端末 ──ssh -L──> 127.0.0.1:20128  ダッシュボードと /v1（同じ口。サーバー間の呼び出しもここ）
                       127.0.0.1:20132  ダッシュボードのリアルタイム更新（WebSocket）
```

- 待ち受けはホスト側も 127.0.0.1 だけ。外には開けていない。
- API の口（`API_PORT`、20129）はホストへ出していない。OmniRoute はこの口をコンテナの中の 127.0.0.1 にだけ束縛する（`API_HOST` の既定）ので、出してもホストからは届かない。
- 20132（ダッシュボードのリアルタイム更新）は、`LIVE_WS_HOST: "0.0.0.0"` でコンテナの中の全部の口に束縛し、ホストの 127.0.0.1:20132 から届くようにしてある（既定のままだとコンテナの中の 127.0.0.1 だけで届かない）。ホスト側の公開は 127.0.0.1 だけなので、箱の外からは届かない。
- データ（SQLite、ログ、鍵の暗号化に使う設定）は `./data`（版管理の外、700）。
- Redis の相方は付けていない（公式の compose には付いているが、`REDIS_URL` を書かなければメモリ内のレート制限で動く。ログに「Using in-memory rate limiting」と出る。1人で使うぶんには足りる）。
- コンテナは UID 1001 で動く（公式のイメージは UID 1000 の `node`。手元の `./data` が 1001 のため）。権限の警告もエラーも出ていない。
- `.env` を丸ごとは渡さない。プロバイダの鍵はコンテナの環境に入れず、`scripts/provision.py` が管理 API で登録して、`API_KEY_SECRET` で暗号化して `./data` に入れる。
- 使わない Arena のリーダーボード同期は切ってある（`ARENA_ELO_SYNC_ENABLED=false`）。

## 使い方

```sh
cd ~/opt/omniroute-compose
cp .env.example .env && chmod 600 .env     # 値を入れる
docker compose up -d
curl -s http://127.0.0.1:20128/healthz     # ok
python3 scripts/provision.py               # 登録する予定を表示するだけ
python3 scripts/provision.py --apply       # 鍵からプロバイダの接続を登録（何度流しても同じ。既にある接続は触らない）
docker compose logs -f omniroute
```

ダッシュボードは手元の端末から `ssh -L 20128:127.0.0.1:20128 -L 20132:127.0.0.1:20132 <この箱>` を張って（20132 はリアルタイム更新） http://127.0.0.1:20128 を開く。ログインのパスワードは `.env` の `INITIAL_PASSWORD`（ダッシュボードで変えたら `.env` は古くなる。`provision.py` のログインにも使うので、変えたら `.env` も合わせる）。
クライアント用の鍵（`sk-…`）はダッシュボードの API Keys で作る（鍵ごとに使えるモデルや接続を絞れる）。

## 登録してあるプロバイダ（2026-12-03）

| OmniRoute のプロバイダ | 鍵の変数（`.env`） | 呼び方 | 中継の確認 |
|---|---|---|---|
| `deepseek`（別名 `ds`） | `DEEPSEEK_API_KEY` | `deepseek/deepseek-v4-flash` ほか | 通った |
| `opencode-go` | `OPENCODE_GO_API_KEY` | `opencode-go/glm-5.3-flash` ほか | 通った（下の注意） |
| `openrouter` | `OPENROUTER_API_KEY` | `openrouter/<社>/<モデル>` | 通った（free モデルで確認） |
| `gemini`（Google AI Studio の API キー） | `GEMINI_API_KEY` | `gemini/gemini-3-flash-preview` ほか | 通った（下の注意） |
| `nvidia`（NVIDIA NIM） | `NVIDIA_API_KEY` | `nvidia/<社>/<モデル>` | 通った |
| `sarashina`（カスタムノード `openai-compatible-chat-sarashina`、公式 API 直結） | `SARASHINA_API_KEY` | `sarashina/sarashina3-nano` ほか | 通った |
| `huggingface`（別名 `hf`） | `HF_TOKEN` | `huggingface/<社>/<モデル>`（HF の綴りのとおり。`huggingface/meta-llama/llama-3.1-8b-instruct` のように小文字にすると「存在しない」になり、`Llama-3.1-8B-Instruct` なら HF に届く） | **接続テストは通ったが、推論は HF が 402（Payment Required）。OmniRoute は残高不足とみなして接続を止めた** |

`provision.py` の表（`PROVIDERS` と `NODES`）に足せば増やせる。プロバイダの ID は
[`src/shared/constants/providers/apikey/`](https://github.com/cheaper-inference/OmniRoute/tree/main/src/shared/constants/providers/apikey) の `id`。

注意：

- **OmniRoute は、402（残高不足）が返ると、黙って `nvidia/nvidia/nemotron-3.5-super-vl-120b-a12b` に差し替えて応答する**（`OMNIROUTE_EMERGENCY_FALLBACK`、既定で有効。[`.env.example`](https://github.com/cheaper-inference/OmniRoute/blob/main/.env.example) の説明）。HF の確認で実際に起きた：HF が 402 を返し、応答の `model` が NVIDIA のモデルになって 200 で返った。別のプロバイダ（別の会社）にプロンプトが渡るので、compose の `environment` に `OMNIROUTE_EMERGENCY_FALLBACK: "false"` を入れて切ってある（takano32 判断）。
- HF の残高が戻ったら、ダッシュボードで HF の接続を作り直す（OmniRoute は残高不足の接続を、直すまで使わない扱いにする）。
- **`auto` と `auto/…` は、つないだ全部のプロバイダが候補になる**（[README の Combos](https://github.com/cheaper-inference/OmniRoute#combos-the-flagship)）。課金のあるものを混ぜたくないクライアントには、鍵の側で使えるモデルを絞るか、`provider/model` で名指しするか、使うものだけを並べた combo を作る。
- `/v1/models` に出るモデルは、プランに含まれないものも出る。`opencode-go/glm-5.2` と `opencode-go/kimi-k2.7-code` は「OpenCode Go に含まれない」で 400 になった（`glm-5.3-flash` は通った）。使えるものは [OpenCode Go のコンソール](https://opencode.ai/console/go)で見る。
- `nvidia/google/gemma-4-31b-it` は 410（`model_shutdown`）、`gemini/gemini-2.5-flash` は 404（新規には提供終了）だった。一覧に出ていても使えないモデルがある。
- `gemini/gemini-3.1-flash-lite` と `gemini/gemini-3.7-flash` は Google 側の 503（高負荷）だった。設定の問題ではない。
- 鍵の変数名は、OmniRoute が決めている名前に合わせる必要は無い（`provision.py` が読んで登録する）。なお 3.8.54 のイメージには、環境変数の `{ID}_API_KEY` を直に読む機能（`OMNIROUTE_PROVIDER_ENV_KEYS`）が入っていない（main の新しい機能。イメージの中を検索して確かめた）。また `OPENCODE_API_KEY` は OmniRoute 側で予約されていて無視される。

## Sarashina は公式 API 直結

`api.sarashina.ai/v1/chat/completions` は OpenAI 互換で、OmniRoute のカスタムノード（OpenAI 互換）として直に呼べる（[Chat Completions](https://docs.sarashina.ai/api-reference/chat-completions)）。
`sarashina3.2-mini-thinking`、`sarashina3.2v-nano-thinking`、`sarashina3-nano` を入れてある（カスタムノードはモデルを自動で取り込まないので `provision.py` が足す）。`sarashina3-guard` は安全性の判定専用なので入れていない。

変換サーバー（[sarashina-compose](../sarashina-compose/README.md)）を通さないと困るのは、チャット以外の口：

- 埋め込み：公式は `task_type` が必須で、1リクエスト1件（配列不可）、ベクトルは正規化されておらず、`encoding_format` は float のみ（[Embeddings](https://docs.sarashina.ai/api-reference/embeddings)）。OpenAI の形（`task_type` 無し、配列、base64）のままでは 400 になる。変換サーバーが印から `task_type` を決め、1件ずつ送り、正規化し、base64 にも答える。
- rerank：上限は1回20件で、応答の形も Cohere／Jina と違う（[Rerank](https://docs.sarashina.ai/api-reference/rerank)）。変換サーバーが20件ずつに分け、両方の形で返す。
- 翻訳（独自の形）と音声認識・音声合成（声の名前、16kHz モノラルの WAV、文字数の上限）。

チャットも、変換サーバーが直していた違いは OmniRoute を通しても残る（公式の仕様）：特定の関数を指す `tool_choice`（オブジェクト形式）は 400、`max_completion_tokens` は非思考モデルで 8000・思考モデルで 32768 を超えると 400、`reasoning_effort` は思考モデルだけ（ほかは 400）、`content` の配列は画像対応の `sarashina3.2v-nano-thinking` だけ。
OmniRoute がこれを自動で直すかは試していない。クライアントが素直な形で送るぶんには問題なく通った（`pong` を返した）。

## Web 版の Gemini（gemini-web）

`gemini-web` は gemini.google.com のクッキー（`__Secure-1PSID`、`__Secure-1PSIDTS`、あれば `__Secure-1PSIDCC`）で、Web 版の画面を Playwright で操作して OpenAI 互換で返すプロバイダ。使うアカウントは takano32@gmail.com（takano32 判断）。

- image は Chromium 入りの `-web`（`3.8.54-web`、arm64 あり）を使う。素の image だと最初のリクエストで落ちる（コンテナの中の `docs/guides/DOCKER_GUIDE.md`）。
- `-web` の image は Chromium を `/home/node/.cache/ms-playwright` に持つが、`/home/node` が 700 で、UID 1001 で動く本体から読めない。compose の `omniroute-browsers` が起動のたびに root で名前付きボリューム `ms-playwright` へ写し、本体は `PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright` で読む（image を替えても版がそろう）。
- クッキーは `python3 scripts/gemini-web-cookie.py takano32@gmail.com --apply`（入れ直すときは `--replace`）で入れる。~/opt/chrome-devtools-mcp-compose の、その人のログイン済みの Chrome を1回だけ起こして gemini.google.com を開き、CDP で `__Secure-1PSID`、`__Secure-1PSIDTS`、`__Secure-1PSIDCC` を読んで管理 API で接続に登録し、接続テストを撃つ。値は表示しない。手で入れるときはダッシュボード（`http://127.0.0.1:20128`）の `gemini-web` の画面に貼る（一覧の表示を「全部」にすると Web セッションの欄に出る）。チャットに貼らない。
- 写したクッキーは Google がセッションを切ることがある（~/opt/chrome-devtools-mcp-compose の README）。切られたら、その人の `login.sh` で入り直してから、このスクリプトを `--replace` で撃ち直す。
- 返事はストリーミングに見せかけて、全部そろってから1回で返す。

## Google AI Pro（agy の OAuth）

**いまは使えない。**Google がこのアカウントの Antigravity を止めた（呼び出しに 403「This service has been disabled in this account for violation of Terms of Service. Please submit an appeal to continue using this product.」）。omniroute は接続を `banned`（`is_active=0`）にしていて、agy／antigravity のモデルは全部 401「All 1 connection(s) banned by upstream」になる。戻すには Google の異議申し立てのフォームを出す（出すかは takano32 が決める）。坂本さんは opencode-go に戻してある。

`agy`（Antigravity の OAuth）で Google AI Pro の枠をつないである（takano32 判断）。接続は takano32@gmail.com で、Gemini 4 の Neon・Hydrogen・Carbon（それぞれ low〜xhigh）などが一覧に入る。呼ぶときのモデル名は `antigravity/<モデル>`（例：`antigravity/gemini-4-neon-high`）。

- 接続の設定の「除外するモデル」（`excludedModels`）には、アカウント側から `gemini-4*` と `*argon*` が入り、空にしても omniroute が呼び出しのたびに書き戻す。この除外は Google 側が「このアカウントには使わせない」と返しているものなので、無視して呼ばない（無視するパッチを当てて Gemini 4 を呼び続けたあとに、アカウントが止められた）。
- いまつながっているかは、`data/storage.sqlite` の `provider_connections` で `provider='agy'` の行の `is_active` と `test_status` を読むだけで見られる（読み取り専用で開く）。
- つなぎ直すとき（takano32 がやる）：
  1. 手元の端末で `ssh -L 20128:127.0.0.1:20128 -L 20132:127.0.0.1:20132 <この箱>` を張り、http://127.0.0.1:20128 を開く。
  2. ダッシュボードにログイン → Providers → `agy`（または `antigravity`）→ Connect with OAuth → Google にログイン。
  3. projectId は自動で見つかる。
- Gemini の API キー（`gemini`、Google AI Studio の `GEMINI_API_KEY`）の接続も別に残してある。こちらは AI Pro の枠ではなく API 側の枠。

## 外に出すとき

いまは 127.0.0.1 だけ。公開名で出すなら Caddy（`~/opt/caddy-compose`）の `reverse_proxy 127.0.0.1:20128` で、名前を決めて DNS を向けるところから。OmniRoute 自身にも鍵とログインはあるが、外に出すなら [mcp-auth-proxy-compose](../mcp-auth-proxy-compose/README.md) のような認証の入口を前に置くほうが、ほかの口と揃う。決めるのは takano32。

## 確かめたこと（2026-12-03）

- `docker compose up -d` で `healthy`、`/healthz` が `ok`、待ち受けは 127.0.0.1 の 20128・20132 だけ（20132 は WebSocket の握手が 101 で返るのを確かめた）、起動後のメモリは約 460MB（上限 3GB）。
- 鍵なしの `POST /v1/chat/completions` と `GET /v1/models` は 401。
- 7つの接続すべてで、接続テスト（`POST /api/providers/{id}/test`）が `valid: true`（HF は 2026-12-03 に足した）。
- 検証用の `sk-…` を作って、各社に「pong と返して」（最大 16〜64 トークン）を1回ずつ通した（DeepSeek、OpenCode Go、Gemini、NVIDIA、Sarashina、OpenRouter）。HF だけは 402 で通らなかった（上の表）。検証用の鍵は消した。
- Google AI Pro の OAuth は `agy` でつないである（「Google AI Pro（agy の OAuth）」）。
