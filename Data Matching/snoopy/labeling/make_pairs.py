"""Build the WikiTable labelling set: pick queries, build each candidate pool, write pairs.js (for label.html) and pool_meta.csv.

Usage: python -I make_pairs.py <wikitable_dir> <out_dir>

Query selection (seeded, reproducible):
  1. Drop the 10 pilot queries: their candidates were inspected while designing the guideline.
  2. Collapse near-duplicate query families to one random representative.
  3. Stratum A: every unit with >= 4 thin-evidence candidates in the index top-25
     (a candidate shares <= 2 distinct values with the query).
  4. Stratum B: 10 random units from the rest. Report per stratum, or weight by stratum size.
Three pilot queries come back as practice queries, excluded from analysis.

Candidate pool per query: index.csv list ∪ proxy top-50.
  - Proxy = case-sensitive, word-order-free exact match: fastText sentence vectors average word vectors,
    so cells with the same word multiset get identical vectors.
  - Proxy score = share of query rows (duplicates counted) whose word multiset appears in the candidate.
  - Ties at the cut are broken by a seeded shuffle.
Blind by construction: pairs.js holds only values and ids. Ranks and scores go to pool_meta.csv, which the page never loads.
"""
import collections
import csv
import json
import random
import sys

csv.field_size_limit(10**9)
sys.stdout.reconfigure(encoding="utf-8")
D, OUT = sys.argv[1], sys.argv[2]
SEED, POOL, KAPPA_N = 2026, 50, 100

PILOT = [5, 11, 12, 14, 19, 21, 23, 28, 36, 39]
PRACTICE = [39, 12, 19]  # clear / several enumerable readings / too many readings to list
FAMILIES = {  # near-duplicate queries (same kind of column from sibling tables)
    "sega_publishers": [27, 29, 30, 31, 32, 33, 34],
    "swedish_clubs": [0, 18, 24],
    "swiss_cantons": [1, 26],
    "system_requirements": [6, 48],
    "ontario_ridings": [41, 42],
    "greek_letter_chapters": [35, 40],
}


def load(name):
    with open(f"{D}/{name}", encoding="utf-8", newline="") as f:
        return [row for row in csv.reader(f)]


Q, T = load("query.csv"), load("target.csv")
I = [[int(x) for x in r if x.strip()] for r in load("index.csv")]
strip = lambda s: s.strip()
bag = lambda s: " ".join(sorted(s.replace("\n", " ").split()))
rng = random.Random(SEED)

# ---- query selection ----
thin = {qi: sum(len(set(map(strip, Q[qi])) & set(map(strip, T[t]))) <= 2 for t in I[qi][:25]) for qi in range(len(Q))}
in_family = {q for qs in FAMILIES.values() for q in qs}
units = [rng.choice([q for q in qs if q not in PILOT]) for qs in FAMILIES.values()]
units += [q for q in range(len(Q)) if q not in PILOT and q not in in_family]
stratum_a = sorted(q for q in units if thin[q] >= 4)
rest = sorted(q for q in units if thin[q] < 4)
stratum_b = sorted(rng.sample(rest, 10))
test = stratum_a + stratum_b
log = [
    f"units after dropping pilots and collapsing families: {len(units)}",
    f"family representatives: {dict(zip(FAMILIES, units[:len(FAMILIES)]))}",
    f"stratum A (thin>=4, all taken): {stratum_a} of {len(stratum_a)}",
    f"stratum B (random 10 of {len(rest)}): {stratum_b}",
    f"practice: {PRACTICE}",
]
print("\n".join(log))

# ---- candidate pools ----
inv = collections.defaultdict(list)
for t, col in enumerate(T):
    for k in set(map(bag, col)):
        inv[k].append(t)

pairs, meta, used_t = [], [], set()
for qi in PRACTICE + test:
    q = Q[qi]
    cnt = collections.Counter(map(bag, q))
    score = collections.Counter()
    for k, c in cnt.items():
        for t in inv.get(k, ()):
            score[t] += c
    idx_rank = {t: r + 1 for r, t in enumerate(I[qi])}
    tiebreak = {t: rng.random() for t in score}
    order = sorted(score, key=lambda t: (-score[t], idx_rank.get(t, 10**9), tiebreak[t]))
    proxy_rank = {t: r + 1 for r, t in enumerate(order)}
    pool = list(dict.fromkeys(I[qi] + order[:POOL]))
    rng.shuffle(pool)
    qs = set(map(strip, q))
    for t in pool:
        uid = f"q{qi}_t{t}"
        pairs.append({"uid": uid, "q": qi, "t": t})
        used_t.add(t)
        meta.append({
            "uid": uid, "query": qi, "target": t, "practice": int(qi in PRACTICE),
            "stratum": "practice" if qi in PRACTICE else ("A" if qi in stratum_a else "B"),
            "index_rank": idx_rank.get(t, ""), "proxy_rank": proxy_rank.get(t, ""),
            "proxy_score": round(score.get(t, 0) / len(q), 4),
            "shared_distinct_exact": len(qs & set(map(strip, T[t]))),
        })
    print(f"Q{qi:02d} thin={thin[qi]:2d} index={len(I[qi])} pool={len(pool)}")

# ---- kappa subset for a second annotator: random test pairs ----
test_uids = [p["uid"] for p in pairs if p["q"] in test]
kappa = set(rng.sample(test_uids, KAPPA_N))
for p in pairs:
    p["k"] = int(p["uid"] in kappa)
for m in meta:
    m["kappa"] = int(m["uid"] in kappa)


def distinct_counts(col):
    c = collections.Counter(col)
    return [[v, c[v]] for v in dict.fromkeys(col)]


data = {
    "version": 1,
    "seed": SEED,
    "queries": [{"id": qi, "practice": qi in PRACTICE, "values": distinct_counts(Q[qi])} for qi in PRACTICE + test],
    "targets": {str(t): distinct_counts(T[t]) for t in sorted(used_t)},
    "pairs": pairs,
}
with open(f"{OUT}/pairs.js", "w", encoding="utf-8") as f:
    f.write("window.LABEL_DATA = " + json.dumps(data, ensure_ascii=False) + ";\n")
with open(f"{OUT}/pool_meta.csv", "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(meta[0]))
    w.writeheader()
    w.writerows(meta)
with open(f"{OUT}/selection_log.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(log) + "\n")
n_test = len(test_uids)
print(f"pairs: {len(pairs)} (test {n_test}, practice {len(pairs) - n_test}), kappa subset {KAPPA_N}, targets {len(used_t)}")
