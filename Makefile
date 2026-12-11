# 用法：
#   make          编译 examples/demo
#   make check    编译并检测版面
#   make clean    清理中间产物

TEX      ?= xelatex
MAIN     ?= examples/demo/demo
MARGIN   ?= 2.0
TOLERANCE?= 8

.PHONY: all check clean

all: $(MAIN).pdf

$(MAIN).pdf: $(MAIN).tex latex/template_preamble.tex
	cd $(dir $(MAIN)) && $(TEX) -interaction=nonstopmode $(notdir $(MAIN)).tex
	cd $(dir $(MAIN)) && $(TEX) -interaction=nonstopmode $(notdir $(MAIN)).tex

check: $(MAIN).pdf
	@echo "=== 编译错误 ==="
	@grep -c '^!' $(MAIN).log || true
	@echo "=== 缺字 ==="
	@grep -c 'Missing character' $(MAIN).log || true
	@echo "=== 版面越界 ==="
	@python3 tools/check_layout.py $(MAIN).pdf --margin-cm $(MARGIN) --tolerance $(TOLERANCE)

clean:
	rm -f $(MAIN).aux $(MAIN).log $(MAIN).out $(MAIN).toc $(MAIN).pdf
