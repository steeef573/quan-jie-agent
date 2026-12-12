#!/usr/bin/env python3
"""
extract_figures.py —— 从 PPTX / PDF 中提取图片，并按用途自动分类

为什么需要它：
  直接用大模型转录课件时，图片会在转录那一步被丢掉，且事后无法追溯漏了什么。
  这个脚本先把图全部导出并分类，供人确认后再决定去留。

四类判定：
  公式图片   纯黑白 + 宽扁        → 重排为 LaTeX（不保留原图）
  曲线图     有坐标轴/彩色线条    → 保留原图 + 题注
  示意图     含箭头方框文字      → 保留原图
  装饰       过小或无信息量       → 丢弃

用法：
  python3 extract_figures.py 第6章-参数估计.pptx -o figures/
  python3 extract_figures.py slides.pdf -o figures/ --dpi 200
  python3 extract_figures.py ch6.pptx -o figures/ --min-width 3 --min-height 2

输出：
  figures/            导出的图片
  figures/report.md   分类清单（直接粘进第一轮清单的 E 表）

依赖：pip install python-pptx pillow pymupdf
"""
import argparse
import io
import sys
from pathlib import Path

EMU_PER_CM = 360000.0


def classify(pil_img, w_cm, h_cm):
    """返回 (类型, 置信度, 理由)"""
    # 过小 → 装饰
    if w_cm < 1.5 or h_cm < 0.8:
        return "装饰", "high", f"尺寸过小 {w_cm:.1f}×{h_cm:.1f}cm"

    try:
        img = pil_img.convert("RGB")
    except Exception:
        return "未知", "low", "无法解析"

    # 缩略后统计色彩饱和度
    thumb = img.copy()
    thumb.thumbnail((120, 120))
    # Pillow 14 将移除 getdata()，用 tobytes() 更稳定
    raw = thumb.tobytes()
    px = [tuple(raw[i:i+3]) for i in range(0, len(raw), 3)]
    if not px:
        return "未知", "low", "空图"

    colorful = sum(1 for r, g, b in px if max(r, g, b) - min(r, g, b) > 40)
    color_ratio = colorful / len(px)
    ratio = w_cm / h_cm if h_cm else 99

    # 纯黑白 + 宽扁 → 公式
    if color_ratio < 0.02:
        if ratio > 2.5:
            return "公式", "high", f"纯黑白且宽扁（宽高比 {ratio:.1f}）"
        if ratio > 1.5:
            return "公式", "medium", f"纯黑白，宽高比 {ratio:.1f}"
        return "公式/示意图", "low", f"纯黑白，接近方形，需人工确认"

    # 有颜色：曲线图的线条占比往往只有 3%–8%（大量留白），阈值不能定太高
    if color_ratio > 0.02:
        if ratio > 0.6:
            return "曲线图", "high", f"含彩色线条（色彩占比 {color_ratio:.1%}）"
        return "曲线图", "medium", f"含彩色（{color_ratio:.1%}）"

    return "示意图", "medium", f"极少量彩色（{color_ratio:.1%}），疑为示意图"


def crop_bottom_caption(pil_img):
    """
    裁掉图底部自带的题注行（如"图 5.2 不同自由度的 t 分布..."）。

    做法：从底部往上扫描，若最下方存在一条明显的空白分隔带，
    且其下方有内容（题注文字），则裁到该空白带处。
    保守策略：只在能明确识别时裁剪，否则原样返回。
    """
    try:
        img = pil_img.convert("L")
    except Exception:
        return pil_img, False

    w, h = img.size
    if h < 100:
        return pil_img, False

    # 逐行统计“非白像素”比例
    def row_ink(y):
        row = [img.getpixel((x, y)) for x in range(0, w, max(1, w // 200))]
        return sum(1 for v in row if v < 200) / len(row)

    inks = [row_ink(y) for y in range(h)]

    # 从底部找连续空白带（ink 很低）
    y = h - 1
    while y > 0 and inks[y] < 0.01:
        y -= 1
    if y <= 0:
        return pil_img, False
    bottom_text_end = y  # 最底部内容的下边界

    # 继续往上找空白带
    while y > 0 and inks[y] >= 0.01:
        y -= 1
    gap_end = y
    while y > 0 and inks[y] < 0.01:
        y -= 1
    gap_start = y

    gap_height = gap_end - gap_start
    caption_height = h - gap_end

    # 判定：空白带够宽（>2% 图高），且下方内容不太高（题注通常占 5%–18%）
    if gap_height > h * 0.02 and 0.04 * h < caption_height < 0.20 * h:
        return pil_img.crop((0, 0, w, gap_start + 1)), True

    return pil_img, False


ACTION = {
    "公式": "重排为 LaTeX",
    "公式/示意图": "待人工确认",
    "曲线图": "保留原图 + 题注",
    "示意图": "保留原图",
    "装饰": "丢弃",
    "未知": "待人工确认",
}


def from_pptx(path, outdir, min_w, min_h, keep_small):
    from pptx import Presentation
    from PIL import Image

    prs = Presentation(path)
    rows = []
    idx = 0

    for page, slide in enumerate(prs.slides, 1):
        for shape in slide.shapes:
            if shape.shape_type != 13:  # PICTURE
                continue
            w = (shape.width or 0) / EMU_PER_CM
            h = (shape.height or 0) / EMU_PER_CM
            if w < min_w or h < min_h:
                continue

            try:
                blob = shape.image.blob
                ext = shape.image.ext
                pil = Image.open(io.BytesIO(blob))
            except Exception as e:
                rows.append((page, w, h, "未知", "low", f"读取失败：{e}", ""))
                continue

            kind, conf, why = classify(pil, w, h)
            if kind == "装饰" and not keep_small:
                rows.append((page, w, h, kind, conf, why, ""))
                continue

            # 保留原图的类型，尝试裁掉自带题注
            cropped = False
            if kind in ("曲线图", "示意图"):
                pil2, cropped = crop_bottom_caption(pil)
                if cropped:
                    buf = io.BytesIO()
                    pil2.save(buf, format="PNG")
                    blob = buf.getvalue()
                    why += "；已裁掉自带题注"

            idx += 1
            name = f"p{page:03d}_{idx:03d}.{ext if not cropped else 'png'}"
            (outdir / name).write_bytes(blob)
            rows.append((page, w, h, kind, conf, why, name))

    return rows


def from_pdf(path, outdir, min_w, min_h, keep_small, dpi):
    import pymupdf
    from PIL import Image

    doc = pymupdf.open(path)
    rows = []
    idx = 0
    pt_per_cm = 72.0 / 2.54

    for page_no, page in enumerate(doc, 1):
        for info in page.get_images(full=True):
            xref = info[0]
            try:
                pix = pymupdf.Pixmap(doc, xref)
                if pix.n > 4:
                    pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
                blob = pix.tobytes("png")
                pil = Image.open(io.BytesIO(blob))
            except Exception:
                continue

            w = pil.width / dpi * 2.54
            h = pil.height / dpi * 2.54
            if w < min_w or h < min_h:
                continue

            kind, conf, why = classify(pil, w, h)
            if kind == "装饰" and not keep_small:
                rows.append((page_no, w, h, kind, conf, why, ""))
                continue

            idx += 1
            name = f"p{page_no:03d}_{idx:03d}.png"
            (outdir / name).write_bytes(blob)
            rows.append((page_no, w, h, kind, conf, why, name))

    return rows


def write_report(rows, outdir, src):
    keep = [r for r in rows if r[3] in ("曲线图", "示意图")]
    redo = [r for r in rows if r[3].startswith("公式")]
    drop = [r for r in rows if r[3] == "装饰"]
    unsure = [r for r in rows if r[4] == "low"]

    lines = [
        f"# 图片清单：{Path(src).name}",
        "",
        f"共检出 {len(rows)} 张图。",
        "",
        f"- 保留原图（曲线/示意）：**{len(keep)}** 张",
        f"- 重排为 LaTeX（公式）：**{len(redo)}** 张",
        f"- 丢弃（装饰）：**{len(drop)}** 张",
        f"- 待人工确认（低置信）：**{len(unsure)}** 张",
        "",
        "> 判定原则：拿不准时保留原图。把插图当公式丢弃是永久性信息损失。",
        "",
        "## 清单",
        "",
        "| 页 | 尺寸(cm) | 类型 | 置信 | 理由 | 文件 | 处理 |",
        "|---|---|---|---|---|---|---|",
    ]
    for page, w, h, kind, conf, why, name in rows:
        act = ACTION.get(kind, "待确认")
        lines.append(
            f"| {page} | {w:.1f}×{h:.1f} | {kind} | {conf} | {why} | {name or '—'} | {act} |"
        )

    if unsure:
        lines += ["", "## 需要你确认的", ""]
        for page, w, h, kind, conf, why, name in unsure:
            lines.append(f"- **p.{page}**（{w:.1f}×{h:.1f}）：{why} → 当前判定「{kind}」")

    (outdir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(keep), len(redo), len(drop), len(unsure)


def main():
    ap = argparse.ArgumentParser(description="从 PPTX/PDF 提取并分类图片")
    ap.add_argument("source", help="PPTX 或 PDF 文件")
    ap.add_argument("-o", "--outdir", default="figures", help="输出目录")
    ap.add_argument("--min-width", type=float, default=2.0, help="最小宽度 cm（默认 2.0）")
    ap.add_argument("--min-height", type=float, default=1.5, help="最小高度 cm（默认 1.5）")
    ap.add_argument("--keep-small", action="store_true", help="保留装饰小图")
    ap.add_argument("--dpi", type=int, default=150, help="PDF 图片的假定 DPI（默认 150）")
    args = ap.parse_args()

    src = Path(args.source)
    if not src.exists():
        sys.exit(f"文件不存在：{src}")

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    suffix = src.suffix.lower()
    if suffix == ".pptx":
        rows = from_pptx(src, outdir, args.min_width, args.min_height, args.keep_small)
    elif suffix == ".pdf":
        rows = from_pdf(src, outdir, args.min_width, args.min_height,
                        args.keep_small, args.dpi)
    else:
        sys.exit(f"不支持的文件类型：{suffix}（只支持 .pptx 和 .pdf）")

    if not rows:
        print("未检出图片。若确信有图，试试调小 --min-width / --min-height。")
        return

    keep, redo, drop, unsure = write_report(rows, outdir, src)
    print(f"已导出到 {outdir}/")
    print(f"  保留原图 {keep} 张 / 重排公式 {redo} 张 / 丢弃 {drop} 张 / 待确认 {unsure} 张")
    print(f"  清单：{outdir}/report.md")
    if unsure:
        print(f"\n注意：{unsure} 张图置信度低，请人工确认后再决定去留。")


if __name__ == "__main__":
    main()
