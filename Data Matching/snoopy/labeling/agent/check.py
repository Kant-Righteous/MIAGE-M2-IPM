"""检查 out/ 里的答案；全部通过后导出。
python check.py               检查并报告进度
python check.py export 模型名  导出（格式与 llm_label.html 相同）
"""
import datetime, json, os, re, sys

sys.stdout.reconfigure(encoding="utf-8"); sys.stderr.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
META = json.load(open(os.path.join(HERE, "meta.json"), encoding="utf-8"))
QIDS = META["queries"]
V = {
    "ambiguity": ["clear", "multi", "unknown"], "enumerable": ["yes", "no"],
    "state": ["clear", "oneof", "mixed", "unknown"], "same": ["yes", "no", "unsure"],
    "tg": ["same", "gran", "diff", "unsure"], "sv": ["yes", "part", "no"],
}
qname = lambda q: f"Q{int(q):02d}"
mode_of = lambda c: "same" if c["ambiguity"] == "unknown" or (c["ambiguity"] == "multi" and c.get("enumerable") == "no") else "readings"
now = lambda: datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def read(path):
    text = open(path, encoding="utf-8").read()
    m = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    body = m.group(1) if m else text
    a, b = body.find("{"), body.rfind("}")
    if a < 0 or b < a:
        raise ValueError("没有找到 JSON 对象。")
    return json.loads(body[a:b + 1])


def check_cards(obj):
    errs, cards = [], obj.get("cards") if isinstance(obj, dict) else None
    if not isinstance(cards, dict):
        return ["缺少 cards。"]
    for q in QIDS:
        c, n = cards.get(str(q)), qname(q)
        if not isinstance(c, dict):
            errs.append(f"{n}：缺少查询卡。"); continue
        if c.get("etype") not in META["etypes"]: errs.append(f"{n}：etype 不在清单里（{c.get('etype')}）。")
        if c.get("ambiguity") not in V["ambiguity"]: errs.append(f"{n}：ambiguity 无效（{c.get('ambiguity')}）。"); continue
        if c["ambiguity"] == "multi" and c.get("enumerable") not in V["enumerable"]: errs.append(f"{n}：multi 时 enumerable 必须是 yes 或 no。")
        if not isinstance(c.get("why"), str) or not c["why"].strip(): errs.append(f"{n}：why 必须是一句依据，不能为空。")
        if c.get("src") is not None and not isinstance(c["src"], str): errs.append(f"{n}：src 必须是字符串。")
        rs = c.get("readings")
        if not isinstance(rs, list): errs.append(f"{n}：readings 必须是数组。"); continue
        if any(not isinstance(r, dict) or not re.fullmatch(r"r\d+", str(r.get("id"))) or not r.get("name") for r in rs):
            errs.append(f"{n}：readings 每条要有 id（r1、r2……）和 name。"); continue
        if len({r["id"] for r in rs}) != len(rs): errs.append(f"{n}：readings 的 id 重复。")
        if mode_of(c) == "readings":
            if c["ambiguity"] == "clear" and len(rs) != 1: errs.append(f"{n}：clear 时 readings 应恰好 1 条。")
            if c["ambiguity"] == "multi" and len(rs) < 2: errs.append(f"{n}：multi 且能列举时 readings 至少 2 条。")
    return errs


def check_pairs(B, card, obj):
    errs, mode = [], mode_of(card)
    if not isinstance(obj, dict) or str(obj.get("query")) != str(B["q"]): errs.append(f"query 应为 {B['q']}。")
    obj = obj if isinstance(obj, dict) else {}
    nr = obj.get("new_readings", [])
    if not isinstance(nr, list): errs.append("new_readings 必须是数组。"); nr = []
    if mode == "same" and nr: errs.append('"同一批对象"模式下 new_readings 应为空。')
    ids = {r["id"] for r in card["readings"]} | {"other"}
    for r in nr:
        if not isinstance(r, dict) or not re.fullmatch(r"n\d+", str(r.get("id"))) or not r.get("name"): errs.append("new_readings 每条要有 id（n1、n2……）和 name。")
        elif r["id"] in ids: errs.append(f"new_readings 的 id {r['id']} 重复。")
        else: ids.add(r["id"])
    if not isinstance(obj.get("pairs"), list): return errs + ["缺少 pairs 数组。"]
    expected, seen = set(B["uids"]), set()
    for l in obj["pairs"]:
        u = l.get("uid") if isinstance(l, dict) else None
        if u not in expected: errs.append(f"不属于这一批的 uid：{u}"); continue
        if u in seen: errs.append(f"uid 重复：{u}"); continue
        seen.add(u)
        for f in ("state", "tg", "sv"):
            if l.get(f) not in V[f]: errs.append(f"{u}：{f} 无效（{l.get(f)!r}）。")
        if not isinstance(l.get("why"), str) or not l["why"].strip(): errs.append(f"{u}：why 必须是一句理由，不能为空。")
        if l.get("src") is not None and not isinstance(l["src"], str): errs.append(f"{u}：src 必须是字符串。")
        rs = l.get("readings")
        if not isinstance(rs, list): errs.append(f"{u}：readings 无效。"); continue
        if any(r not in ids for r in rs): errs.append(f"{u}：readings 里有不存在的 id（{','.join(map(str, rs))}）。")
        if len(set(map(str, rs))) != len(rs): errs.append(f"{u}：readings 里有重复的 id。")
        if mode == "same":
            if rs: errs.append(f'{u}："同一批对象"模式下 readings 应为 []。')
            if l.get("same") not in V["same"] and l.get("sv") != "no": errs.append(f"{u}：same 无效（{l.get('same')!r}）。")
        elif l.get("sv") != "no":
            if l.get("state") == "clear" and len(rs) != 1: errs.append(f"{u}：clear 时 readings 应恰好 1 个。")
            if l.get("state") == "oneof" and len(rs) < 2: errs.append(f"{u}：oneof 时 readings 至少 2 个。")
    missing = [u for u in B["uids"] if u not in seen]
    if missing: errs.append(f"缺少 {len(missing)} 个候选：{', '.join(missing[:8])}{' …' if len(missing) > 8 else ''}")
    return errs


def load_all():
    """返回 (cards, {批次名: 答案}, 报错列表, 下一个要做的文件)。"""
    p = os.path.join(HERE, "out", "cards.json")
    if not os.path.exists(p):
        return None, {}, [], "prompts/00_cards.md"
    try:
        obj = read(p); errs = check_cards(obj)
    except Exception as e:
        errs = [f"JSON 解析失败：{e}"]
    if errs:
        return None, {}, [("out/cards.json", errs)], "prompts/00_cards.md"
    cards = {str(q): obj["cards"][str(q)] for q in QIDS}
    done, report, nxt = {}, [], None
    for B in META["batches"]:
        p = os.path.join(HERE, "out", B["name"] + ".json")
        if not os.path.exists(p):
            nxt = nxt or f"prompts/{B['name']}.md"; continue
        try:
            obj = read(p); errs = check_pairs(B, cards[str(B["q"])], obj)
        except Exception as e:
            errs = [f"JSON 解析失败：{e}"]
        if errs:
            report.append((f"out/{B['name']}.json", errs)); nxt = nxt or f"prompts/{B['name']}.md"
        else:
            done[B["name"]] = obj
    return cards, done, report, nxt


def export(model, cards, done):
    out_cards, labels = {}, {}
    for q in QIDS:
        c = cards[str(q)]
        readings = [{"id": r["id"], "name": str(r["name"]).strip(), "addedLate": False} for r in c["readings"]]
        nxt = max([int(r["id"][1:]) for r in readings] + [0]) + 1
        by_name = {}
        for B in (B for B in META["batches"] if B["q"] == q):
            r = done[B["name"]]
            m = {}
            for x in r.get("new_readings", []):
                name = str(x["name"]).strip()
                if name not in by_name:
                    by_name[name] = f"r{nxt}"; readings.append({"id": f"r{nxt}", "name": name, "addedLate": True, "batch": B["b"]}); nxt += 1
                m[x["id"]] = by_name[name]
            for l in r["pairs"]:
                lab = {"state": l["state"], "readings": [m.get(x, x) for x in l["readings"]], "tg": l["tg"], "sv": l["sv"],
                       "why": l["why"], "src": l.get("src") or "", "note": l.get("note") or "", "batch": B["b"]}
                if l.get("same"): lab["same"] = l["same"]
                labels[l["uid"]] = lab
        out_cards[str(q)] = {"readings": readings, "ambiguity": c["ambiguity"], "enumerable": c.get("enumerable") if c["ambiguity"] == "multi" else None,
                             "etype": c["etype"], "intent": c.get("intent") or "", "why": c["why"].strip(), "src": c.get("src") or "", "note": c.get("note") or "", "done": True}
    out = {"annotator": "llm:" + model, "source": "agent_pack", "dataVersion": META["dataVersion"], "batching": META["batching"],
           "search": {"cards": "allowed", "pairs": "allowed"}, "complete": True, "exported": now(), "cards": out_cards, "labels": labels}
    fn = os.path.join(HERE, f"labels_llm_{re.sub(r'[^\w.-]+', '_', model)}_{now()[:16].replace(':', '-').replace('T', '-')}.json")
    json.dump(out, open(fn, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"已导出 {fn}（{len(labels)} 对）")


def main():
    cards, done, report, nxt = load_all()
    for f, errs in report:
        print(f"{f} 没有通过检查：")
        for e in errs: print("  - " + e)
    print(f"查询卡：{'通过' if cards else '未完成'}；候选：{len(done)} / {len(META['batches'])} 批通过。")
    if nxt:
        print(f"下一个要做（或要改）的：{nxt}")
    if len(sys.argv) >= 3 and sys.argv[1] == "export":
        if nxt or report:
            sys.exit("还没全部通过，不能导出。")
        export(sys.argv[2], cards, done)
    elif not nxt and not report:
        print("全部通过。运行 python check.py export <模型名> 导出。")


if __name__ == "__main__":
    main()
