"""生成 snoopy-wikitable-model.ipynb（第二部分：运行 Snoopy 模型）。notebook 的内容都在这里改，改完重新生成。

用法：python make_nb.py snoopy-wikitable-model.ipynb
本地试跑（不下载 fastText，用随机向量代替，只检查代码能不能跑通，数字没有意义）：
  SNOOPY_STUB=1 SNOOPY_DATA=../../labeling SNOOPY_LAKE=../../wikitable 用 nbclient 执行
推送到 Kaggle：在上一级 snoopy/kaggle/ 里运行 kaggle kernels push -p snoopy_model（Windows 上 -p 要用相对路径）
"""
import sys
import nbformat as nbf

cells = []
def md(s): cells.append(nbf.v4.new_markdown_cell(s.strip()))
def code(s): cells.append(nbf.v4.new_code_cell(s.strip()))

md(r"""
# Snoopy WikiTable 第二部分：运行 Snoopy 模型，用我们的标签评它

第一部分只检查了基准自带的**公式答案** `index.csv`。这一部分运行 **Snoopy 模型**本身，用同一套标签（742 对，15 个查询，0/1/2 分）评它排得好不好。

- **用的是作者发布的模型，没有重新训练**：仓库里的 `check/WikiTable/t=0.2_gendata_mat_leveltrained.pth`。
- **打分方法和作者代码一样**：
  1. 每个格子用 fastText（`cc.en.300.bin`）变成 300 维向量；
  2. 模型里有 90 组、每组 50 个学好的向量。格子和每组比，取这组里最大的相似度，得到 90 个数；
  3. 一列所有格子的 90 个数加起来，再归一化，就是这一列的向量；
  4. 两列的分数 = 两个向量的点积，越大越像能连。
- 作者仓库的代码直接跑不起来（引用了不存在的 `data2` 模块和没定义的参数 `box_d`），所以这里照着它的 `forward` 函数重写了打分，只有十几行。
- 这一部分回答两个问题：
  1. 在我们标过的 742 对里，Snoopy 排得比公式答案好吗？（NDCG，算法和第一部分一样）
  2. 在整个数据湖里，Snoopy 的前 25 名有多少是我们标过的？没标过的算"未知"，**不当 0 分**。
- 运行要下载约 4.5 GB 的 fastText 模型，给约 287 万个不同的格子算向量，只用 CPU。
""")

code(r"""
import csv, glob, os, subprocess, sys, time, urllib.request
import numpy as np, pandas as pd, torch
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from matplotlib.patches import Patch

def cjk_font():
    # 图里要显示中文：先找系统里已有的中文字体，没有就下载 Noto Sans SC 常规体（开源字体，需要打开 Internet）
    for f in fm.fontManager.ttflist:
        if any(k in f.name for k in ('Noto Sans CJK', 'Noto Sans SC', 'Source Han Sans', 'WenQuanYi', 'Microsoft YaHei', 'SimHei')):
            return f.name
    path = '/tmp/NotoSansSC-Regular.otf'
    urllib.request.urlretrieve('https://github.com/notofonts/noto-cjk/raw/main/Sans/SubsetOTF/SC/NotoSansSC-Regular.otf', path)
    fm.fontManager.addfont(path)
    return fm.FontProperties(fname=path).get_name()

def find(name, env):
    hits = glob.glob(f'/kaggle/input/**/{name}', recursive=True)
    return os.path.dirname(hits[0]) if hits else os.environ.get(env, '.')

DATA, LAKE = find('final_labels.csv', 'SNOOPY_DATA'), find('target.csv', 'SNOOPY_LAKE')
STUB = os.environ.get('SNOOPY_STUB') == '1'   # 本地试跑：用随机向量代替 fastText，数字没有意义
OUT = '/kaggle/working' if os.path.isdir('/kaggle/working') else '.'

lab = pd.read_csv(f'{DATA}/final_labels.csv')
lab['in_list'] = lab.index_rank.notna()
NAMES = {1: '瑞士的州', 3: '球员生涯俱乐部（荷/英）', 4: '爱尔兰四省', 6: '软件系统需求项', 7: '球员生涯俱乐部（爱尔兰）',
         13: '美国大学体育联盟', 15: '新西兰地区', 17: '球员生涯俱乐部（意/法/俄）', 18: '瑞典足球俱乐部', 27: '游戏公司',
         38: '橄榄球位置', 43: '古典音乐体裁', 44: '法国足球俱乐部', 45: '英国政府官职', 46: 'LGBT 权利指标'}
lab['qname'] = lab['query'].map(lambda q: f'Q{q:02d} {NAMES[q]}')
COL = {2: '#257de0', 1: '#c9c9c9', 0: '#ec4647'}
UNKNOWN = '#f4f0e6'
plt.rcParams.update({'font.family': cjk_font(), 'axes.unicode_minus': False, 'figure.dpi': 110, 'axes.spines.top': False, 'axes.spines.right': False,
                     'font.size': 11, 'axes.titlesize': 13, 'svg.fonttype': 'path'})
try:  # 图输出成矢量格式（SVG），放大也清楚
    from matplotlib_inline.backend_inline import set_matplotlib_formats
    set_matplotlib_formats('svg')
except ImportError:
    pass

csv.field_size_limit(sys.maxsize)
def read(name):  # 和作者代码一样：每一行是一列，逗号分隔的是格子
    with open(f'{LAKE}/{name}', encoding='utf-8') as f:
        return list(csv.reader(f))
Q, T = read('query.csv'), read('target.csv')
I = [[int(x) for x in r if x.strip()] for r in read('index.csv')]
print(f'标签 {len(lab)} 对，{lab["query"].nunique()} 个查询；数据湖 {len(T):,} 列、{sum(map(len, T)):,} 个格子；查询 {len(Q)} 个')
print(f'数据来自 {DATA} 和 {LAKE}；{"本地试跑（随机向量）" if STUB else "fastText 向量"}')
""")

md(r"""
## 1. 下载模型，给每列打分

这一格最慢：下载 fastText 模型（约 4.5 GB，解压后约 7 GB，放在 `/tmp`，不占输出空间），然后给所有不同的格子算向量。一样的字符串向量一样，所以只算一次。
""")

code(r"""
t0 = time.time()
CKPT = '/tmp/snoopy_wikitable.pth'
if not os.path.exists(CKPT):
    urllib.request.urlretrieve('https://raw.githubusercontent.com/ZJU-DAILY/Snoopy/main/check/WikiTable/t%3D0.2_gendata_mat_leveltrained.pth', CKPT)
P = torch.load(CKPT, map_location='cpu')['proxy_sets'].float()   # 90 组 × 50 个 × 300 维
H_SETS, M_EL, D = P.shape
print('模型参数', tuple(P.shape))

vocab = {}
def encode(cols):  # 把所有格子换成编号（一样的字符串同一个编号），返回编号和每列的格子数
    ids = np.fromiter((vocab.setdefault(v, len(vocab)) for c in cols for v in c), dtype=np.int64)
    return ids, np.array([len(c) for c in cols])
q_ids, q_len = encode(Q)
t_ids, t_len = encode(T)
vals = list(vocab)
print(f'不同的格子 {len(vals):,} 个')

if STUB:
    E = np.random.default_rng(0).standard_normal((len(vals), D), dtype=np.float32) * 0.05
else:
    FT = '/tmp/cc.en.300.bin'
    if not os.path.exists(FT):
        subprocess.run(f'curl -sSL https://dl.fbaipublicfiles.com/fasttext/vectors-crawl/cc.en.300.bin.gz | gunzip -c > {FT}', shell=True, check=True)
    print(f'fastText 下载完：{time.time() - t0:.0f} 秒')
    try:
        import fasttext
    except ImportError:
        subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'fasttext-wheel'], check=False)
        try:
            import fasttext
        except ImportError:
            subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'fasttext'], check=True)
            import fasttext
    ft = fasttext.load_model(FT)
    E = np.empty((len(vals), D), dtype=np.float32)
    for i, v in enumerate(vals):   # 和作者代码一样：换行换成空格，不归一化
        E[i] = ft.get_sentence_vector(v.replace('\n', ' '))
    del ft
print(f'格子向量算完：{time.time() - t0:.0f} 秒')

# Snoopy 的 forward：每个格子和 90 组向量比，每组取最大的相似度
Pf = P.reshape(-1, D)
Hc = np.empty((len(vals), H_SETS), dtype=np.float32)
with torch.no_grad():
    for s in range(0, len(vals), 20000):
        Hc[s:s + 20000] = (torch.from_numpy(E[s:s + 20000]) @ Pf.T).view(-1, H_SETS, M_EL).max(dim=2).values.numpy()
del E

def column_vectors(ids, lens):  # 一列所有格子（重复的也算）加起来，再归一化
    seg = torch.from_numpy(np.repeat(np.arange(len(lens)), lens))
    out = torch.zeros(len(lens), H_SETS)
    for s in range(0, len(ids), 1_000_000):
        out.index_add_(0, seg[s:s + 1_000_000], torch.from_numpy(Hc[ids[s:s + 1_000_000]]))
    return torch.nn.functional.normalize(out, dim=1)
Qv, Tv = column_vectors(q_ids, q_len), column_vectors(t_ids, t_len)
S = (Qv @ Tv.T).numpy()   # 每个查询对每一列的分数
print(f'打分完成：{time.time() - t0:.0f} 秒')

# 先核对：用作者自己的指标（前 25 名和 index.csv 前 25 名的重合率），确认重写的打分没走样
top = np.argsort(-S, axis=1)[:, :25]
hit = sum(len(set(top[i]) & set(I[i][:25])) for i in range(len(Q)))
print(f'Recall@25（作者的指标，对照 index.csv）：{hit / (len(Q) * 25):.1%}')
""")

md(r"""
## 2. 在我们标过的 742 对里，谁排得好

每个查询的候选池（约 50 列）都标过了，所以可以在池子里比三种排序：

- **公式答案**：`index.csv` 的顺序；
- **一样的值个数**：只数和查询一模一样的值（第一部分说过，它的前 25 名和公式答案一样）；
- **Snoopy**：按模型分数从高到低。

指标是 NDCG，和第一部分算法一样：能连得 3 分、部分能连得 1 分（2^分数−1），越好的排得越靠前越高，满分 1；"理想排序"用整个池子算。15 个查询分两层抽的，汇总时 A 层权重 5、B 层权重 23。
""")

code(r"""
import math
lab['snoopy'] = [float(S[q, t]) for q, t in zip(lab['query'], lab.target)]
lab['snoopy_lake_rank'] = [int((S[q] > s).sum()) + 1 for q, s in zip(lab['query'], lab.snoopy)]

def ndcg(ranked, pool, k):
    dcg = sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(ranked[:k]))
    ideal = sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(sorted(pool, reverse=True)[:k]))
    return dcg / ideal if ideal else float('nan')

METHODS = {'公式答案': lambda g: g[g.in_list].sort_values('index_rank'),
           '一样的值个数': lambda g: g.sort_values('proxy_rank'),
           'Snoopy': lambda g: g.sort_values('snoopy', ascending=False)}
rows = []
for q, g in lab.groupby('query'):
    for m, order in METHODS.items():
        ranked = order(g).grade.tolist()
        rows.append({'查询': g.qname.iloc[0], 'stratum': g.stratum.iloc[0], '排序': m,
                     'NDCG@10': ndcg(ranked, g.grade.tolist(), 10), 'NDCG@25': ndcg(ranked, g.grade.tolist(), 25)})
nd = pd.DataFrame(rows)
W = {'A': 5, 'B': 23}
def weighted(df, col):
    m = df.groupby('stratum')[col].mean()
    return sum(m[s] * W[s] for s in W) / sum(W.values())
summary = pd.DataFrame({k: [weighted(nd[nd['排序'] == m], k) for m in METHODS] for k in ('NDCG@10', 'NDCG@25')}, index=list(METHODS))

fig, ax = plt.subplots(figsize=(8, 3.6))
x = np.arange(len(METHODS))
for j, (k, c) in enumerate([('NDCG@10', '#9cc5f0'), ('NDCG@25', '#257de0')]):
    bars = ax.bar(x + (j - 0.5) * 0.36, summary[k], width=0.36, color=c, label=k)
    ax.bar_label(bars, fmt='%.3f', fontsize=9, padding=2)
ax.set_xticks(x, list(METHODS)); ax.set_ylim(0, 1.08); ax.set_ylabel('NDCG（加权平均）')
ax.set_title('742 对里的排序质量：越高越好')
ax.legend(frameon=False, ncol=2, loc='upper center', bbox_to_anchor=(0.5, -0.12))
plt.tight_layout(); plt.show()
display(summary.round(3))
display(nd.pivot(index='查询', columns='排序', values='NDCG@25')[list(METHODS)].round(3))
""")

md(r"""
## 3. 在整个数据湖里，Snoopy 的前 25 名是什么

上一节只在候选池里比。可 Snoopy 在整个数据湖（约 22.8 万列）里找，它的前 25 名不一定在池子里。池子是按"公式答案 + 一样的值最多的前 50 名"建的，**池子外的列我们没有标**，所以这里分四种：能连、部分能连、不能连（都是标过的），和**未知（没标过，不等于不能连）**。
""")

code(r"""
grade = {(q, t): g for q, t, g in zip(lab['query'], lab.target, lab.grade)}
rows = []
for q in sorted(NAMES):
    for r, t in enumerate(np.argsort(-S[q])[:25], 1):
        rows.append({'query': q, 'rank': r, 'target': int(t), 'score': float(S[q, t]), 'grade': grade.get((q, int(t)))})
top25 = pd.DataFrame(rows)
top25['qname'] = top25['query'].map(lambda q: f'Q{q:02d} {NAMES[q]}')
cnt = top25.assign(k=top25.grade.map({2: '能连', 1: '部分能连', 0: '不能连'}).fillna('未知')) \
           .pivot_table(index='qname', columns='k', values='rank', aggfunc='count', fill_value=0) \
           .reindex(columns=['能连', '部分能连', '不能连', '未知'], fill_value=0)
cnt = cnt.sort_values(['未知', '能连'], ascending=[True, False])

fig, ax = plt.subplots(figsize=(10, 6))
left = np.zeros(len(cnt))
for k, c in [('能连', COL[2]), ('部分能连', COL[1]), ('不能连', COL[0]), ('未知', UNKNOWN)]:
    ax.barh(range(len(cnt)), cnt[k], left=left, color=c, edgecolor='#bbbbbb' if k == '未知' else 'white', label=k)
    left += cnt[k].values
ax.set_yticks(range(len(cnt)), cnt.index); ax.invert_yaxis(); ax.set_xlim(0, 25)
ax.set_xlabel('Snoopy 前 25 名里的列数'); ax.spines['left'].set_visible(False); ax.tick_params(axis='y', length=0)
ax.set_title('Snoopy 在整个数据湖里的前 25 名（未知 = 没标过，不当 0 分）')
ax.legend(ncol=4, loc='upper center', bbox_to_anchor=(0.5, -0.1), frameon=False)
plt.tight_layout(); plt.show()
tot = cnt.sum()
print(f'15 个查询共 {int(tot.sum())} 列：能连 {tot["能连"]}，部分能连 {tot["部分能连"]}，不能连 {tot["不能连"]}，未知 {tot["未知"]}（{tot["未知"] / tot.sum():.0%}）')
""")

md(r"""
## 4. 输出文件和局限

- `snoopy_scores.csv`：742 对的 Snoopy 分数，以及这一列在整个数据湖里排第几（`snoopy_lake_rank`）。
- `snoopy_top25.csv`：15 个查询在整个数据湖里的 Snoopy 前 25 名，`grade` 为空表示没标过（未知）。

**局限**：

- 候选池是按"公式答案 + 一样的值最多的前 50 名"建的，偏向公式那边：Snoopy 找到的、一样的值少的列，多半不在池子里，没被标过。所以第 2 节只能比"在池子里谁排得好"，Snoopy 在池子外找到的列不算分；第 3 节的"未知"就是这部分。
- 标签是三家大模型标的，人只裁决了它们意见不一致的地方。
- 15 个查询是抽样的，汇总时按分层加权。
""")

code(r"""
lab[['uid', 'query', 'target', 'grade', 'index_rank', 'proxy_rank', 'snoopy', 'snoopy_lake_rank']].to_csv(f'{OUT}/snoopy_scores.csv', index=False)
top25.drop(columns='qname').to_csv(f'{OUT}/snoopy_top25.csv', index=False)
print('已写出', f'{OUT}/snoopy_scores.csv', f'{OUT}/snoopy_top25.csv')
""")

nb = nbf.v4.new_notebook(cells=cells, metadata={
    'kernelspec': {'name': 'python3', 'display_name': 'Python 3', 'language': 'python'},
    'language_info': {'name': 'python'}})
nbf.write(nb, sys.argv[1])
print('wrote', sys.argv[1], len(cells), 'cells')
