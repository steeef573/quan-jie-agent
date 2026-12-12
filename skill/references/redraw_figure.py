#!/usr/bin/env python3
"""
redraw_figure.py —— 把标准分布曲线重绘成矢量 PDF

为什么需要它：
  课件里的曲线图是位图，放大必有锯齿。实测 1627px 的 t 分布图全宽显示时
  只有 269 DPI，500 DPI 放大可见色带。而重绘的矢量版只有 17KB，任意放大不失真。

  标准分布（正态/t/F/χ²/指数/均匀/二项/泊松）有公式，重绘既准确又清晰，
  没有理由贴位图。

用法：
  # 单条曲线
  python3 redraw_figure.py normal -o normal.pdf

  # 多条对比（t 分布不同自由度）
  python3 redraw_figure.py t --params 2,3,6,20 --ref normal -o t_dist.pdf

  # 指定范围与标签
  python3 redraw_figure.py chi2 --params 1,3,5 --xmax 15 -o chi2.pdf

  # 输出 PNG（300dpi）
  python3 redraw_figure.py normal -o normal.png --dpi 300

支持：normal, t, chi2, f, exp, uniform, binom, poisson
依赖：pip install matplotlib scipy numpy
"""
import argparse
import sys

try:
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from scipy import stats
except ImportError as e:
    sys.exit(f"缺少依赖：{e}\n请运行 pip install matplotlib scipy numpy")

# 关键：TrueType 字体嵌入，否则部分阅读器显示异常
plt.rcParams["pdf.fonttype"] = 42
plt.rcParams["axes.unicode_minus"] = False

DISCRETE = {"binom", "poisson"}

# 默认横轴范围
DEFAULT_RANGE = {
    "normal": (-4, 4),
    "t": (-4, 4),
    "chi2": (0, 20),
    "f": (0, 5),
    "exp": (0, 5),
    "uniform": (-0.2, 1.2),
    "binom": (0, 20),
    "poisson": (0, 20),
}

LABEL = {
    "normal": lambda p: "N(0,1)" if p is None else f"N({p},1)",
    "t": lambda p: f"n={p}",
    "chi2": lambda p: f"k={p}",
    "f": lambda p: f"d={p}",
    "exp": lambda p: f"λ={p}",
    "uniform": lambda p: "U(0,1)",
    "binom": lambda p: f"B(n={p},p=0.3)",
    "poisson": lambda p: f"P(λ={p})",
}

COLORS = ["#1f77b4", "#d62728", "#2ca02c", "#ff7f0e", "#9467bd", "#8c564b"]
STYLES = ["-", "--", "-.", ":", (0, (3, 1, 1, 1))]


def make(dist, params, ref, xmin, xmax, npoints):
    """返回 (x, y_list, labels) 或 (x, pmf_dict)"""
    if dist in DISCRETE:
        lo = int(xmin)
        hi = int(xmax)
        x = np.arange(lo, hi + 1)
        ys = []
        labels = []
        for p in params:
            if dist == "binom":
                ys.append(stats.binom.pmf(x, p, 0.3))
            else:
                ys.append(stats.poisson.pmf(x, p))
            labels.append(LABEL[dist](p))
        return x, ys, labels, True

    x = np.linspace(xmin, xmax, npoints)
    ys, labels = [], []

    if ref == "normal":
        ys.append(stats.norm.pdf(x))
        labels.append("N(0,1)")

    for p in params:
        if dist == "normal":
            ys.append(stats.norm.pdf(x, loc=p if p is not None else 0))
        elif dist == "t":
            ys.append(stats.t.pdf(x, p))
        elif dist == "chi2":
            ys.append(stats.chi2.pdf(x, p))
        elif dist == "f":
            ys.append(stats.f.pdf(x, p, p))
        elif dist == "exp":
            ys.append(stats.expon.pdf(x, scale=1.0 / p))
        elif dist == "uniform":
            ys.append(stats.uniform.pdf(x))
        labels.append(LABEL[dist](p))

    return x, ys, labels, False


def main():
    ap = argparse.ArgumentParser(description="重绘标准分布曲线为矢量图")
    ap.add_argument("dist", choices=sorted(DEFAULT_RANGE), help="分布类型")
    ap.add_argument("-o", "--out", default=None, help="输出文件（.pdf 矢量 / .png 位图）")
    ap.add_argument("--params", default=None,
                    help="参数列表，逗号分隔。如 2,3,6,20；normal 可省略")
    ap.add_argument("--ref", default=None,
                    help="叠加参照曲线，如 --ref normal")
    ap.add_argument("--xmin", type=float, default=None)
    ap.add_argument("--xmax", type=float, default=None)
    ap.add_argument("--xlabel", default=None)
    ap.add_argument("--ylabel", default="density")
    ap.add_argument("--title", default=None)
    ap.add_argument("--figsize", default="6.5,4.2")
    ap.add_argument("--npoints", type=int, default=600)
    ap.add_argument("--dpi", type=int, default=300, help="仅 PNG 生效")
    args = ap.parse_args()

    out = args.out or f"{args.dist}.pdf"

    params = []
    if args.params:
        for tok in args.params.split(","):
            tok = tok.strip()
            if tok:
                params.append(float(tok) if "." in tok else int(tok))

    if not params and args.dist != "normal":
        sys.exit(f"{args.dist} 需要 --params，例如 --params 2,3,6,20")

    lo, hi = DEFAULT_RANGE[args.dist]
    xmin = args.xmin if args.xmin is not None else lo
    xmax = args.xmax if args.xmax is not None else hi

    x, ys, labels, discrete = make(args.dist, params, args.ref, xmin, xmax, args.npoints)

    fw, fh = (float(v) for v in args.figsize.split(","))
    fig, ax = plt.subplots(figsize=(fw, fh))

    for i, (y, lab) in enumerate(zip(ys, labels)):
        if discrete:
            ax.bar(x, y, alpha=0.6, label=lab, color=COLORS[i % len(COLORS)])
        else:
            ax.plot(x, y, color=COLORS[i % len(COLORS)],
                    ls=STYLES[i % len(STYLES)], lw=2, label=lab)

    ax.set_xlim(xmin, xmax)
    ax.set_ylim(bottom=0)
    ax.set_xlabel(args.xlabel or ("$x$" if not discrete else "$k$"))
    ax.set_ylabel(args.ylabel)
    if args.title:
        ax.set_title(args.title)
    if labels:
        ax.legend(frameon=False, fontsize=9)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    plt.tight_layout()
    if out.lower().endswith(".png"):
        plt.savefig(out, dpi=args.dpi, bbox_inches="tight")
        print(f"已生成位图 {out}（{args.dpi} DPI）")
        print("提示：能用矢量就用 .pdf，位图放大会有锯齿。")
    else:
        plt.savefig(out, bbox_inches="tight")
        print(f"已生成矢量图 {out}")

    plt.close(fig)


if __name__ == "__main__":
    main()
