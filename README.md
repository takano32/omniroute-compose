# omniroute-compose

[OmniRoute](https://github.com/cheaper-inference/OmniRoute)（MIT、旧 diegosouzapw/OmniRoute）を立てる。
OpenAI 互換の入口（`/v1`）を1つ置いて、契約している LLM をその後ろにまとめる自前のゲートウェイ。
公式の [`docker-compose.selfhost.yml`](https://github.com/cheaper-inference/OmniRoute/blob/main/docker-compose.selfhost.yml) と
[セルフホストガイド](https://github.com/cheaper-inference/OmniRoute/blob/main/docs/getting-started/SELF_HOST_GUIDE.md) をもとに、この箱の流儀（127.0.0.1 だけ、`.env` は 600、UID 1001）に合わせた。

イメージは `cheaperinference/omniroute:3.8.54`（Docker Hub、amd64 と arm64、535MB。`.env` の `OMNIROUTE_VERSION` で変える）。

## 形

```
手元の端末 ──ssh -L──> 127.0.0.1:20128  ダッシュボードと /v1（同じ口）
                       127.0.0.1:20129  API の口（サーバー間）
                       127.0.0.1:20132  ダッシュボードのリアルタイム更新（WebSocket）
```

- 待ち受けはホスト側も 127.0.0.1 だけ。外には開けていない。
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

ダッシュボードは手元の端末から `ssh -L 20128:127.0.0.1:20128 <この箱>` を張って http://127.0.0.1:20128 を開く。ログインのパスワードは `.env` の `INITIAL_PASSWORD`（ダッシュボードで変えたら `.env` は古くなる。`provision.py` のログインにも使うので、変えたら `.env` も合わせる）。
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
- クッキーはダッシュボード（`http://127.0.0.1:20128`）のプロバイダの画面で `gemini-web` に貼る。チャットに貼らない。
- 返事はストリーミングに見せかけて、全部そろってから1回で返す。

## Google AI Pro について（つないでいない。決めてほしい）

OmniRoute には、Google One AI（AI Pro）の契約を通す `antigravity`／`agy`（Antigravity の OAuth）と Gemini CLI の OAuth のプロバイダがある（[OmniRoute の手順](https://github.com/cheaper-inference/OmniRoute/blob/main/docs/guides/ANTIGRAVITY-ONBOARDING.md)）。**つないでいない。Google の規約が、サードパーティのソフトウェアでの使用を禁じているため。**

- [Antigravity の規約](https://antigravity.google/terms)（2026-12-03 に原文を取って確認）：「using entitlements or credentials (such as OAuth tokens) provided by the Antigravity service directly within third-party software, tools, or services outside the official Antigravity runtime」を禁止し、違反は「suspension of your Antigravity access」になりうるとある。
- [Gemini CLI の規約](https://geminicli.com/docs/resources/tos-privacy)（同日に原文を確認）：「Directly accessing the services powering Gemini CLI … using third-party software, tools, or services (for example, using OpenClaw with Gemini CLI OAuth) is a violation of applicable terms and policies. Such actions may be grounds for suspension or termination of your account.」
- 実際に止められた報告：[Google AI Pro の利用者が OpenCode と OmniRoute 経由で Antigravity CLI を止められた投稿](https://discuss.ai.google.dev/t/request-for-manual-review-antigravity-cli-disabled-google-ai-pro-opencode-omniroute/198468)（2026-11-05、返信なし）。

代わりに：

- Gemini の API は `gemini`（Google AI Studio の API キー、`GEMINI_API_KEY`）でつないである。これは AI Pro の枠ではなく API 側の枠（無料枠と有料枠）。Gemini CLI の規約ページは、認証の方法として「Google アカウントでの Code Assist」と「Gemini Developer API の API キー」「Vertex AI の API キー」を別々に並べ、それぞれに別の規約（API キーは Gemini API の利用規約）が掛かると書いている。第三者のソフトウェアを禁じる文は、前者（Code Assist のサービスへの直接のアクセス）の説明に付いている。
- AI Pro の枠そのものは、Antigravity／`agy`／Gemini CLI を公式のまま使う（いまの箱で動いている `agy` など）。

それでもつなぐ場合の手順（takano32 がやる。やるなら上の規約違反と、最悪アカウントの停止のおそれを承知のうえで）：

1. 手元の端末で `ssh -L 20128:127.0.0.1:20128 <この箱>` を張り、http://127.0.0.1:20128 を開く（OmniRoute の OAuth の戻り先は `http://127.0.0.1:20128/callback` で、この形なら通ると文書にある。未試験）。
2. ダッシュボードにログイン → Providers → `agy`（または `antigravity`）→ Connect with OAuth → Google にログイン。
3. 成功すると projectId が自動で見つかる（文書による）。

## 外に出すとき

いまは 127.0.0.1 だけ。公開名で出すなら Caddy（`~/opt/caddy-compose`）の `reverse_proxy 127.0.0.1:20128` で、名前を決めて DNS を向けるところから。OmniRoute 自身にも鍵とログインはあるが、外に出すなら [mcp-auth-proxy-compose](../mcp-auth-proxy-compose/README.md) のような認証の入口を前に置くほうが、ほかの口と揃う。決めるのは takano32。

## 確かめたこと（2026-12-03）

- `docker compose up -d` で `healthy`、`/healthz` が `ok`、待ち受けは 127.0.0.1 の 20128・20129・20132 だけ、起動後のメモリは約 460MB（上限 3GB）。
- 鍵なしの `POST /v1/chat/completions` と `GET /v1/models` は 401。
- 7つの接続すべてで、接続テスト（`POST /api/providers/{id}/test`）が `valid: true`（HF は 2026-12-03 に足した）。
- 検証用の `sk-…` を作って、各社に「pong と返して」（最大 16〜64 トークン）を1回ずつ通した（DeepSeek、OpenCode Go、Gemini、NVIDIA、Sarashina、OpenRouter）。HF だけは 402 で通らなかった（上の表）。検証用の鍵は消した。
- Google AI Pro の OAuth（Antigravity／Gemini CLI）はつないでいない。
