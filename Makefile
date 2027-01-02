# ---------------------------------------------------------------------------
# Build the site with Pandoc.
#
#   src/index.md, blog.md, tags.md   pages
#   src/posts/                  blog posts (.md, or .ipynb + same-name .yaml)
#   src/drafts/                 private drafts, not in Git, shown only by `make preview`
#   images/, files/             copied as-is (pictures, PDFs, ...)
#
# Output goes to docs/. Pushing a change in docs/ to master publishes it
# (.github/workflows/pages.yml; Settings → Pages → Source → GitHub Actions).
# scripts/build_index.py reads each post's front matter and writes the lists,
# previous/next links and per-post options into .build/.
# ---------------------------------------------------------------------------
.DEFAULT_GOAL := all
PANDOC := pandoc
PYTHON := python3
YEAR   := $(shell date +%Y)

ifeq ($(PREVIEW),1)
  OUT         := .build/preview/site
  BUILD       := .build/preview
  INDEX_FLAGS := --drafts
else
  OUT         := docs
  BUILD       := .build/site
  INDEX_FLAGS :=
endif

# Defines POSTS_MD, POSTS_NB, DRAFTS_MD, DRAFTS_NB and OPTS.<name>. Make
# regenerates it (and restarts) whenever a source file is added, removed or changed.
-include $(BUILD)/site.mk

SOURCE_DIRS := src src/posts $(if $(INDEX_FLAGS),$(wildcard src/drafts))
SOURCES     := $(wildcard src/*.md src/posts/*) $(if $(INDEX_FLAGS),$(wildcard src/drafts/*))

$(BUILD)/site.mk: $(SOURCE_DIRS) $(SOURCES) scripts/build_index.py
	@$(PYTHON) scripts/build_index.py --build $(BUILD) $(INDEX_FLAGS)

# ---------------------------------------------------------------- targets
PAGES_HTML  := $(patsubst src/%.md,$(OUT)/%.html,$(wildcard src/*.md))
POSTS_HTML  := $(POSTS_MD:src/posts/%.md=$(OUT)/posts/%.html)
POSTNB_HTML := $(POSTS_NB:src/posts/%.ipynb=$(OUT)/posts/%.html)
DRAFT_HTML  := $(DRAFTS_MD:src/drafts/%.md=$(OUT)/posts/%.html)
DRAFTNB_HTML := $(DRAFTS_NB:src/drafts/%.ipynb=$(OUT)/posts/%.html)

STATIC     := $(wildcard css/* js/* fonts/*.woff2 images/* files/*)
STATIC_OUT := $(addprefix $(OUT)/,$(STATIC))

DEPS := $(wildcard templates/*.html) site.yaml pandoc-crossref.yaml

# ---------------------------------------------------------------- pandoc
BASE := --standalone --metadata-file=$(CURDIR)/site.yaml -V year=$(YEAR) \
        --math-method=mathjax -t html5
MD   := -f markdown+east_asian_line_breaks
NB   := -f ipynb+east_asian_line_breaks
POST := --template=$(CURDIR)/templates/post.html -V root=../ -V is_posts=true --toc-depth=3 \
        --filter pandoc-crossref -M crossrefYaml=$(CURDIR)/pandoc-crossref.yaml

# $(call post,<input format>)
# Runs inside docs/posts/ so images land in docs/posts/media/<name>/.
define post
	@mkdir -p $(@D)
	cd $(@D) && $(PANDOC) $(BASE) $(POST) $(1) $(OPTS.$*) \
	  --resource-path=$(CURDIR)/$(<D) --extract-media=media/$* \
	  -o $(@F) $(CURDIR)/$<
endef

.PHONY: all clean serve preview new publish help
all: $(PAGES_HTML) $(POSTS_HTML) $(POSTNB_HTML) $(DRAFT_HTML) $(DRAFTNB_HTML) \
     $(STATIC_OUT) $(OUT)/.nojekyll

.SECONDEXPANSION:

$(PAGES_HTML): $(OUT)/%.html: src/%.md $(BUILD)/lists/%.html $(DEPS)
	@mkdir -p $(@D)
	$(PANDOC) $(BASE) $(MD) --template=templates/page.html -V root= $(OPTS.page.$*) -o $@ $<

$(POSTS_HTML): $(OUT)/posts/%.html: src/posts/%.md $(BUILD)/nav/%.html $(DEPS)
	$(call post,$(MD))

$(POSTNB_HTML): $(OUT)/posts/%.html: src/posts/%.ipynb $$(wildcard src/posts/$$*.yaml) $(BUILD)/nav/%.html $(DEPS)
	$(call post,$(NB))

$(DRAFT_HTML): $(OUT)/posts/%.html: src/drafts/%.md $(BUILD)/nav/%.html $(DEPS)
	$(call post,$(MD))

$(DRAFTNB_HTML): $(OUT)/posts/%.html: src/drafts/%.ipynb $$(wildcard src/drafts/$$*.yaml) $(BUILD)/nav/%.html $(DEPS)
	$(call post,$(NB))

$(STATIC_OUT): $(OUT)/%: %
	@mkdir -p $(@D)
	cp $< $@

$(OUT)/.nojekyll:
	@mkdir -p $(OUT)
	@touch $@

# ---------------------------------------------------------------- helpers
serve: all
	@echo "Open http://localhost:8000"
	cd $(OUT) && $(PYTHON) -m http.server 8000

# Local preview with drafts (src/drafts/ and draft: true). Never touches docs/.
preview:
	$(MAKE) serve PREVIEW=1

# Start a draft: make new name=langevin [title="Langevin 筆記"]
new:
	@$(PYTHON) scripts/post.py new "$(name)" "$(title)"

# Move a draft to src/posts/ dated today, then build. Commit and push yourself.
publish:
	@$(PYTHON) scripts/post.py publish "$(name)"
	@$(MAKE) all

# Deletes the generated files (docs/ and .build/). Sources are not touched.
clean:
	rm -rf docs .build

help:
	@echo "make           build the site into docs/"
	@echo "make serve     build, then preview at http://localhost:8000"
	@echo "make preview   same, including drafts (output in .build/, not docs/)"
	@echo "make new name=x [title=...]   start a draft in src/drafts/"
	@echo "make publish name=x           move a draft to src/posts/ and build"
	@echo "make clean     delete docs/ and .build/ (generated files only)"
