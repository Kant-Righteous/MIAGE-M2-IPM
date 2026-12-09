// 生成给编程代理（Codex / Antigravity）用的标注包：node agent/make_pack.js
// 规则文字、批次划分都直接取自 llm_label.html 和 pairs.js，和网页版一致；
// 只有第二步提示词里的查询卡改成"去 out/cards.json 里看"，因为批次文件要事先生成。
const fs = require("fs"), path = require("path"), vm = require("vm"), { execFileSync } = require("child_process");
const HERE = path.join(__dirname, "..");
const OUT = path.join(HERE, "agent_pack");

const html = fs.readFileSync(path.join(HERE, "llm_label.html"), "utf8");
const code = html.slice(html.indexOf('"use strict";'), html.indexOf("// ---------- clipboard ----------"));
const pairsJs = fs.readFileSync(path.join(HERE, "pairs.js"), "utf8");
const ctx = { window: {} };
vm.createContext(ctx);
vm.runInContext(pairsJs, ctx);
vm.runInContext(code + `
globalThis.X = { D, TEST, PAIRS_BY_Q, ETYPES, ALL_BATCHES, BATCH_MAX_PAIRS, BATCH_MAX_CHARS,
  RULES_COMMON, RULES_PAIR, candBlock, valuesLine, cellCount, qname, promptCards };`, ctx);
const X = ctx.X;

const name = (B, i) => `${String(i + 1).padStart(2, "0")}_${X.qname(B.q)}_b${B.b}`;

function promptPairs(B) {
  const query = X.TEST.find(x => x.id === B.q);
  const total = X.PAIRS_BY_Q[B.q].length;
  const part = B.n > 1 ? `候选共 ${total} 个，分 ${B.n} 批给你，这是第 ${B.b} 批，只标这一批的 ${B.ps.length} 个。` : `候选共 ${total} 个。`;
  return `${X.RULES_COMMON}

${X.RULES_PAIR}

## 本查询：${X.qname(B.q)}
查询列（${X.cellCount(query.values)} 个格子，${query.values.length} 个不同值；每项为 [值, 出现次数]）：
${X.valuesLine(query.values)}

## 你的查询卡
你之前只看查询列时写下的查询卡，在 out/cards.json 的 cards 里，键为 "${B.q}" 的那一项。先打开看清楚，标注时以它为准，不要改它。

模式由这张查询卡决定：
- ambiguity 为 "unknown"，或者 ambiguity 为 "multi" 且 enumerable 为 "no"：用"同一批对象"模式。每个候选都要填 same，readings 一律填 []，new_readings 填 []。
- 其他情况：用"解释"模式。每个候选都要填 readings（从查询卡 readings 的 id 和 "other" 中选），same 一律填 null。
  如果你看了候选后发现，查询本身也可能是查询卡里漏掉的某个意思，就在 new_readings 里新增，id 用 n1、n2……，并在对应候选的 readings 里引用它。这种情况应当很少。

## 候选（${part}顺序已打乱，不代表排名）
${B.ps.map((p, i) => X.candBlock(B.q, p, i + 1)).join("\n\n")}

## 输出格式
输出一个 JSON 对象。pairs 里每个候选一条，${B.ps.length} 条都要有。"解释"模式的例子：
{"query": ${B.q}, "new_readings": [], "pairs": [{"uid": "${B.ps[0].uid}", "state": "clear", "readings": ["r1"], "same": null, "tg": "same", "sv": "yes", "why": "…", "src": "", "note": ""}]}
"同一批对象"模式下，readings 填 []，same 填 "yes"、"no" 或 "unsure"。
`;
}

fs.rmSync(OUT, { recursive: true, force: true });
fs.mkdirSync(path.join(OUT, "prompts"), { recursive: true });
fs.mkdirSync(path.join(OUT, "out"));
fs.writeFileSync(path.join(OUT, "prompts", "00_cards.md"), X.promptCards().replace(
  "只输出一个 JSON 代码块，不要输出任何其他文字。格式如下：", "输出一个 JSON 对象，格式如下：") + "\n");
X.ALL_BATCHES.forEach((B, i) => fs.writeFileSync(path.join(OUT, "prompts", name(B, i) + ".md"), promptPairs(B)));
fs.writeFileSync(path.join(OUT, "meta.json"), JSON.stringify({
  dataVersion: X.D.version, etypes: X.ETYPES, queries: X.TEST.map(q => q.id),
  batching: { maxPairs: X.BATCH_MAX_PAIRS, maxChars: X.BATCH_MAX_CHARS, batches: X.ALL_BATCHES.length },
  batches: X.ALL_BATCHES.map((B, i) => ({ name: name(B, i), q: B.q, b: B.b, uids: B.ps.map(p => p.uid) })),
}, null, 1));
for (const f of ["TASK.md", "check.py", "使用说明.md"]) fs.copyFileSync(path.join(__dirname, f), path.join(OUT, f));
fs.writeFileSync(path.join(OUT, "out", ".keep"), "");
execFileSync("python", ["-c", "import shutil,sys; shutil.make_archive(sys.argv[1], 'zip', sys.argv[2], 'agent_pack')", OUT, HERE]);
console.log(`已生成 ${OUT} 和 agent_pack.zip：1 + ${X.ALL_BATCHES.length} 个提示词文件`);
