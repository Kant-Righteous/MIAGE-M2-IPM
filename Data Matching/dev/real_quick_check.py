"""Run dev/quick_check.ipynb in a real ipykernel with the real models, then print a summary.

The notebook runs unchanged except BENCHMARK_SIZE, which is set to 0 (skip the speed benchmark) unless `bench=N` is given.
Args: `short` switches the generative prompt; `bench=N` also runs the speed benchmark (step 4) on N pairs;
`dump=PATH` saves the sample's probabilities, verdicts and truth to a pickle for offline checks."""
import json, queue, time
from pathlib import Path
from jupyter_client.manager import start_new_kernel

ROOT = Path(r"D:/CZY/Learn/MIAGE-M2-IPM/Data Matching")
quick = json.load(open(ROOT / "dev" / "quick_check.ipynb", encoding="utf-8"))
import sys
cells = [(c["id"], "".join(c["source"])) for c in quick["cells"] if c["cell_type"] == "code"]
args = sys.argv[1:]
if "short" in args:
    anchor = 'order = [c["id"] for c in main_cells]'
    inject = anchor + "\n" + 'sources = {k: v.replace(PROMPT_OLD, PROMPT_NEW) for k, v in sources.items()}'
    cells.insert(0, ("prompt-switch", "PROMPT_OLD = 'generative_prompt = \"criteria\"'\nPROMPT_NEW = 'generative_prompt = \"short\"'"))
    cells = [(cid, code.replace(anchor, inject)) for cid, code in cells]
    assert any("short" in code for _, code in cells)
bench = next((int(a.split("=", 1)[1]) for a in args if a.startswith("bench=")), 0)
assert sum("BENCHMARK_SIZE = 300 " in code for _, code in cells) == 1
cells = [(cid, code.replace("BENCHMARK_SIZE = 300 ", f"BENCHMARK_SIZE = {bench} ")) for cid, code in cells]
dump = next((a.split("=", 1)[1] for a in args if a.startswith("dump=")), "")
summary = f"DUMP = {dump!r}\n" + r'''
import pandas as pd
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 20)
print(pd.DataFrame.from_dict(gray_rows, orient="index").to_string())
p = review_probabilities.copy(); p["真实配对"] = actual
print(p.groupby("真实配对").mean().round(3).T.to_string())
print("NaN per model:", review_probabilities.isna().sum().to_dict())
print(ranking_table.round(4).to_string())
print(mcnemar_table.to_string())
print(bootstrap_table.to_string())
print(efficiency_table.round(3).to_string())
print(selection_table.to_string())
print(backbone_table.to_string())
if BENCHMARK_SIZE:
    print(speed_table.round(3).to_string())
    print(pd.DataFrame(speed_repeats).round(3).to_string())
if DUMP:
    pd.concat({"概率": review_probabilities, "判断": votes}, axis=1).assign(真实配对=actual).to_pickle(DUMP)
    print("saved", DUMP)
'''
cells.append(("summary", summary))
km, kc = start_new_kernel(kernel_name="python3", cwd=str(ROOT / "dev"))
try:
    for cid, code in cells:
        t0 = time.perf_counter()
        msg_id = kc.execute(code)
        texts, err = [], None
        while True:
            try:
                m = kc.get_iopub_msg(timeout=1500)
            except queue.Empty:
                err = "timeout"; break
            if m["parent_header"].get("msg_id") != msg_id:
                continue
            t, c = m["msg_type"], m["content"]
            if t == "stream":
                texts.append(c["text"])
            elif t in ("display_data", "execute_result"):
                d = c.get("data", {}); texts.append("[image]\n" if "image/png" in d else d.get("text/plain", "") + "\n")
            elif t == "update_display_data":
                last_progress = c.get("data", {}).get("text/plain", "")
            elif t == "error":
                err = f'{c["ename"]}: {c["evalue"]}\n' + "\n".join(c["traceback"][-3:])
            elif t == "status" and c["execution_state"] == "idle":
                break
        out = "".join(x for x in texts if "Warning" not in x and "warn" not in x and "Loading weights" not in x and "[transformers]" not in x)
        print(f"===== {cid} ({time.perf_counter() - t0:.1f}s) error={err}")
        if cid == "quick-run":
            print(locals().get("last_progress", ""))
        print(out[-6000:] if cid in ("summary", "quick-load", "quick-run") else out[-1500:])
        if err:
            break
finally:
    kc.stop_channels(); km.shutdown_kernel(now=True)
