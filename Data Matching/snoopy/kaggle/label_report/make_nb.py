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
# WikiTable 基准答案与 Snoopy 检索结果的评估

## 1. 基准答案和 Snoopy 的检索结果分别是什么？

给定一列数据（查询列），任务是从 WikiTable 的约 22.8 万列中找出可以和它连接的列。原论文用一份预先算好的名单来评测检索结果。

**基准答案。** 论文作者先用 fastText 把每个单元格的文本转成向量。对于一个候选列，程序逐个检查查询列中的值。只要候选列中至少有一个值与它的向量余弦相似度达到 0.98，这个查询值就算匹配成功。候选列的得分等于匹配成功的查询值占全部查询值的比例。作者按得分从高到低排列候选列，把靠前的列保存在 `index.csv` 中。下文称这份名单为**基准答案**。

**Snoopy 的检索结果。** Snoopy 是论文提出的列检索模型。它在训练中学习 90 个“代理列”，作为所有列共用的参照。模型把一列中的每个值与这 90 个代理列分别比较，再将同一代理列的匹配分数相加。这样，无论原列有多少行，都能用 90 个数表示。库中各列的表示可以提前算好。检索时，Snoopy 用同样的方法表示查询列，按向量相似度返回最接近的 25 列。[论文](https://arxiv.org/html/2502.16813v1) · [作者的代码](https://github.com/ZJU-DAILY/Snoopy)

本文先用自己的标注检查基准答案，再用同一套标注检查 Snoopy 的检索结果。在抽查的 15 个查询中，基准答案共列出 469 条结果，其中 76 条被标为不能连接。换用 Snoopy 后，已确认能连接的结果在前 25 名中略有增加，但在已标注的候选范围内，排序得分略低。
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
    """## 2. 怎样判断两列能否连接？

标注时要看两列里的值分别指什么，以及按这些值连接两张表是否符合查询的用途。能连接记 2 分，部分能连接或难以确定记 1 分，不能连接记 0 分。评分细则见 `labeling/GUIDELINE.md`。

Claude、Gemini 和 GPT 分别给 742 对查询列与候选列评分。其中 620 对的三个评分一致，直接采用。其余 122 对由人工查阅三个模型的理由后确定分数。

![查询抽样与候选列标注流程](attachment:flow.png)""",
    attachments={'flow.png': {'image/png': base64.b64encode(open(FLOW, 'rb').read()).decode()}}))

md(r"""
## 3. 基准答案里的列能连接吗？

### 3.1 基准答案中有 16% 的结果被标为不能连接

15 个查询的基准答案共列出 469 条结果，我们逐条检查了这些候选列与各自查询列的关系。其中 292 条能连接，101 条部分能连接或难以确定，76 条不能连接。图中的 16% 指被标为 0 分的结果所占的比例（76/469）。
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
ax.set_xlabel('列数'); ax.set_title(f'基准答案的 {len(L)} 条结果中，不能连接的占 {L.grade.eq(0).mean():.0%}')
plt.tight_layout(); plt.show()
""")

md(r"""
### 3.2 哪些查询遗漏了比已收录结果更合适的列？

对同一个查询，如果名单外某一列的标注分数高于名单内的某一列，说明基准答案收录了分数较低的候选，却遗漏了分数更高的候选。要是名单内的列已经全部得了 2 分，即使名单外还有 2 分的列，也只是名额有限。

图中每行代表一个查询，每个方块代表一个候选列。黑线左边是基准答案，按原始名次排列。右边是其他已标注的候选列，按与查询列完全相同的值的数量排列。对这 15 个查询，按相同值数量得到的前 25 名与基准答案一致。第 25 名之后，两种排序是否一致尚未验证。

颜色表示标注分数。黑线右边的深色方块表示该列比至少一个已收录结果得分高，左边的深色方块表示该列比至少一个未收录结果得分低。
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
        ax.text(50.8, y, f'未收录且得分更高 {r.good_out} 条，已收录且得分更低 {r.bad_in} 条', va='center', fontsize=9, clip_on=False)
ax.set_xlim(0, 50); ax.set_ylim(len(R) - 0.5, -0.5)
ax.set_yticks(range(len(R)), R.qname)
ax.set_xticks([0.5, 9.5, 19.5, 24.5, 29.5, 39.5, 49.5], [1, 10, 20, 25, 30, 40, 50]); ax.set_xlabel('候选列的位置（黑线左侧按基准名次，右侧按相同值数量排列）')
ax.spines['left'].set_visible(False); ax.tick_params(axis='y', length=0)
ax.set_title('基准答案内外的候选列及其标注分数')
ax.legend(handles=[Patch(color=COL[2], label='能连（2 分）'), Patch(color=COL[1], label='部分能连（1 分）'),
                   Patch(color=COL[0], label='不能连（0 分）'), Line2D([], [], color='black', lw=2, label='基准答案的末位')],
          ncol=4, loc='upper center', bbox_to_anchor=(0.5, -0.1), frameon=False)
ax.text(0.5, -0.2, '深色标出名单外得分高于已收录结果的列，以及名单内得分低于未收录结果的列',
        transform=ax.transAxes, ha='center', va='top', fontsize=10)
plt.tight_layout(); plt.show()
S = R[R.swap]
print(f'{len(S)} 个查询遗漏了得分更高的候选列：名单外得分较高的有 {S.good_out.sum()} 条，名单内得分较低的有 {S.bad_in.sum()} 条')
print('遗漏更高分候选列的查询：', '、'.join(S.qname.str[:3]))
print('其余查询：', '、'.join(R[~R.swap].qname.str[:3]))
""")

md(r"""
15 个查询中，**有 7 个查询遗漏了标注分数更高的候选列**（Q27、Q44、Q38、Q07、Q15、Q43、Q03）。这 7 个查询共有 44 条未收录结果高于至少一条已收录结果，80 条已收录结果低于至少一条未收录结果。两边分别计数，同一条结果可以与对侧多条结果比较。

其余 8 个查询中，Q18、Q45、Q13、Q46 的基准答案全部得了 2 分，名单外也有能连接的列。Q04 的基准答案多数得了 0 分，但已检查的名单外候选中没有得分更高的列。Q01、Q06、Q17 也没有发现名单外候选得分更高的情况。

图中只比较名单内外。如果看名单内部的次序，Q01 有 3 条得 1 分的结果排在 2 分结果之前。Q04 的前 6 名都是 0 分，第 7 名得了 1 分。

## 4. 哪些列容易被误收或漏掉？

**名称相同，指代的对象不同。** 下列候选都进入了基准答案，但按查询列的用途判断，它们都不能连接。

| 查询列 | 基准答案中的候选列 | 两列中相同的值 | 标为 0 分的原因 |
|---|---|---|---|
| Q04 爱尔兰四省 | 职业橄榄球队名单（第 2 名） | Munster、Connacht、Leinster、Ulster | 四支球队以四个省命名。查询列记录省份，候选列记录球队。 |
| Q44 法国足球俱乐部 | 法国 439 个市镇的人口排名（第 7 名） | Ajaccio、Bastia、Bordeaux、Lyon 等 11 个名称 | 候选列中的名称指市镇，查询列中同名的条目指俱乐部。 |
| Q38 联盟式橄榄球位置 | 联合式橄榄球位置（第 30 名） | Prop、Hooker、Centre、Winger、Fullback | 两种赛制共用一些位置名称，但各有自己的位置体系。 |

**对象相同，名称写法不同。** 下列候选都没有进入基准答案，但在标注中得了 2 分。

| 查询列 | 未收录的候选列 | 名称差异 | 连接后的用途 |
|---|---|---|---|
| Q44 法国足球俱乐部 | 另一赛季的法甲球队名单 | 只有 7 个名称完全相同。同一支球队在两列中分别写作 AS Monaco 和 Monaco。 | 对照两个赛季的名单，找出两季都在法甲的球队。 |
| Q38 联盟式橄榄球位置 | 联盟式橄榄球的 13 人阵容 | 只有 5 个名称完全相同。同一位置分别写作 Winger 和 Wing，或 2nd Row 和 Second-row。 | 按位置对照两场比赛的阵容，比较对应位置的球员。 |

以 Q44 为例，市镇人口表与查询列有 11 个完全相同的名称，排到第 7 名。另一个赛季的法甲名单只有 7 个名称完全相同，未被收录。对需要比较两个赛季球队的读者，后者才用得上。这个查询共有 11 个不能连接的候选进入了基准答案，另有 6 个能连接的候选未被收录。

所有已标注的候选中，共有 79 条得了 2 分却未进入基准答案。其中 65 条由三个模型一致评为 2 分，其余 14 条经人工复核确定。79 条中有 61 条来自前面提到的四个查询，这四个查询的基准答案已经全部由 2 分结果组成。

## 5. Snoopy 能找到更多可以连接的列吗？

我们用作者发布的预训练模型对 WikiTable 全库做了检索。检索在 `snoopy-wikitable-model` 中完成，本节读取它输出的 `snoopy_scores.csv` 和 `snoopy_top25.csv`。

先按原论文的口径复核：在完整查询集上，Snoopy 返回的前 25 列平均有 77.3% 出现在基准答案的前 25 名中（Recall@25）。这与论文表 II 的 0.7728 在相同显示精度下一致。下面只看本次标注的 15 个查询，按第 2 节的标准判断哪些列能连接。

### 5.1 两份名单的前 25 名中，各有多少结果能连接？

对每个查询，分别取基准答案和 Snoopy 的前 25 名，两份名单各有 375 条结果（15 × 25）。图中的“未标注”表示该列出现在检索结果中，但超出了本次标注范围。
""")

code(r"""
hits = glob.glob('/kaggle/input/**/snoopy_scores.csv', recursive=True)
MODEL = os.path.dirname(hits[0]) if hits else os.environ.get('SNOOPY_MODEL', '.')
sc = lab.merge(pd.read_csv(f'{MODEL}/snoopy_scores.csv')[['uid', 'snoopy', 'snoopy_lake_rank']], on='uid')
top = pd.read_csv(f'{MODEL}/snoopy_top25.csv')
top = top[top['query'].isin(NAMES)]
bars = {'基准答案': lab[lab.index_rank <= 25].grade, 'Snoopy 检索结果': top.grade}
segs = [(2, '能连', COL[2], 'white'), (1, '部分能连', COL[1], 'black'), (0, '不能连', COL[0], 'white'), (None, '未标注', '#f4f0e6', 'black')]
fig, ax = plt.subplots(figsize=(10, 2.6))
for y, (name, g) in enumerate(bars.items()):
    left = 0
    for v_, label, c, txt in segs:
        v = int(g.isna().sum()) if v_ is None else int(g.eq(v_).sum())
        if v == 0:
            continue
        ax.barh(y, v, left=left, color=c, edgecolor='#bbbbbb' if v_ is None else 'white', linewidth=1.2, height=0.62)
        ax.text(left + v / 2, y, f'{label}\n{v}\n{v / len(g):.1%}', ha='center', va='center', color=txt, fontsize=9.5)
        left += v
ax.set_yticks(range(len(bars)), list(bars)); ax.invert_yaxis(); ax.set_xlim(0, 375)
ax.spines['left'].set_visible(False); ax.tick_params(axis='y', length=0); ax.set_xlabel('结果数（15 个查询，各取前 25 名）')
ax.set_title('基准答案与 Snoopy 检索结果前 25 名的标注分布')
plt.tight_layout(); plt.show()

same = len(set(zip(lab[lab.index_rank <= 25]['query'], lab[lab.index_rank <= 25].target)) & set(zip(top['query'], top.target)))
print(f'两份名单各有 375 条结果，其中 {same} 条重合（{same / 375:.0%}）')
g2 = sc[sc.grade == 2]
fit = int(g2.groupby('query').size().clip(upper=25).sum())   # 每个查询最多能放进 25 列能连的
miss_f = fit - int((g2.index_rank <= 25).sum()); miss_s = fit - int((g2.snoopy_lake_rank <= 25).sum())
print(f'已确认能连接的结果数与可收录上限的差距：基准答案少 {miss_f} 条，Snoopy 少 {miss_s} 条')
""")

md(r"""
基准答案的前 25 名中，共有 241 条被标为能连接，54 条被标为不能连接。Snoopy 对应的数字是 246 条和 47 条，另有 24 条尚未标注。两份名单有 295 条结果重合，即对同一个查询返回了同一候选列。

有些查询有超过 25 个已确认能连接的候选列。按每个查询最多返回 25 条计算，两份名单各自最多可收录 259 条已确认能连接的结果。基准答案收录了 241 条，比这个上限少 18 条。Snoopy 收录了 246 条，少 13 条。

### 5.2 在已标注的候选中，能连接的列排在多靠前的位置？

对 742 对已标注的查询列和候选列，我们比较基准答案的顺序、按相同值数量得到的顺序，以及按 Snoopy 分数得到的顺序。用 NDCG 衡量前 10 名和前 25 名的排序质量：能连接、部分能连接和不能连接的结果分别计 3、1、0 分，排名越靠前，权重越大。理想排序得 1 分。总分按两个抽样层加权。
""")

code(r"""
import math
def ndcg(ranked, pool, k):
    dcg = sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(ranked[:k]))
    ideal = sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(sorted(pool, reverse=True)[:k]))
    return dcg / ideal if ideal else float('nan')

METHODS = {'基准答案': lambda g: g[g.in_list].sort_values('index_rank'),
           '相同值数量': lambda g: g.sort_values('proxy_rank'),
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
diff = per['Snoopy'] - per['基准答案']
print('Snoopy 的 NDCG@25 较高的查询（Snoopy 对基准答案）：', '、'.join(f'{q[:3]}（{per.at[q, "Snoopy"]:.2f} 对 {per.at[q, "基准答案"]:.2f}）' for q in diff[diff > 0.01].index))
print('Snoopy 的 NDCG@25 较低的查询（Snoopy 对基准答案）：', '、'.join(f'{q[:3]}（{per.at[q, "Snoopy"]:.2f} 对 {per.at[q, "基准答案"]:.2f}）' for q in diff[diff < -0.01].sort_values().index))
""")

md(r"""
按标注计算，基准答案和按相同值数量排序的 NDCG@25 均为 0.884，Snoopy 为 0.855。不同查询的表现有差异：对于 Q44 法国足球俱乐部，Snoopy 的排序得分更高；对于 Q04 爱尔兰四省，Snoopy 在已标注候选中排在前 25 名的列全部得了 0 分。

### 5.3 Snoopy 是否也把得分较低的列排在前面？

用 3.2 节的方法检查 Snoopy。黑线定在 Snoopy 的第 25 名：左边是 Snoopy 返回的前 25 名，按 Snoopy 的名次排列；右边是其他已标注的候选列，按 Snoopy 分数排列。未标注的结果用米色表示，不参与比较。

为了和基准答案对照，图下的表把基准答案的黑线也定在第 25 名，所以基准答案的数字与 3.2 节不同。3.2 节的黑线在基准答案名单的末位，即第 25 至 35 名。
""")

code(r"""
UNKNOWN = '#f4f0e6'
def swap_count(inside, outside):
    # inside、outside：按名次排好的标注分数；inside 里的 NaN 是未标注，不参与比较
    li = [x for x in inside if x == x]
    worst_in, best_out = (min(li) if li else 3), (max(outside) if outside else -1)
    good_out, bad_in = sum(x > worst_in for x in outside), sum(x < best_out for x in li)
    return (good_out, bad_in) if good_out and bad_in else (0, 0)

rows = []
for name, g in sc.groupby('qname'):
    q = g['query'].iloc[0]
    s_in = top[top['query'] == q].sort_values('rank').grade.tolist()
    s_out = g[g.snoopy_lake_rank > 25].sort_values('snoopy', ascending=False).grade.tolist()
    f_in = g[g.index_rank <= 25].sort_values('index_rank').grade.tolist()
    f_out = g[~(g.index_rank <= 25)].sort_values('proxy_rank').grade.tolist()
    rows.append({'qname': name, 'grades': s_in + s_out, 'cut': len(s_in), 'snoopy': swap_count(s_in, s_out), 'formula': swap_count(f_in, f_out)})
R5 = pd.DataFrame(rows)
R5['swap'] = R5.snoopy.map(lambda t: t[0] > 0)
R5 = R5.assign(good_out=R5.snoopy.str[0]).sort_values(['swap', 'good_out'], ascending=False).reset_index(drop=True)

width = max(len(gs) for gs in R5.grades)
fig, ax = plt.subplots(figsize=(13, 6.4))
for y, r in R5.iterrows():
    li = [x for x in r.grades[:r.cut] if x == x]
    worst_in = min(li) if li else 3; best_out = max(r.grades[r.cut:], default=-1)
    for x, gr in enumerate(r.grades):
        if gr != gr:   # 未标注
            ax.add_patch(Rectangle((x + 0.05, y - 0.38), 0.9, 0.76, facecolor=UNKNOWN, edgecolor='#bbbbbb', lw=0.6))
            continue
        hot = r.swap and ((x >= r.cut and gr > worst_in) or (x < r.cut and gr < best_out))
        ax.add_patch(Rectangle((x + 0.05, y - 0.38), 0.9, 0.76, color=COL[int(gr)], alpha=1 if hot else 0.22, lw=0))
    ax.plot([r.cut] * 2, [y - 0.5, y + 0.5], color='black', lw=2)
    if r.swap:
        ax.text(width + 0.8, y, f'未收录且得分更高 {r.snoopy[0]} 条，已收录且得分更低 {r.snoopy[1]} 条', va='center', fontsize=9, clip_on=False)
ax.set_xlim(0, width); ax.set_ylim(len(R5) - 0.5, -0.5)
ax.set_yticks(range(len(R5)), R5.qname)
ax.set_xticks([0.5, 9.5, 19.5, 24.5, 34.5, 44.5], [1, 10, 20, 25, 35, 45]); ax.set_xlabel('候选列的位置（按 Snoopy 的名次和分数排列）')
ax.spines['left'].set_visible(False); ax.tick_params(axis='y', length=0)
ax.set_title('Snoopy 前 25 名内外的候选列及其标注分数')
ax.legend(handles=[Patch(color=COL[2], label='能连（2 分）'), Patch(color=COL[1], label='部分能连（1 分）'), Patch(color=COL[0], label='不能连（0 分）'),
                   Patch(facecolor=UNKNOWN, edgecolor='#bbbbbb', label='未标注'), Line2D([], [], color='black', lw=2, label='Snoopy 的第 25 名')],
          ncol=5, loc='upper center', bbox_to_anchor=(0.5, -0.1), frameon=False)
ax.text(0.5, -0.2, '深色标出名单外得分高于已收录结果的列，以及名单内得分低于未收录结果的列',
        transform=ax.transAxes, ha='center', va='top', fontsize=10)
plt.tight_layout(); plt.show()

def summarize(col):
    hit = R5[R5[col].map(lambda t: t[0] > 0)]
    return {'出现这种情况的查询数': len(hit), '名单外得分更高（条）': int(hit[col].str[0].sum()), '名单内得分更低（条）': int(hit[col].str[1].sum()),
            '查询': '、'.join(hit.qname.str[:3].sort_values())}
display(pd.DataFrame([summarize('formula'), summarize('snoopy')], index=['基准答案（前 25 名）', 'Snoopy（前 25 名）']))
""")

md(r"""
Snoopy 也存在同样的问题。按前 25 名比较，基准答案有 6 个查询出现这种情况，Snoopy 有 7 个。Snoopy 新增问题的是 Q04 和 Q17：Q04 的前 25 名全部得 0 分，名单外却还有一列得 1 分；Q17 有一列得 2 分的候选没有进入前 25 名。相反，Q01 的基准答案前 25 名漏掉了得 2 分的候选，Snoopy 没有。

### 5.4 用决策模型 Kev 复核，排序会更好吗？

Kev-0.8B 是回答是 / 否问题的小型决策模型，在 FEBRL 记录链接实验的灰区判定中效果最好。复核在 `snoopy-wikitable-kev` 中完成，本节读取它输出的 `kev_scores.csv`。对 742 对已标注的候选，Kev 只看到两列的值，没有表头：每列出现次数最多的前 30 个值，以及两列共有的值。我们问它两列能否连接，它返回能连接的概率，0.5 及以上视为能连接。

复核只降级、不删除：Kev 判为不能连接的候选移到判为能连接的候选之后，两部分各自保持原来的顺序。NDCG 的算法与 5.2 节相同。
""")

code(r"""
hits = glob.glob('/kaggle/input/**/kev_scores.csv', recursive=True)
KEV = os.path.dirname(hits[0]) if hits else os.environ.get('SNOOPY_KEV', '.')
kv = sc.merge(pd.read_csv(f'{KEV}/kev_scores.csv')[['uid', 'kev_p']], on='uid')
kv['kev_yes'] = kv.kev_p >= 0.5
def demote(d, col, ascending):   # Kev 判为不能连接的移到后面，两部分各自保持原顺序
    return d.assign(_no=~d.kev_yes).sort_values(['_no', col], ascending=[True, ascending])

KEV_METHODS = {'基准答案': METHODS['基准答案'],
               'Kev 复核基准答案': lambda g: demote(g[g.in_list], 'index_rank', True),
               'Snoopy': METHODS['Snoopy'],
               'Kev 复核 Snoopy': lambda g: demote(g, 'snoopy', False),
               'Kev 单独排序': lambda g: g.sort_values('kev_p', ascending=False)}
rows = [{'qname': name, 'stratum': g.stratum.iloc[0], '排序': m, 'k': k, 'v': ndcg(order(g).grade.tolist(), g.grade.tolist(), k)}
        for name, g in kv.groupby('qname') for m, order in KEV_METHODS.items() for k in (10, 25)]
nk = pd.DataFrame(rows)
display(pd.DataFrame({f'NDCG@{k}': [weighted(nk[(nk['排序'] == m) & (nk.k == k)]) for m in KEV_METHODS] for k in (10, 25)},
                     index=list(KEV_METHODS)).round(3))
pk = nk[nk.k == 25].pivot(index='qname', columns='排序', values='v')
d = pk['Kev 复核 Snoopy'] - pk['Snoopy']
for label, part in (('变好', d[d > 0.001].sort_values(ascending=False)), ('变差', d[d < -0.001].sort_values())):
    print(f'Kev 复核后 NDCG@25 {label}的查询（Snoopy → Kev 复核 Snoopy）：',
          '、'.join(f'{q}（{pk.at[q, "Snoopy"]:.3f} → {pk.at[q, "Kev 复核 Snoopy"]:.3f}）' for q in part.index))
ct = pd.crosstab(kv.grade.map({2: '能连（2 分）', 1: '部分能连（1 分）', 0: '不能连（0 分）'}),
                 kv.kev_yes.map({True: 'Kev 判为能连接', False: 'Kev 判为不能连接'}))
display(ct.reindex(['能连（2 分）', '部分能连（1 分）', '不能连（0 分）'])[['Kev 判为能连接', 'Kev 判为不能连接']].rename_axis(index='标注', columns=None))
""")

md(r"""
Kev 复核后，Snoopy 的 NDCG@10 从 0.835 升到 0.839，NDCG@25 从 0.855 升到 0.859，差别很小，在 15 个查询上可以看作没有变化。按查询看，Q03、Q07、Q17 变好，Q15 变差，其余 11 个查询不变。Q04 仍为 0：Snoopy 排在前面的同名球队，Kev 也判为能连接。Kev 复核基准答案，以及只按 Kev 的概率排序，NDCG 也都没有超过基准答案。

原因在于 Kev 对不能连接的候选不够严格。标为能连接的 371 对中，Kev 认出 343 对；但标为不能连接的 187 对中，它也把 69 对判为能连接。这些多是同名不同物的列，正是 Snoopy 和基准答案出错的地方。Kev 和 Snoopy 一样只看到值、看不到表头，难以区分同名的球队、市镇和省份。另外，标注时三个大模型都可以联网查询，Kev 不能。如果先在网上查出这些值指的是什么（例如维基百科上的简介），再交给 Kev 判断，可能有助于区分同名不同物的列；本次没有测试。

## 6. 结论

- **基准答案包含不能连接的列。** 在本次检查的 469 条结果中，76 条被标为不能连接，约占 16%。有些列使用相同的名称，却分别指球队、市镇或省份。
- **基准答案也遗漏了更合适的列。** 15 个查询中有 7 个出现了这种情况：名单外至少有一列的标注分数高于名单内的某一列。同一对象使用不同写法时，基准规则可能低估两列的匹配程度。
- **Snoopy 在这批查询上的表现取决于看哪个指标。** 每个查询取前 25 名时，Snoopy 比基准答案多找到 5 条已确认能连接的结果。在已标注的候选中比较排序，Snoopy 的 NDCG@25 略低（0.855 对 0.884）。Snoopy 同样会把得分较低的列排在前面：按前 25 名比较，有 7 个查询出现这种情况，基准答案为 6 个。
- **决策模型 Kev 没有明显改进排序。** 用 Kev 复核 Snoopy 的结果后，NDCG@25 从 0.855 升到 0.859，差别很小。Kev 把 187 对不能连接的候选中的 69 对判为能连接，同名不同物的问题仍未解决。

**评估范围。** 本次共标注 15 个查询、742 对查询列与候选列。Snoopy 返回的 375 条结果中仍有 24 条未标注。候选范围之外的列没有标注，如果其中有能连接的列（例如与查询列没有任何完全相同的值），基准答案和 Snoopy 漏掉了多少都无法统计。三个模型评分一致时直接采用该分数，因此它们共同作出的误判可能未被发现。
""")

nb = nbf.v4.new_notebook(cells=cells, metadata={
    'kernelspec': {'name': 'python3', 'display_name': 'Python 3', 'language': 'python'},
    'language_info': {'name': 'python'}})
nbf.write(nb, sys.argv[1])
print('wrote', sys.argv[1], len(cells), 'cells')
