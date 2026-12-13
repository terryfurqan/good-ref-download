# good-ref-download

Reliable, multi-threaded Sci-Hub PDF batch downloader & Antigravity/Claude Agent Skill.

## Why?

Legacy tools like `scidownl` (v1.0.2) often fail on modern Sci-Hub mirrors because:
1. Passing `https://doi.org/...` leaves `doi.org/` in the DOI payload.
2. Modern Sci-Hub HTML uses `<meta name="citation_pdf_url">`, `div.pdf object[data]`, and `div.download a[href]` rather than `#pdf[src]`.

`good-ref-download` fixes both issues and validates every downloaded file with `%PDF-` magic-byte & size checks before moving it to your target directory.

## Installation

```bash
pip install -r requirements.txt
```

## Usage

```bash
# 1. Batch download from an undownloaded_links.html table
python3 scripts/good_ref_download.py \
  --html "./undownloaded_links.html" \
  --out-dir "./pdfs" \
  --workers 4 \
  --report "./batch_report.json"

# 2. Single DOI
python3 scripts/good_ref_download.py --doi "10.1016/j.jseaes.2004.05.009" --out-dir "./pdfs"

# 3. Text file of DOIs (one per line, optional tab/comma target filename)
python3 scripts/good_ref_download.py --dois "./dois.txt" --out-dir "./pdfs"
```

## Use as an Agent Skill

Copy this folder into your skills directory (e.g. `~/.gemini/config/skills/good-ref-download/` or `~/.claude/skills/good-ref-download/`).
