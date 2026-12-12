#!/usr/bin/env python3
"""
check_layout.py —— 用 PDF 实测版面，而不是只信 LaTeX 的 .log

为什么需要它：
  LaTeX 的 Overfull \\hbox 报告的行号常常指向 \\end{tabularx}，
  而不是真正越界的那个单元格；同一个 "16 处溢出" 可能包含
  3pt 的标点悬挂和 75pt 的表格超界。只看 .log 会误判优先级。

用法：
  python3 check_layout.py out.pdf
  python3 check_layout.py out.pdf --margin-cm 1.85 --tolerance 5

判定：
  越界 <= 4pt   → 中文标点悬挂，可接受
  越界 5--8pt   → ctex 窄栏中 \textbf 内不可断行的中文串所致，
                  属固有现象；若视觉不明显可接受，明显则改写措辞
  越界 > 8pt    → 必须修（拆行 / 改列数 / 换全宽块）

依赖：pip install pymupdf
"""
import argparse
import sys

try:
    import pymupdf
except ImportError:
    sys.exit("需要 pymupdf：pip install pymupdf")


def check(pdf_path, margin_cm=1.85, tolerance=5.0):
    doc = pymupdf.open(pdf_path)
    pt_per_cm = 72.0 / 2.54
    right_limit = doc[0].rect.width - margin_cm * pt_per_cm

    problems = []
    for i, page in enumerate(doc):
        max_x = 0.0
        source = ""

        for block in page.get_text("blocks"):
            if block[2] > max_x:
                max_x = block[2]
                source = block[4].strip().replace("\n", " ")[:60]

        for drawing in page.get_drawings():
            x1 = drawing["rect"].x1
            if x1 > max_x:
                max_x = x1
                source = "(矢量图形/表格线)"

        over = max_x - right_limit
        if over > 2:
            problems.append((i + 1, round(over, 1), source))

    print(f"文件：{pdf_path}")
    print(f"页数：{doc.page_count}")
    print(f"右边界：{right_limit:.1f}pt（右边距 {margin_cm}cm）")
    print()

    if not problems:
        print("✓ 未检测到越界")
        return 0

    hard = [p for p in problems if p[1] > tolerance]
    soft = [p for p in problems if p[1] <= tolerance]

    if soft:
        print(f"轻微越界 {len(soft)} 处（<= {tolerance}pt，多为标点悬挂，可接受）：")
        for page, over, _ in soft:
            print(f"  p.{page:<4} +{over}pt")
        print()

    if hard:
        print(f"✗ 需要修 {len(hard)} 处（> {tolerance}pt）：")
        for page, over, src in hard:
            print(f"  p.{page:<4} +{over}pt  | {src}")
        print()
        print("常见原因与对策：")
        print("  1. 三列表格塞进半栏        → 改两列，或 \\scriptsize")
        print("  2. 长行内公式              → 拆成两个 \\[ \\]，或用 \\fit{}")
        print("  3. 长证明留在半栏          → 移到全宽块 full")
        print("  4. \\textbf{} 里放了 \\\\     → 表格结构崩，去掉 \\\\")
        return 1

    print(f"✓ 全部在容差内（{len(soft)} 处轻微越界）")
    return 0


def main():
    ap = argparse.ArgumentParser(description="PDF 版面越界检测")
    ap.add_argument("pdf")
    ap.add_argument("--margin-cm", type=float, default=1.85,
                    help="右边距（cm），默认 1.85")
    ap.add_argument("--tolerance", type=float, default=5.0,
                    help="可接受的越界量（pt），默认 5")
    args = ap.parse_args()
    sys.exit(check(args.pdf, args.margin_cm, args.tolerance))


if __name__ == "__main__":
    main()
