"""生成 snoopy-wikitable-label-report.ipynb。notebook 的内容都在这里改，改完重新生成。

用法：python make_nb.py snoopy-wikitable-label-report.ipynb
本地试跑：SNOOPY_DATA=../../labeling SNOOPY_MODEL=../snoopy_model/output python run_nb.py snoopy-wikitable-label-report.ipynb figs（图存到 figs/）
第 5 节读 snoopy_model 那个 notebook 的输出（Kaggle 上通过 kernel_sources 挂进来；本地用 snoopy_model/output/ 里下载好的两个 CSV）。
推送到 Kaggle：在上一级 snoopy/kaggle/ 里运行 kaggle kernels push -p label_report（Windows 上 -p 要用相对路径）
"""
import base64, os, sys
import nbformat as nbf

cells = []
def md(s): cells.append(nbf.v4.new_markdown_cell(s.strip()))
def code(s): cells.append(nbf.v4.new_code_cell(s.strip()))

md(r"""
# Snoopy WikiTable：基准自带的标准答案和 Snoopy 模型，用我们的标签检查

**结论：基准自带的标准答案 `index.csv` 有错的；而且有好的没收进来，坏的反而排在前面。Snoopy 模型和它差不多，没有明显更好。** 第 3 节用两张图证明前两点，第 4 节举几个典型例子，第 5 节看 Snoopy 模型。

第 3、4 节只检查 `index.csv`，**没有运行 Snoopy 模型**；第 5 节才运行 Snoopy 模型。两者不要混：`index.csv` 是基准自带的答案，Snoopy 是被评测的模型。

## 1. 问题

- **Snoopy**（ZJU-DAILY，arXiv 2502.16813）做的是：给一个查询列，在数据湖（WikiTable，约 22.8 万列，没有表头）里找能和它连接（join）的列。
- 论文作者给每个查询附了一份标准答案 `index.csv`，下文叫**公式答案**。它不是人标的，而是按公式算的：两个格子的 fastText 向量余弦 ≥ 0.98 就算匹配，再按"查询列里有多少行能匹配上"排序，取前约 25–35 列。
- 余弦 ≥ 0.98 实际上只有两个格子的词完全一样才达得到：15 个查询里，只按"有几个值一模一样"排出来的前 25 名，和公式答案的前 25 名完全相同。所以公式答案就是在数一样的值。
- 只数一样的值，会出两种问题：
  - **收错**：值一样，东西不一样。例如爱尔兰的四个省和同名的橄榄球队；
  - **排错**：一样的值多、但不能连的列排在前面，一样的值少、但能连的列排在后面。
""")

code(r"""
import glob, os
import numpy as np, pandas as pd
import urllib.request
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

hits = glob.glob('/kaggle/input/**/final_labels.csv', recursive=True)
DATA = os.path.dirname(hits[0]) if hits else os.environ.get('SNOOPY_DATA', '.')

lab = pd.read_csv(f'{DATA}/final_labels.csv')

NAMES = {1: '瑞士的州', 3: '球员生涯俱乐部（荷/英）', 4: '爱尔兰四省', 6: '软件系统需求项', 7: '球员生涯俱乐部（爱尔兰）',
         13: '美国大学体育联盟', 15: '新西兰地区', 17: '球员生涯俱乐部（意/法/俄）', 18: '瑞典足球俱乐部', 27: '游戏公司',
         38: '橄榄球位置', 43: '古典音乐体裁', 44: '法国足球俱乐部', 45: '英国政府官职', 46: 'LGBT 权利指标'}
COL = {2: '#257de0', 1: '#c9c9c9', 0: '#ec4647'}
MISS = '#a9cdf5'
plt.rcParams.update({'font.family': cjk_font(), 'axes.unicode_minus': False, 'figure.dpi': 110, 'axes.spines.top': False, 'axes.spines.right': False,
                     'font.size': 11, 'axes.titlesize': 13, 'svg.fonttype': 'path'})
try:  # 图输出成矢量格式（SVG），放大也清楚
    from matplotlib_inline.backend_inline import set_matplotlib_formats
    set_matplotlib_formats('svg')
except ImportError:
    pass

lab['in_list'] = lab.index_rank.notna()
lab['qname'] = lab['query'].map(lambda q: f'Q{q:02d} {NAMES[q]}')
print(f'{len(lab)} 对，{lab["query"].nunique()} 个查询；数据来自 {DATA}；图中字体 {plt.rcParams["font.family"][0]}')
""")

# 流程图是一张做好的图片（flow.svg 是源文件，flow.png 由它导出），作为附件嵌在 Markdown 里，不用代码画。
# 图上的数字是写死的：标签变了要改 flow.svg，重新导出 flow.png。
FLOW = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'flow.png')
cells.append(nbf.v4.new_markdown_cell(
    "## 2. 我们怎么判断\n\n"
    "- 判断标准：两列指向**同一类东西**、合并起来有意义，才算能连。值一样只是证据。\n"
    "- 每个候选打 0 / 1 / 2 分：**2 = 能连，1 = 部分能连或说不准，0 = 不能连**。细则见 `labeling/GUIDELINE.md`。\n"
    "- 标签怎么来的：Claude、Gemini、GPT 三个大模型各自给 742 个候选打分；620 个三家打分一样，直接采用；122 个不一样，由人看了三家的理由后决定。\n\n"
    "![标注集的制作流程](attachment:flow.png)",
    attachments={'flow.png': {'image/png': base64.b64encode(open(FLOW, 'rb').read()).decode()}}))

md(r"""
## 3. 结果

### 3.1 公式答案里有错的

公式答案一共收进 469 列（15 个查询合起来），每一列我们都标过。按我们的标签，有 76 列根本不能连，**错误率 16%**，约每 6 列就有 1 列是错的。

错误率 = 不能连（0 分）的列 ÷ 公式答案收进的列。部分能连（1 分）不算错。
""")

code(r"""
L = lab[lab.in_list]
segs = [(2, '能连（2 分）', 'white'), (1, '部分能连（1 分）', 'black'), (0, '不能连（0 分）', 'white')]
fig, ax = plt.subplots(figsize=(10, 1.9))
left = 0
for g, name, txt in segs:
    v = L.grade.eq(g).sum()
    ax.barh(0, v, left=left, color=COL[g], edgecolor='white', linewidth=1.5, height=0.6)
    ax.text(left + v / 2, 0, f'{name}\n{v} 列（{v / len(L):.0%}）', ha='center', va='center', color=txt, fontsize=10)
    left += v
ax.set_xlim(0, len(L)); ax.set_yticks([]); ax.spines['left'].set_visible(False)
ax.set_xlabel('列数'); ax.set_title(f'公式答案收进的 {len(L)} 列：错误率 {L.grade.eq(0).mean():.0%}')
plt.tight_layout(); plt.show()
""")

md(r"""
### 3.2 有好的没收进来，坏的反而排在前面

我们不只标了公式答案收进的列，还标了排在它后面的列，所以能看到：**有些查询，后面没收进来的列里有更好的，前面收进来的列里却有更差的。** 也就是公式把差的排到了好的前面。

图里每行是一个查询，按公式的名次从左往右排，每个小方块是一列，颜色是我们的分数。黑色竖线是公式答案收到的地方，竖线左边收进了，右边没收。

- **颜色深的方块是排错的**：竖线右边比竖线左边最差的还好的列（好的没收进来），和竖线左边比竖线右边最好的还差的列（坏的排在前面）。
- 颜色浅的方块和排错无关。

竖线右边的顺序，用"一样的值个数"代替公式排（第 1 节说过，前 25 名两者完全一致；25 名以后没有验证）。
""")

code(r"""
from matplotlib.patches import Rectangle
from matplotlib.lines import Line2D
rows = []
for name, g in lab.groupby('qname'):
    inl = g[g.in_list].sort_values('index_rank'); out = g[~g.in_list].sort_values('proxy_rank')
    worst_in, best_out = inl.grade.min(), out.grade.max() if len(out) else -1
    rows.append({'qname': name, 'grades': list(inl.grade) + list(out.grade), 'cut': len(inl),
                 'good_out': int((out.grade > worst_in).sum()), 'bad_in': int((inl.grade < best_out).sum())})
R = pd.DataFrame(rows)
R['swap'] = (R.good_out > 0) & (R.bad_in > 0)
R = R.sort_values(['swap', 'good_out'], ascending=False).reset_index(drop=True)

fig, ax = plt.subplots(figsize=(12, 6.4))
for y, r in R.iterrows():
    worst_in = min(r.grades[:r.cut]); best_out = max(r.grades[r.cut:], default=-1)
    for x, gr in enumerate(r.grades):
        hot = r.swap and ((x >= r.cut and gr > worst_in) or (x < r.cut and gr < best_out))
        ax.add_patch(Rectangle((x + 0.05, y - 0.38), 0.9, 0.76, color=COL[gr], alpha=1 if hot else 0.22, lw=0))
    ax.plot([r.cut] * 2, [y - 0.5, y + 0.5], color='black', lw=2)
    if r.swap:
        ax.text(50.8, y, f'外面更好的 {r.good_out} 列，里面更差的 {r.bad_in} 列', va='center', fontsize=9, clip_on=False)
ax.set_xlim(0, 50); ax.set_ylim(len(R) - 0.5, -0.5)
ax.set_yticks(range(len(R)), R.qname)
ax.set_xticks([0.5, 9.5, 19.5, 24.5, 29.5, 39.5, 49.5], [1, 10, 20, 25, 30, 40, 50]); ax.set_xlabel('公式的排名')
ax.spines['left'].set_visible(False); ax.tick_params(axis='y', length=0)
ax.set_title('按公式排序：好的没收进来，坏的反而在前面（深色）')
ax.legend(handles=[Patch(color=COL[2], label='能连（2 分）'), Patch(color=COL[1], label='部分能连（1 分）'),
                   Patch(color=COL[0], label='不能连（0 分）'), Line2D([], [], color='black', lw=2, label='公式答案收到这里')],
          ncol=4, loc='upper center', bbox_to_anchor=(0.5, -0.1), frameon=False)
ax.text(0.5, -0.2, '深色 = 排错的：竖线右边比左边最差的还好，或竖线左边比右边最好的还差；浅色 = 没问题',
        transform=ax.transAxes, ha='center', va='top', fontsize=10)
plt.tight_layout(); plt.show()
S = R[R.swap]
print(f'{len(S)} 个查询排错：没收进来的更好的列共 {S.good_out.sum()} 列，收进来的更差的列共 {S.bad_in.sum()} 列')
print('排错的查询：', '、'.join(S.qname.str[:3]))
print('没排错的查询：', '、'.join(R[~R.swap].qname.str[:3]))
""")

md(r"""
- **7 个查询排错了**（Q27、Q44、Q38、Q07、Q15、Q43、Q03）：一共有 44 列更好的没收进来，同时有 80 列更差的收进来了。例如 Q44，竖线右边还有 6 列能连的法国俱乐部，竖线左边却收了 11 列不能连的。
- **其余 8 个查询没排错**：
  - Q18、Q45、Q13、Q46：收进来的全都能连，只是能连的列太多，收不下；
  - Q04：收进来的几乎全错，但后面也没有更好的，问题是 3.1 说的"有错的"；
  - Q01、Q06、Q17：后面没有比前面更好的。

注意：这张图只比竖线两边，不看收进来的列表里面谁先谁后。如果看列表里面，Q01 有 3 列部分能连的排在能连的前面，Q04 前 6 名不能连的排在第 7 名部分能连的前面，也是坏的排在好的前面。

## 4. 典型例子

下面几个例子都是公式答案错了、我们的标签是对的。公式只数"一模一样的值"，所以它的错误只有两种。

**收错：值一样，东西不一样**

| 查询 | 公式收进的列 | 一样的值 | 我们的标签 |
|---|---|---|---|
| Q04 爱尔兰四省 | 爱尔兰、威尔士、苏格兰的职业橄榄球队名单，爱尔兰的 4 支队以四省命名（公式第 2 名） | Munster、Connacht、Leinster、Ulster（4 个） | 0：同名的球队，不是省 |
| Q44 法国足球俱乐部 | 法国 439 个市镇的人口排名（第 7 名） | Ajaccio、Bastia、Bordeaux、Lyon 等 11 个 | 0：是城市，不是球队 |
| Q38 橄榄球位置 | 另一种橄榄球（联合式）的位置（第 30 名） | Prop、Hooker、Centre、Winger、Fullback（5 个） | 0：联合式有 Flanker、Fly-half，和查询的联盟式不是一套位置 |

**漏掉：东西一样，写法不一样**

| 查询 | 公式没收的列 | 一样的值 | 我们的标签 | 连起来能做什么 |
|---|---|---|---|---|
| Q44 法国足球俱乐部 | 另一个赛季的法甲 20 支球队 | 只有 7 个：查询写 Marseille a、AS Monaco，这里写 Marseille、Monaco | 2：同一个联赛的球队 | 两个赛季的名单按球队连起来，看哪些球队两季都在法甲 |
| Q38 橄榄球位置 | 联盟式橄榄球的 13 人阵容 | 只有 5 个：查询写 Winger、2nd Row，这里写 Wing、Second-row | 2：同一套位置 | 两场比赛的阵容按位置连起来，比较同一位置的球员 |

Q44 最能说明问题：城市名单和查询一样的值有 11 个，被收进来了；真正的法甲球队名单只有 7 个一样，反而没收进来。

漏掉的不止这两列。公式没收、我们标 2 分（能连）的一共 79 列，每一列都是"候选列指什么很明确，而且和查询是同一批对象"；其中 65 列三家大模型意见一致，14 列是人工裁决的。（79 列里有 61 列在 Q18、Q45、Q13、Q46，那是放不下，不是排错。）业务场景是按查询写的：标注时三家大模型先给每个查询写了"这列最可能拿来做什么"，比如 Q44 是"把某赛季法甲球队连到俱乐部表，补充主场、城市等信息"；上表最后一栏是我们按这个场景给两个例子写的。

## 5. Snoopy 模型比公式答案好吗

- **Snoopy 不数一样的值。** 它学了 90 组"格子长什么样"的向量，把一列变成一个 90 维向量，两列的向量越接近，分数越高。这里用的是作者发布的模型，没有重新训练。
- **打分在另一个 notebook 里跑**（`snoopy-wikitable-model`）：要下载约 4.5 GB 的 fastText 模型，给整个数据湖 22.8 万列打分。这里只读它的结果 `snoopy_scores.csv` 和 `snoopy_top25.csv`。
- **先核对打分没走样**：作者自己的指标 Recall@25（Snoopy 前 25 名和公式答案前 25 名重合多少），我们算出 77.3%，和论文表 II 的 0.7728 一样。

### 5.1 各自挑出的 25 列，好不好

数据湖里有约 22.8 万列，每一列来自维基百科的一张表。对每个查询列，公式答案和 Snoopy 各自从这 22.8 万列里挑出它认为最能连的 25 列。例如 Q44（法国足球俱乐部），公式答案挑的 25 列里，有法甲各个赛季的球队名单，也有第 4 节说的法国城市人口排名。

15 个查询，每个挑 25 列，所以每边一共挑了 **375 列**（15 × 25）。下图用我们的标签（第 2 节的标准：三个大模型打分，意见不一致的由人裁决）看这 375 列里，多少能连、多少不能连。

图里的"未知"：Snoopy 挑的列里有一些我们没标过（我们只标了每个查询约 50 个候选），不知道能不能连，所以不算对也不算错。
""")

code(r"""
hits = glob.glob('/kaggle/input/**/snoopy_scores.csv', recursive=True)
MODEL = os.path.dirname(hits[0]) if hits else os.environ.get('SNOOPY_MODEL', '.')
sc = lab.merge(pd.read_csv(f'{MODEL}/snoopy_scores.csv')[['uid', 'snoopy', 'snoopy_lake_rank']], on='uid')
top = pd.read_csv(f'{MODEL}/snoopy_top25.csv')
top = top[top['query'].isin(NAMES)]
bars = {'公式答案挑的': lab[lab.index_rank <= 25].grade, 'Snoopy 挑的': top.grade}
segs = [(2, '能连', COL[2], 'white'), (1, '部分能连', COL[1], 'black'), (0, '不能连', COL[0], 'white'), (None, '未知', '#f4f0e6', 'black')]
fig, ax = plt.subplots(figsize=(10, 2.6))
for y, (name, g) in enumerate(bars.items()):
    left = 0
    for v_, label, c, txt in segs:
        v = int(g.isna().sum()) if v_ is None else int(g.eq(v_).sum())
        if v == 0:
            continue
        ax.barh(y, v, left=left, color=c, edgecolor='#bbbbbb' if v_ is None else 'white', linewidth=1.2, height=0.62)
        ax.text(left + v / 2, y, f'{label}\n{v}', ha='center', va='center', color=txt, fontsize=9.5)
        left += v
ax.set_yticks(range(len(bars)), list(bars)); ax.invert_yaxis(); ax.set_xlim(0, 375)
ax.spines['left'].set_visible(False); ax.tick_params(axis='y', length=0); ax.set_xlabel('列数（15 个查询，每个挑 25 列）')
ax.set_title('每个查询各挑 25 列，15 个查询共 375 列：Snoopy 和公式答案差不多')
plt.tight_layout(); plt.show()

same = len(set(zip(lab[lab.index_rank <= 25]['query'], lab[lab.index_rank <= 25].target)) & set(zip(top['query'], top.target)))
print(f'两边挑的 375 列里，有 {same} 列是同一列（{same / 375:.0%}）')
g2 = sc[sc.grade == 2]
fit = int(g2.groupby('query').size().clip(upper=25).sum())   # 每个查询最多能放进 25 列能连的
miss_f = fit - int((g2.index_rank <= 25).sum()); miss_s = fit - int((g2.snoopy_lake_rank <= 25).sum())
print(f'本来放得下、却没挑进来的能连的列：公式答案 {miss_f} 列，Snoopy {miss_s} 列')
""")

md(r"""
- **两边挑的差不多好**：能连的，Snoopy 246 列、公式答案 241 列；不能连的，Snoopy 47 列、公式答案 54 列。Snoopy 只好几列，而且它还有 24 列没标过，说不上谁更好。
- **两边挑的基本是同一批列**：375 列里有 295 列是同一列。
- **漏掉的也差不多**：有的查询能连的列超过 25 列，挑 25 列总会放不下一些。除去放不下的，本来放得下却没挑进来的能连的列，公式答案 18 列，Snoopy 13 列。

### 5.2 在我们标过的 742 列里，谁排得好

每个查询的候选都标过，所以可以在这些候选里比三种排序：公式答案、一样的值个数、Snoopy 的分数。指标是 NDCG：好的列排得越靠前越高，满分 1；能连算 3、部分能连算 1；15 个查询是分两层抽的，按层加权。
""")

code(r"""
import math
def ndcg(ranked, pool, k):
    dcg = sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(ranked[:k]))
    ideal = sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(sorted(pool, reverse=True)[:k]))
    return dcg / ideal if ideal else float('nan')

METHODS = {'公式答案': lambda g: g[g.in_list].sort_values('index_rank'),
           '一样的值个数': lambda g: g.sort_values('proxy_rank'),
           'Snoopy': lambda g: g.sort_values('snoopy', ascending=False)}
rows = [{'qname': name, 'stratum': g.stratum.iloc[0], '排序': m, 'k': k, 'v': ndcg(order(g).grade.tolist(), g.grade.tolist(), k)}
        for name, g in sc.groupby('qname') for m, order in METHODS.items() for k in (10, 25)]
nd = pd.DataFrame(rows)
W = {'A': 5, 'B': 23}
def weighted(d):
    m = d.groupby('stratum').v.mean()
    return sum(m[s] * W[s] for s in W) / sum(W.values())
table = pd.DataFrame({f'NDCG@{k}': [weighted(nd[(nd['排序'] == m) & (nd.k == k)]) for m in METHODS] for k in (10, 25)}, index=list(METHODS))
display(table.round(3))
per = nd[nd.k == 25].pivot(index='qname', columns='排序', values='v')
diff = per['Snoopy'] - per['公式答案']
print('Snoopy 排得更好的查询：', '、'.join(f'{q[:3]}（{per.at[q, "Snoopy"]:.2f} 对 {per.at[q, "公式答案"]:.2f}）' for q in diff[diff > 0.01].index))
print('Snoopy 排得更差的查询：', '、'.join(f'{q[:3]}（{per.at[q, "Snoopy"]:.2f} 对 {per.at[q, "公式答案"]:.2f}）' for q in diff[diff < -0.01].sort_values().index))
""")

md(r"""
- 公式答案和"一样的值个数"完全一样（第 1 节说过，两者前 25 名相同）。
- Snoopy 略低：NDCG@25 是 0.855，公式答案是 0.884。它在 Q44 法国足球俱乐部上排得更好，在 Q04 爱尔兰四省上更差：Q04 它的前 25 名全是同名的球队和郡，一列能连的都没有。

## 6. 结论

1. **公式答案里有错的**：它收进的列里，每 6 列就有 1 列根本不能连（469 列里 76 列）。
2. **好的没收进来，坏的反而排在前面**：15 个查询里有 7 个是这样，共 44 列更好的没收进来，80 列更差的收进来了。
3. **原因**：公式只数一样的值。同名不同物的列一样的值多，就排到了前面；一样的值少的真答案排到了后面。
4. **Snoopy 模型和公式答案差不多，没有明显更好**：每个查询各挑 25 列，能连的 246 列对 241 列，而且 375 列里有 295 列是同一列；在 742 列里排序，NDCG@25 是 0.855 对 0.884。它也只看格子的值，同样分不清同名不同物（Q04）。

Q18、Q45、Q13、Q46 收进来的全都能连，只是收不下，这不算公式排错。

局限：

- 我们只标了每个查询前约 50 个候选，共 742 列。Snoopy 挑的 375 列里有 24 列（6%）我们没标过，算未知。
- 标签主要来自大模型，三家都犯同样错误的情况发现不了。
""")

nb = nbf.v4.new_notebook(cells=cells, metadata={
    'kernelspec': {'name': 'python3', 'display_name': 'Python 3', 'language': 'python'},
    'language_info': {'name': 'python'}})
nbf.write(nb, sys.argv[1])
print('wrote', sys.argv[1], len(cells), 'cells')
