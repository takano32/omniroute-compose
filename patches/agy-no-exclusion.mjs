// agy／antigravity の接続では、アカウント側から入る「除外するモデル」（providerSpecificData.excludedModels）を
// アカウント選びの判定に使わない（takano32 判断）。omniroute は呼び出しのたびにアカウント側の値で書き戻すので、
// 設定を空にするのでは保てない。判定の1か所（"modelExcluded" を返す条件）に、プロバイダが antigravity／agy なら
// 素通りする条件を足す。引数のディレクトリの下の .js を全部見て、当てた数を出す。形が見つからなければ当てずに
// 0 本と出して終わる（起動は止めない）。image の版を上げたら、この出力で当たったかを見る。
import { readdirSync, readFileSync, writeFileSync, statSync } from "node:fs";
import { join } from "node:path";

const root = process.argv[2];
if (!root) { console.error("usage: agy-no-exclusion.mjs <dir>"); process.exit(2); }

// 例: if("codex"===a&&j.requirePaidCodexPlan&&(0,g.bR)(b.providerSpecificData))return af.set(b.id,"freePlan"),!1;
//     if(e&&(0,aw.XZ)(e,b.providerSpecificData))return af.set(b.id,"modelExcluded"),!1;
const RE = /(if\("codex"===([\w$]+)&&[^;]{0,200}?"freePlan"\),!1;)if\(([\w$]+)&&(\(0,[\w$]+\.[\w$]+\)\(\3,([\w$]+)\.providerSpecificData\)\)return [\w$]+\.set\(\5\.id,"modelExcluded"\),!1;)/g;

let files = 0, hits = 0;
const walk = (d) => {
  for (const n of readdirSync(d)) {
    const p = join(d, n);
    const st = statSync(p);
    if (st.isDirectory()) { walk(p); continue; }
    if (!n.endsWith(".js")) continue;
    const s = readFileSync(p, "utf8");
    if (!s.includes('"modelExcluded"')) continue;
    let n2 = 0;
    const t = s.replace(RE, (_m, pre, prov, mdl, rest) => {
      n2 += 1;
      return `${pre}if(${mdl}&&"antigravity"!==${prov}&&"agy"!==${prov}&&${rest}`;
    });
    if (n2) { writeFileSync(p, t); files += 1; hits += n2; }
  }
};
walk(root);
console.log(`agy-no-exclusion: ${hits} か所を ${files} 本のファイルに当てた`);
