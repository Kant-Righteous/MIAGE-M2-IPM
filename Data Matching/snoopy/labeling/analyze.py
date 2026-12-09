"""合并最终标签，并用它评测 Snoopy 基准的标准答案排序（index.csv）和精确匹配排序（proxy）。

用法：python analyze.py A.json B.json [C.json]   参数顺序必须和运行 compare.py 时一样。
需要：align.csv、填好 verdict 的 disagree.csv、pool_meta.csv、pairs.js。
输出：final_labels.csv（742 对的最终标签和分数）、metrics_by_query.csv（每个查询的指标），屏幕上打印汇总。

分数：0 / 1 / 2，"无法判断"记 U。指标按两种算法各报一次：U 当 0 分；把 U 剔除。
NDCG 的理想排序取自这个查询的整个候选池（index 列表 ∪ 精确匹配前 50），所以 index 漏掉的好候选也会拉低它的分数。
"""
import csv, json, math, os, sys
from collections import Counter
import compare as C

HERE = C.HERE
K = (10, 25)
WEIGHT = {"A": 5, "B": 23}  # 分层：A 层 5 个查询全取；B 层从 23 个里随机取 10 个，汇总时按层的大小加权


def final_labels(M, amap, queries, targets, pairs):
    dis = {r["uid"]: r for r in csv.DictReader(open(os.path.join(HERE, "disagree.csv"), encoding="utf-8-sig"))}
    out = {}
    for p in pairs:
        q, uid = str(p["q"]), p["uid"]
        qk = {C.bag(v) for v, _ in queries[q]["values"]}
        ns = len({C.bag(v) for v, _ in targets[str(p["t"])] if C.bag(v) in qk})
        finals = sorted({v for (qq, _, _), v in amap.items() if qq == q and v})
        res = {}
        for t, x in M.items():
            lab = x["labels"][uid]
            m = dict(lab, readings=[r2 for r2 in (amap.get((q, t, r)) for r in lab["readings"]) if r2])
            res[t] = (m, C.grades(m, C.mode_of(x["cards"][q]), finals, ns)[1])
        if uid not in dis:
            if len({g for _, g in res.values()}) != 1:
                sys.exit(f"{uid} 各家分数不同，却不在 disagree.csv 里。参数顺序或文件是不是和运行 compare.py 时不一样？")
            lab, g, src = res["A"][0], res["A"][1], "一致"
        else:
            d = dis[uid]
            for t in M:
                if str(res[t][1]) != d[f"{t}_noint"]:
                    sys.exit(f"{uid}：{t} 的分数和 disagree.csv 对不上。参数顺序必须和运行 compare.py 时一样。")
            v = d["verdict"].strip()
            if v in M:
                lab, g = res[v]
            elif v == "X":
                lab = {"state": d["x_state"], "readings": d["x_readings"].split(), "same": d["x_same"] or None, "tg": d["x_tg"], "sv": d["x_sv"]}
                modes = {C.mode_of(x["cards"][q]) for x in M.values()}
                g = C.grades(lab, modes.pop() if len(modes) == 1 else "readings", finals, ns)[1]
            else:
                sys.exit(f"{uid} 还没有裁决（verdict 为空）。")
            src = "裁决" + v
        out[uid] = {"grade": g, "state": lab["state"], "tg": lab["tg"], "sv": lab["sv"], "source": src, "n_shared": ns,
                    "models": {t: res[t][1] for t in M}}
    return out


def ndcg(ranked, pool, k):
    dcg = sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(ranked[:k]))
    ideal = sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(sorted(pool, reverse=True)[:k]))
    return dcg / ideal if ideal else float("nan")


def main():
    files = sys.argv[1:]
    if len(files) not in (2, 3):
        sys.exit(__doc__)
    M = {C.TAGS[i]: json.load(open(f, encoding="utf-8")) for i, f in enumerate(files)}
    queries, targets, pairs = C.load_data()
    amap, _ = C.read_align()
    F = final_labels(M, amap, queries, targets, pairs)
    meta = {r["uid"]: r for r in csv.DictReader(open(os.path.join(HERE, "pool_meta.csv"), encoding="utf-8"))}

    with open(os.path.join(HERE, "final_labels.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["uid", "query", "target", "stratum", "index_rank", "proxy_rank", "proxy_score", "n_shared", "grade", "state", "tg", "sv", "source"] + [f"{t}_grade" for t in M])
        for uid, r in F.items():
            m = meta[uid]
            w.writerow([uid, m["query"], m["target"], m["stratum"], m["index_rank"], m["proxy_rank"], m["proxy_score"], r["n_shared"],
                        r["grade"], r["state"], r["tg"], r["sv"], r["source"]] + [r["models"][t] for t in M])

    rows = []
    for q in sorted(queries, key=int):
        us = [u for u in F if meta[u]["query"] == q]
        stratum = meta[us[0]]["stratum"]
        row = {"query": q, "stratum": stratum, "pool": len(us)}
        for drop_u in (False, True):
            tag = "dropU" if drop_u else "U0"
            G = {u: (0 if F[u]["grade"] == "U" else F[u]["grade"]) for u in us if not (drop_u and F[u]["grade"] == "U")}
            pool = list(G.values())
            for name, key in (("index", "index_rank"), ("proxy", "proxy_rank")):
                lst = sorted((u for u in G if meta[u][key]), key=lambda u: int(meta[u][key]))
                if name == "proxy":
                    lst = [u for u in lst if int(meta[u][key]) <= 50]
                ranked = [G[u] for u in lst]
                for k in K:
                    row[f"{name}_ndcg@{k}_{tag}"] = ndcg(ranked, pool, k)
                if not drop_u:
                    top = ranked[:25]
                    row[f"{name}_top25_grade2"] = sum(g == 2 for g in top) / len(top)
                    row[f"{name}_top25_grade0"] = sum(g == 0 for g in top) / len(top)
            if not drop_u:
                row["index_len"] = sum(1 for u in us if meta[u]["index_rank"])
                row["index_grade0"] = sum(1 for u in us if meta[u]["index_rank"] and G[u] == 0)
                row["missed_grade2"] = sum(1 for u in us if not meta[u]["index_rank"] and G[u] == 2)
        rows.append(row)

    with open(os.path.join(HERE, "metrics_by_query.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()} for r in rows)

    # ---- 汇总 ----
    def agg(col):
        by = {s: [r[col] for r in rows if r["stratum"] == s] for s in WEIGHT}
        mean = {s: sum(v) / len(v) for s, v in by.items()}
        return mean["A"], mean["B"], sum(mean[s] * WEIGHT[s] for s in WEIGHT) / sum(WEIGHT.values())

    gc = Counter(r["grade"] for r in F.values())
    print(f"最终标签 {len(F)} 对：2 分 {gc[2]}，1 分 {gc[1]}，0 分 {gc[0]}，无法判断 {gc['U']}；"
          f"来源 {dict(Counter(r['source'] for r in F.values()))}")
    print("\n指标（A 层 / B 层 / 按层加权）：")
    for col, label in (("index_ndcg@10_U0", "index  NDCG@10"), ("index_ndcg@25_U0", "index  NDCG@25"),
                       ("proxy_ndcg@10_U0", "精确匹配 NDCG@10"), ("proxy_ndcg@25_U0", "精确匹配 NDCG@25"),
                       ("index_ndcg@25_dropU", "index  NDCG@25（剔除 U）"),
                       ("index_top25_grade2", "index  前 25 中 2 分的比例"), ("index_top25_grade0", "index  前 25 中 0 分的比例"),
                       ("proxy_top25_grade0", "精确匹配 前 25 中 0 分的比例")):
        a, b, wv = agg(col)
        print(f"  {label:28s} {a:.3f} / {b:.3f} / {wv:.3f}")
    print(f"\nindex 列表共 {sum(r['index_len'] for r in rows)} 个候选，其中 0 分 {sum(r['index_grade0'] for r in rows)} 个；"
          f"不在 index 列表里、但是 2 分的候选 {sum(r['missed_grade2'] for r in rows)} 个。")
    print("\n各家模型和最终标签：")
    gold = [str(r["grade"]) for r in F.values()]
    for t, x in M.items():
        mine = [str(r["models"][t]) for r in F.values()]
        print(f"  {t} {x['annotator']:28s} 一致 {sum(a == b for a, b in zip(mine, gold))}/{len(gold)}  κ={C.kappa(mine, gold):.3f}")
    print("\n已写出 final_labels.csv、metrics_by_query.csv")


if __name__ == "__main__":
    main()
