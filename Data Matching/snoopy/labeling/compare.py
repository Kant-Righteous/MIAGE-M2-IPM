"""比对几家模型的标注（2 或 3 家），把不一致的对输出成 CSV（GUIDELINE 第 5、7 节）。

用法：python compare.py A.json B.json [C.json]
  按参数顺序，各家记为 A、B、C。
  第一次运行：生成 align.csv（各家的解释清单），在 final 列填最终 id，然后再运行。
    - 同一种解释填同一个 id；不要的解释填 -。
    - 两家都只有一种解释时，已经按 A 的 id 预填，看一眼对不对就行。
  第二次运行：生成 disagree.csv，在 verdict 列填 A / B / C，或者 X（都不对，自己填）。
    - 选 X 时，在 x_state、x_readings（最终 id，空格分隔）、x_same、x_tg、x_sv 填自己的标签。
"""
import csv, itertools, json, os, sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ALIGN = os.path.join(HERE, "align.csv")
OUT = os.path.join(HERE, "disagree.csv")
TAGS = "ABC"


def bag(s):
    return " ".join(sorted(s.replace("\n", " ").split()))


def load_data():
    s = open(os.path.join(HERE, "pairs.js"), encoding="utf-8").read()
    d = json.loads(s[s.index("{"):s.rindex("}") + 1])
    queries = {str(q["id"]): q for q in d["queries"] if not q.get("practice")}
    pairs = [p for p in d["pairs"] if str(p["q"]) in queries]
    return queries, d["targets"], pairs


def mode_of(card):
    if card["ambiguity"] == "unknown" or (card["ambiguity"] == "multi" and card.get("enumerable") == "no"):
        return "same"
    return "readings"


def write_align(M, queries):
    with open(ALIGN, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["query", "model", "mode", "id", "name", "final"])
        for q in queries:
            ra = M["A"]["cards"][q]["readings"]
            for tag, x in M.items():
                c = x["cards"][q]
                for r in c["readings"]:
                    if tag == "A":
                        guess = r["id"]
                    elif len(ra) == 1 and len(c["readings"]) == 1:
                        guess = ra[0]["id"]
                    else:
                        guess = next((a["id"] for a in ra if a["name"] == r["name"]), "")
                    w.writerow([q, tag, mode_of(c), r["id"], r["name"], guess])
    print(f"已生成 {ALIGN}，请检查并填好 final 列（不要的填 -），然后再运行一次。")


def read_align():
    amap, names, missing = {}, {}, []
    with open(ALIGN, encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            fin = row["final"].strip()
            if not fin:
                missing.append(f"Q{row['query']} {row['model']}.{row['id']}")
            amap[(row["query"], row["model"], row["id"])] = None if fin == "-" else fin
            if fin and fin != "-":
                names.setdefault((row["query"], fin), row["name"])
    if missing:
        sys.exit("align.csv 里这些行的 final 还没填：" + "，".join(missing))
    return amap, names


def grades(lab, mode, final_ids, n_shared):
    """按第 5 节推出 {final id: 分数} 和无意图分数；分数为 0 / 1 / 2 / 'U'。"""
    if lab["sv"] == "no" or lab["tg"] in ("diff", "gran"):
        per, ni = {r: 0 for r in final_ids}, 0
    elif lab["state"] == "unknown" or lab["tg"] == "unsure":
        per, ni = {r: "U" for r in final_ids}, "U"
    else:
        if mode == "same":
            g = {"yes": 2, "unsure": 1, "no": 0}[lab["same"]]
            per, ni = {r: g for r in final_ids}, g
        else:
            rs = set(lab["readings"])
            top = 2 if lab["state"] == "clear" else 1
            per = {r: (top if r in rs else 0) for r in final_ids}
            vals = set(per.values())
            ni = 2 if vals == {2} else 0 if vals <= {0} else 1
        if lab["sv"] == "part" or n_shared <= 2:
            per = {r: min(g, 1) for r, g in per.items()}
            ni = min(ni, 1)
    return per, ni


def kappa(xs, ys):
    n = len(xs)
    if not n:
        return float("nan")
    po = sum(x == y for x, y in zip(xs, ys)) / n
    pe = sum((xs.count(c) / n) * (ys.count(c) / n) for c in set(xs) | set(ys))
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def short(vals, limit=400):
    s = " | ".join(vals)
    return s if len(s) <= limit else s[:limit] + " …"


def main():
    files = sys.argv[1:]
    if len(files) not in (2, 3):
        sys.exit(__doc__)
    M = {TAGS[i]: json.load(open(p, encoding="utf-8")) for i, p in enumerate(files)}
    for t, x in M.items():
        print(f"{t} = {x['annotator']}")
    queries, targets, pairs = load_data()
    if not os.path.exists(ALIGN):
        return write_align(M, queries)
    amap, names = read_align()
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8-sig") as f:
            if any((r.get("verdict") or "").strip() for r in csv.DictReader(f)):
                sys.exit(f"{OUT} 里已经有裁决，不覆盖。要重新生成，先把它改名备份。")

    # 每个查询的最终清单；各家模式都一样时才比每种解释下的分数，否则只比无意图分数
    finals = {q: sorted({v for (qq, _, _), v in amap.items() if qq == q and v}) for q in queries}
    modes = {q: {t: mode_of(x["cards"][q]) for t, x in M.items()} for q in queries}
    mism = [f"Q{q}" for q, m in modes.items() if len(set(m.values())) > 1]
    if mism:
        print("注意：这些查询各家模式不同，只比无意图分数：" + "，".join(mism))

    fields = ("ni", "state", "tg", "sv")
    seq = {t: {f: [] for f in fields} for t in M}
    rows, missing, split = [], [], Counter()
    for p in pairs:
        q, uid = str(p["q"]), p["uid"]
        if any(uid not in x["labels"] for x in M.values()):
            missing.append(uid)
            continue
        qkeys = {bag(v) for v, _ in queries[q]["values"]}
        cand = targets[str(p["t"])]
        shared = [v for v, _ in cand if bag(v) in qkeys]
        n_shared = len({bag(v) for v in shared})
        res = {}
        for t, x in M.items():
            lab = x["labels"][uid]
            mapped = dict(lab, readings=[r2 for r2 in (amap.get((q, t, r)) for r in lab["readings"]) if r2])
            res[t] = (lab, mapped) + grades(mapped, modes[q][t], finals[q], n_shared)
            for f in fields:
                seq[t][f].append(res[t][3] if f == "ni" else mapped[f])
        same_mode = len(set(modes[q].values())) == 1
        nis = [res[t][3] for t in M]
        key = [(res[t][3], tuple(res[t][2].items()) if same_mode else ()) for t in M]
        split[len(set(key))] += 1
        if len(set(key)) == 1:
            continue
        top, cnt = Counter(nis).most_common(1)[0]
        row = {
            "uid": uid, "query": q,
            "query_values": short([v for v, _ in queries[q]["values"]]),
            "final_readings": "; ".join(f"{r}={names[(q, r)]}" for r in finals[q]),
            "shared_values": short(shared), "n_shared": n_shared,
            "cand_values": short([v for v, _ in cand]), "cand_distinct": len(cand),
            "majority_noint": top if cnt > len(M) / 2 else "",
        }
        for t in M:
            lab, m, per, ni = res[t]
            row[f"{t}_noint"] = ni
            row[f"{t}_grades"] = " ".join(f"{r}={g}" for r, g in per.items()) if same_mode else ""
            row[f"{t}_label"] = f"{m['state']} [{' '.join(m['readings'])}] same={m.get('same') or ''} tg={m['tg']} sv={m['sv']}"
        for k in ("why", "src", "note"):
            for t in M:
                row[f"{t}_{k}"] = res[t][0].get(k) or ""
        row.update({"verdict": "", "x_state": "", "x_readings": "", "x_same": "", "x_tg": "", "x_sv": "", "comment": ""})
        rows.append(row)

    if missing:
        print(f"注意：{len(missing)} 对至少一家没有标签，已跳过（如 {missing[0]}）。")
    with open(OUT, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["uid"])
        w.writeheader()
        w.writerows(rows)
    n = sum(split.values())
    desc = "，".join(f"{'完全一致' if k == 1 else f'{k} 种答案'} {v}" for k, v in sorted(split.items()))
    print(f"比较了 {n} 对：{desc}。不一致的 {len(rows)} 对 → {OUT}")
    for a, b in itertools.combinations(M, 2):
        parts = []
        for f in fields:
            xa, xb = seq[a][f], seq[b][f]
            parts.append(f"{f} {sum(i == j for i, j in zip(xa, xb))}/{n} κ={kappa(xa, xb):.3f}")
        print(f"  {a} vs {b}：" + "；".join(parts))


if __name__ == "__main__":
    main()
