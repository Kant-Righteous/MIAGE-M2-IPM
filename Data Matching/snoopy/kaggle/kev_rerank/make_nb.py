"""生成 snoopy-wikitable-kev.ipynb：用 Kev 决策模型复核 742 对候选并重新排序。改完重新生成。

用法：python make_nb.py snoopy-wikitable-kev.ipynb
本地试跑（不装 Kev，用随机概率代替，只检查代码能不能跑通，数字没有意义）：
  KEV_FAKE=1 SNOOPY_DATA=../../labeling SNOOPY_MODEL=../snoopy_model/output 用 nbclient 执行
推送到 Kaggle：在上一级 snoopy/kaggle/ 里运行 kaggle kernels push -p kev_rerank（Windows 上 -p 要用相对路径）
"""
import sys
import nbformat as nbf

cells = []
def md(s): cells.append(nbf.v4.new_markdown_cell(s.strip()))
def code(s): cells.append(nbf.v4.new_code_cell(s.strip()))

md(r"""
# Snoopy WikiTable：用 Kev 决策模型复核候选列

- **目的**：检验决策模型 Kev-0.8B 能否改进候选列的排序。Kev 在 FEBRL 记录链接实验的灰区判定中表现最好。
- **做法**：对 742 对已标注的查询列和候选列，向 Kev 提一个是 / 否问题：两列能否连接。Kev 返回"能连接"的概率，0.5 及以上视为判定能连接，与 FEBRL 实验相同。
- **Kev 看到的内容**：只有两列的值，没有表头，与 Snoopy 的输入条件相同。每列给出出现次数最多的前 30 个不同值，以及两列共有的值。
- **比较五种排序的 NDCG**（算法与报告 5.2 节相同）：基准答案、Snoopy、Kev 单独排序、Kev 复核基准答案、Kev 复核 Snoopy。复核只降级、不删除：Kev 判为不能连接的候选移到判为能连接的候选之后，两部分各自保持原来的顺序。
- **局限**：Kev 只能对已有候选重新排序，不能从数据湖中找到新的列。标签由三个大模型给出、分歧由人工裁决，Kev 也是语言模型，可能与它们犯同样的错误。
""")

code(r"""
import glob, json, os, subprocess, sys, time, urllib.request

FAKE = os.environ.get('KEV_FAKE') == '1'   # 本地试跑：不装 Kev，用随机概率代替，数字没有意义
KEV_COMMIT = '8a7112ba714dabcf36c3ea76c31088f55c023ac6'   # Kev 源码版本（2026-12-09 的 main）
KEV_RUN = 'jaredpalmer/kev-0.8b@v1.0'                      # 与 FEBRL 实验相同的权重
KEV_URL = 'http://127.0.0.1:8008/v1'
t0 = time.time()
server = None
if not FAKE:
    # Kev 要求 torch < 2.9，装进单独的虚拟环境，不改动 Kaggle 自带的环境
    PY = '/tmp/kevenv/bin/python'
    if not os.path.exists(PY):
        subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'uv'], check=True)
        subprocess.run([sys.executable, '-m', 'uv', 'venv', '-q', '/tmp/kevenv', '--python', sys.executable], check=True)
        subprocess.run([sys.executable, '-m', 'uv', 'pip', 'install', '-q', '--python', PY,
                        f'kev[serve] @ git+https://github.com/jaredpalmer/kev@{KEV_COMMIT}'], check=True)
    print(f'Kev 安装完成：{time.time() - t0:.0f} 秒')
    # T4 不支持 bf16 硬件加速，用 fp32；输入超长时只读前面的部分，并在结果里记下
    env = dict(os.environ, HF_HOME='/tmp/hf', KEV_DTYPE='fp32', KEV_TRUNCATE_STATES='1')
    log = open('/tmp/kev_serve.log', 'w')
    server = subprocess.Popen([PY, '-m', 'kev.serve', '--run', KEV_RUN, '--device', 'cuda', '--host', '127.0.0.1', '--port', '8008'],
                              env=env, stdout=log, stderr=subprocess.STDOUT)
    deadline = time.time() + 1800
    while True:
        try:
            cards = json.load(urllib.request.urlopen(KEV_URL + '/models', timeout=5))['models']
            break
        except Exception:
            if server.poll() is not None or time.time() > deadline:
                print(open('/tmp/kev_serve.log', encoding='utf-8', errors='replace').read()[-4000:])
                raise RuntimeError('Kev 服务启动失败，日志见上。')
            time.sleep(3)
    card = cards[0]
    print('Kev 服务已启动：', {k: card.get(k) for k in ('name', 'run', 'base', 'device', 'dtype')}, f'（{time.time() - t0:.0f} 秒）')
""")

code(r"""
import numpy as np, pandas as pd

def find(name, env):
    hits = glob.glob(f'/kaggle/input/**/{name}', recursive=True)
    return os.path.dirname(hits[0]) if hits else os.environ.get(env, '.')

DATA, MODEL = find('final_labels.csv', 'SNOOPY_DATA'), find('snoopy_scores.csv', 'SNOOPY_MODEL')
OUT = '/kaggle/working' if os.path.isdir('/kaggle/working') else '.'
lab = pd.read_csv(f'{DATA}/final_labels.csv')
lab = lab.merge(pd.read_csv(f'{MODEL}/snoopy_scores.csv')[['uid', 'snoopy']], on='uid')
s = open(f'{DATA}/pairs.js', encoding='utf-8').read()
raw = json.loads(s[s.index('{'):s.rindex('}') + 1])
QV = {q['id']: q['values'] for q in raw['queries']}                   # 每个值和它出现的次数
TV = {int(k): vs for k, vs in raw['targets'].items()}

QUESTION = {'joinable': {
    'type': 'noul', 'instructions': 'Can Column A and Column B be joined?',
    'criteria': {'true': 'Both columns list the same kind of real-world objects, so joining them is meaningful.',
                 'false': 'The columns refer to different kinds of objects, or only share some names by coincidence.'}}}

def by_count(vs):
    return [v for v, n in sorted(vs, key=lambda x: -x[1])]

def state_text(q, t):
    a, b = by_count(QV[q]), by_count(TV[t])
    in_b = set(b)
    payload = {'Column A': {'distinct values': len(a), 'most frequent values': a[:30]},
               'Column B': {'distinct values': len(b), 'most frequent values': b[:30]},
               'Values found in both columns': [v for v in a if v in in_b][:30]}
    return ('Each column comes from a Wikipedia table; the headers are not available. '
            'Values are listed from most to least frequent.\n' + json.dumps(payload, ensure_ascii=False))

print(state_text(44, 76582)[:600])   # Q44 和法国市镇人口表，看一眼 Kev 读到的内容
""")

md(r"""
## 1. 让 Kev 给 742 对打分
""")

code(r"""
def ask(state):
    body = json.dumps({'model': card['name'], 'state': state, 'questions': QUESTION}).encode('utf-8')
    req = urllib.request.Request(KEV_URL + '/systemone', body, {'content-type': 'application/json'})
    r = json.load(urllib.request.urlopen(req, timeout=600))
    return float(r['answers']['joinable']['noul']), r['usage']['input_tokens'], bool(r.get('truncated'))

t1 = time.time()
if FAKE:
    rng = np.random.default_rng(0)
    res = [(float(np.clip(0.15 + 0.35 * g + rng.normal(0, 0.25), 0, 1)), 0, False) for g in lab.grade]
else:
    res = [ask(state_text(q, t)) for q, t in zip(lab['query'], lab.target)]
    server.terminate(); server.wait(timeout=60)
lab['kev_p'] = [r[0] for r in res]
lab['input_tokens'] = [r[1] for r in res]
lab['truncated'] = [r[2] for r in res]
lab['kev_yes'] = lab.kev_p >= 0.5
print(f'742 对打分完成：{time.time() - t1:.0f} 秒；平均输入 {lab.input_tokens.mean():.0f} 词元，最长 {lab.input_tokens.max()}，被截断 {int(lab.truncated.sum())} 对')
lab[['uid', 'query', 'target', 'grade', 'index_rank', 'snoopy', 'kev_p', 'kev_yes', 'input_tokens', 'truncated']].to_csv(f'{OUT}/kev_scores.csv', index=False)
""")

md(r"""
## 2. Kev 的判定和标注是否一致

行是标注分数，列是 Kev 的判定（概率 ≥ 0.5 为能连接）。
""")

code(r"""
ct = pd.crosstab(lab.grade.map({2: '2 分（能连）', 1: '1 分（部分能连）', 0: '0 分（不能连）'}),
                 lab.kev_yes.map({True: 'Kev：能连接', False: 'Kev：不能连接'}))
display(ct.reindex(['2 分（能连）', '1 分（部分能连）', '0 分（不能连）']))
y = lab[lab.kev_yes]
print(f'Kev 判为能连接的 {len(y)} 对中，{(y.grade == 2).mean():.1%} 标为 2 分，{(y.grade == 0).mean():.1%} 标为 0 分；'
      f'标为 2 分的 {int((lab.grade == 2).sum())} 对中，Kev 判为能连接的占 {lab[lab.grade == 2].kev_yes.mean():.1%}')
""")

md(r"""
## 3. 重新排序后的 NDCG

NDCG 衡量能连接的候选是否排在前面：能连接、部分能连接、不能连接分别计 3、1、0 分，排名越靠前权重越大，理想排序为 1。15 个查询分两层抽样，总分按层加权（A 层 5、B 层 23）。基准答案只排它自己名单里的候选，其余排序覆盖全部已标注候选。
""")

code(r"""
import math
import urllib.request as _u
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm

def cjk_font():
    for f in fm.fontManager.ttflist:
        if any(k in f.name for k in ('Noto Sans CJK', 'Noto Sans SC', 'Source Han Sans', 'WenQuanYi', 'Microsoft YaHei', 'SimHei')):
            return f.name
    path = '/tmp/NotoSansSC-Regular.otf'
    _u.urlretrieve('https://github.com/notofonts/noto-cjk/raw/main/Sans/SubsetOTF/SC/NotoSansSC-Regular.otf', path)
    fm.fontManager.addfont(path)
    return fm.FontProperties(fname=path).get_name()

plt.rcParams.update({'font.family': cjk_font(), 'axes.unicode_minus': False, 'figure.dpi': 110, 'axes.spines.top': False,
                     'axes.spines.right': False, 'font.size': 11, 'axes.titlesize': 13, 'svg.fonttype': 'path'})
try:
    from matplotlib_inline.backend_inline import set_matplotlib_formats
    set_matplotlib_formats('svg')
except ImportError:
    pass

def ndcg(ranked, pool, k):
    dcg = sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(ranked[:k]))
    ideal = sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(sorted(pool, reverse=True)[:k]))
    return dcg / ideal if ideal else float('nan')

def demote(d, order, ascending):   # Kev 判为不能连接的移到后面，两部分各自保持原顺序
    return d.assign(_no=d.kev_p < 0.5).sort_values(['_no', order], ascending=[True, ascending])

METHODS = {'基准答案': lambda g: g[g.index_rank.notna()].sort_values('index_rank'),
           'Kev 复核基准答案': lambda g: demote(g[g.index_rank.notna()], 'index_rank', True),
           'Snoopy': lambda g: g.sort_values('snoopy', ascending=False),
           'Kev 复核 Snoopy': lambda g: demote(g, 'snoopy', False),
           'Kev 单独排序': lambda g: g.sort_values('kev_p', ascending=False)}
rows = [{'query': q, 'stratum': g.stratum.iloc[0], '排序': m, 'k': k, 'v': ndcg(order(g).grade.tolist(), g.grade.tolist(), k)}
        for q, g in lab.groupby('query') for m, order in METHODS.items() for k in (10, 25)]
nd = pd.DataFrame(rows)
W = {'A': 5, 'B': 23}
def weighted(d):
    m = d.groupby('stratum').v.mean()
    return sum(m[s] * W[s] for s in W) / sum(W.values())
table = pd.DataFrame({f'NDCG@{k}': [weighted(nd[(nd['排序'] == m) & (nd.k == k)]) for m in METHODS] for k in (10, 25)}, index=list(METHODS))

fig, ax = plt.subplots(figsize=(10, 3.8))
x = np.arange(len(METHODS))
for j, (k, c) in enumerate([('NDCG@10', '#9cc5f0'), ('NDCG@25', '#257de0')]):
    bars = ax.bar(x + (j - 0.5) * 0.36, table[k], width=0.36, color=c, label=k)
    ax.bar_label(bars, fmt='%.3f', fontsize=9, padding=2)
ax.set_xticks(x, list(METHODS)); ax.set_ylim(0, 1.08); ax.set_ylabel('NDCG（按层加权）')
ax.set_title('742 对已标注候选上的排序质量')
ax.legend(frameon=False, ncol=2, loc='upper center', bbox_to_anchor=(0.5, -0.12))
plt.tight_layout(); plt.show()
display(table.round(3))
per = nd[nd.k == 25].pivot(index='query', columns='排序', values='v')[list(METHODS)]
per.index = [f'Q{q:02d}' for q in per.index]
display(per.round(3))
""")

nb = nbf.v4.new_notebook(cells=cells, metadata={
    'kernelspec': {'name': 'python3', 'display_name': 'Python 3', 'language': 'python'},
    'language_info': {'name': 'python'}})
nbf.write(nb, sys.argv[1])
print('wrote', sys.argv[1], len(cells), 'cells')
