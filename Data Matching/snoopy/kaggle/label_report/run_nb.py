"""本地试跑 notebook：依次执行代码格子，图存成 PNG。用法：python run_nb.py nb.ipynb 输出文件夹"""
import json, sys, os, matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
nb = json.load(open(sys.argv[1], encoding='utf-8'))
out = sys.argv[2]; n = [0]
def show(*a, **k):
    n[0] += 1; plt.savefig(f'{out}/fig{n[0]}.png', bbox_inches='tight'); plt.close('all')
plt.show = show
g = {'display': lambda x: print(x.to_string())}
import ast
for c in nb['cells']:
    if c['cell_type'] != 'code': continue
    src = ''.join(c['source']); tree = ast.parse(src)
    last = tree.body[-1] if isinstance(tree.body[-1], ast.Expr) else None
    if last: tree.body = tree.body[:-1]
    exec(compile(tree, 'cell', 'exec'), g)
    if last:
        r = eval(compile(ast.Expression(last.value), 'cell', 'eval'), g)
        print(r.to_string() if hasattr(r, 'to_string') else r)
    print('-----')
