"""比对两家模型的标注，把分歧输出成 CSV（GUIDELINE 第 5、7 节）。

用法：python compare.py A.json B.json
  第一次运行：生成 align.csv（两家的解释清单），在 final 列填最终 id，然后再运行。
    - final 填最终清单里的 id（如 r1）；两家指同一种解释就填同一个 id。
    - 填 - 表示这条解释不要。
  第二次运行：生成 disagree.csv，在 verdict 列填 A / B / C。
    - 选 C 时在 c_state、c_readings（最终 id，空格分隔）、c_same、c_tg、c_sv 填自己的标签。
"""
import csv, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ALIGN = os.path.join(HERE, "align.csv")
OUT = os.path.join(HERE, "disagree.csv")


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


def write_align(A, B, queries):
    with open(ALIGN, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["query", "model", "mode", "id", "name", "final"])
        for q in queries:
            a_names = {r["name"]: r["id"] for r in A["cards"][q]["readings"]}
            for tag, M in (("A", A), ("B", B)):
                c = M["cards"][q]
                for r in c["readings"]:
                    guess = r["id"] if tag == "A" else a_names.get(r["name"], "")
                    w.writerow([q, tag, mode_of(c), r["id"], r["name"], guess])
    print(f"已生成 {ALIGN}，请在 final 列填最终 id（不要的填 -），填完再运行一次。")


def read_align():
    amap, names, missing = {}, {}, []
    with open(ALIGN, encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            fin = row["final"].strip()
            if not fin:
                missing.append(f"Q{row['query']} {row['model']}.{row['id']}")
            amap[(row["query"], row["model"], row["id"])] = None if fin == "-" else fin
            if fin != "-":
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
    cats = set(xs) | set(ys)
    pe = sum((xs.count(c) / n) * (ys.count(c) / n) for c in cats)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def short(vals, limit=400):
    s = " | ".join(vals)
    return s if len(s) <= limit else s[:limit] + " …"


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    A, B = (json.load(open(p, encoding="utf-8")) for p in sys.argv[1:3])
    queries, targets, pairs = load_data()
    if not os.path.exists(ALIGN):
        return write_align(A, B, queries)
    amap, names = read_align()

    # 每个查询的最终清单；模式以两家一致为准，不一致时只比无意图分数
    finals, modes = {}, {}
    for q in queries:
        finals[q] = sorted({v for (qq, _, _), v in amap.items() if qq == q and v})
        modes[q] = (mode_of(A["cards"][q]), mode_of(B["cards"][q]))
    mism = [f"Q{q}" for q, m in modes.items() if m[0] != m[1]]
    if mism:
        print("注意：两家模式不同（只比无意图分数）：" + "，".join(mism))

    rows, k = [], {"ni": ([], []), "state": ([], []), "tg": ([], []), "sv": ([], [])}
    missing = []
    for p in pairs:
        q, uid = str(p["q"]), p["uid"]
        la, lb = A["labels"].get(uid), B["labels"].get(uid)
        if not la or not lb:
            missing.append(uid)
            continue
        qkeys = {bag(v) for v, _ in queries[q]["values"]}
        cand = targets[str(p["t"])]
        shared = [v for v, _ in cand if bag(v) in qkeys]
        n_shared = len({bag(v) for v in shared})
        res = {}
        for tag, lab, M in (("A", la, A), ("B", lb, B)):
            mode = modes[q][0 if tag == "A" else 1]
            mapped = dict(lab, readings=[amap.get((q, tag, r)) for r in lab["readings"]])
            mapped["readings"] = [r for r in mapped["readings"] if r]
            res[tag] = (mapped,) + grades(mapped, mode, finals[q], n_shared)
        (ma, pa, na), (mb, pb, nb) = res["A"], res["B"]
        for f, (xa, xb) in k.items():
            xa.append(na if f == "ni" else ma[f])
            xb.append(nb if f == "ni" else mb[f])
        same_mode = modes[q][0] == modes[q][1]
        if na == nb and (not same_mode or pa == pb):
            continue
        fmt = lambda per: " ".join(f"{r}={g}" for r, g in per.items()) if same_mode else ""
        lab_s = lambda m: f"{m['state']} [{' '.join(m['readings'])}] same={m.get('same') or ''} tg={m['tg']} sv={m['sv']}"
        rows.append({
            "uid": uid, "query": q,
            "query_values": short([v for v, _ in queries[q]["values"]]),
            "final_readings": "; ".join(f"{r}={names[(q, r)]}" for r in finals[q]),
            "shared_values": short(shared), "n_shared": n_shared,
            "cand_values": short([v for v, _ in cand]), "cand_distinct": len(cand),
            "A_noint": na, "B_noint": nb, "A_grades": fmt(pa), "B_grades": fmt(pb),
            "A_label": lab_s(ma), "B_label": lab_s(mb),
            "A_why": la.get("why", ""), "B_why": lb.get("why", ""),
            "A_src": la.get("src", ""), "B_src": lb.get("src", ""),
            "A_note": la.get("note", ""), "B_note": lb.get("note", ""),
            "verdict": "", "c_state": "", "c_readings": "", "c_same": "", "c_tg": "", "c_sv": "", "comment": "",
        })

    if missing:
        print(f"注意：{len(missing)} 对至少一家没有标签，已跳过（如 {missing[0]}）。")
    with open(OUT, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["uid"])
        w.writeheader()
        w.writerows(rows)
    n = len(k["ni"][0])
    print(f"A = {A['annotator']}，B = {B['annotator']}，比较了 {n} 对，分歧 {len(rows)} 对 → {OUT}")
    for f, (xa, xb) in k.items():
        agree = sum(x == y for x, y in zip(xa, xb))
        print(f"  {f:6s} 一致 {agree}/{n}  kappa = {kappa(xa, xb):.3f}")


if __name__ == "__main__":
    main()
