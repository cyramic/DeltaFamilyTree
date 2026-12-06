.PHONY: help format lint check run test clean

# Use `uv run` if using uv, `.venv/bin/` if using a plain venv, or leave empty for global tools
RUN ?= uv run --env-file .env
GV_BIN ?= /usr/bin
NICEGUI_DIR := $(shell $(RUN) python -c "import nicegui, os; print(os.path.dirname(nicegui.__file__))")
GV_BIN ?= /usr/bin
GV_LIB_DIR ?= /usr/lib/x86_64-linux-gnu/graphviz

GV_BIN ?= /usr/bin
GV_LIB_DIR ?= /usr/lib/x86_64-linux-gnu/graphviz

ifeq ($(OS),Windows_NT)
	SEP := ;
	GV_BINS := $(wildcard $(GV_BIN)/*.exe $(GV_BIN)/*.dll)
	GV_CONFIGS := $(wildcard $(GV_BIN)/config6 $(GV_BIN)/../lib/graphviz/config6)
else
	SEP := :
	GV_BINS := $(wildcard $(GV_BIN)/dot $(GV_BIN)/libgvc* $(GV_BIN)/libcgraph* $(GV_BIN)/libcdt* $(GV_BIN)/libpathplan* $(GV_BIN)/libxdot* $(GV_LIB_DIR)/*.so*)
	GV_CONFIGS := $(wildcard $(GV_LIB_DIR)/config6 $(GV_BIN)/config6)
endif

ADD_BINARIES := $(foreach f,$(GV_BINS),--add-binary "$(f)$(SEP)graphviz_bin")
ADD_DATA := $(foreach f,$(GV_CONFIGS),--add-data "$(f)$(SEP)graphviz_bin")

help:
	@echo "Available targets:"
	@echo "  make format  - Auto-fix lint issues and format code with Ruff"
	@echo "  make lint    - Run Ruff linter and formatting check (no file edits)"
	@echo "  make check   - Run lint checks and tests"
	@echo "  make run     - Start the NiceGUI app"
	@echo "  make clean   - Remove cache and build artifacts"

format:
	$(RUN) ruff check --fix .
	$(RUN) ruff format .

lint:
	$(RUN) ruff check .
	$(RUN) ruff format --check .

check: lint test

test:
	$(RUN) pytest

run:
	PYWEBVIEW_GUI=qt $(RUN) python -m familytree.web.app --system-site-packages

clean:
	rm -rf .pytest_cache .ruff_cache __pycache__
	find . -type d -name "__pycache__" -exec rm -rf {} +

build:
	$(RUN) python -m PyInstaller --onefile --windowed --name "Delta Family Tree" \
		--add-data "$(NICEGUI_DIR):nicegui" \
		--add-data "src/familytree/compiler/templates:familytree/compiler/templates" \
		--add-data "src/assets:assets" \
		$(ADD_DATA) \
		$(ADD_BINARIES) \
		src/familytree/web/app.py