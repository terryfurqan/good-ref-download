---
name: good-ref-download
description: >
  Batch-download academic PDFs from Sci-Hub mirrors using pure DOI
  normalization and modern Sci-Hub HTML selectors (citation_pdf_url,
  div.pdf object[data], div.download a[href], #pdf[src]) with strict
  %PDF- magic-byte verification. Use when the user asks to run
  good-ref-download, download papers from an undownloaded_links.html
  table or DOI list via Sci-Hub, or retry failed DOI downloads.
---

# Good Ref Download

Reliable, multi-threaded Sci-Hub PDF downloader that fixes two common
failure modes in legacy tools like `scidownl`:
1. **Pure DOI normalization**: Strips `https://doi.org/`, `http://doi.org/`,
   and `doi:` prefixes so mirrors receive bare `10.xxxx/...` identifiers.
2. **Modern Sci-Hub HTML extraction**: Probes `meta[name='citation_pdf_url']`,
   `div.pdf object[data]`, `div.download a[href]`, `#pdf[src]`,
   `embed[type='application/pdf']`, and `iframe#pdf` in order.
3. **Atomic `%PDF-` verification**: Streams into a temp directory first,
   verifies file size (`> 10 KB`) and `%PDF-` header, and only then moves
   the file into the target `pdfs/` folder.

## Prerequisites

Install dependencies (or use an existing venv with `requests` and `beautifulsoup4`):

```bash
pip install -r scripts/../requirements.txt
```

## Usage

### 1. From an HTML table (e.g. `undownloaded_links.html`)

Reads `tbody tr` rows containing `a.doi-btn` and `code.fn-code`:

```bash
python3 scripts/good_ref_download.py \
  --html "/path/to/outputs/undownloaded_links.html" \
  --out-dir "/path/to/pdfs" \
  --workers 4 \
  --report "/path/to/batch_report.json"
```

### 2. From a single DOI or a text file of DOIs

```bash
# Single DOI
python3 scripts/good_ref_download.py --doi "10.1016/j.jseaes.2004.05.009" --out-dir "./pdfs"

# Text file (one DOI per line, optional tab/comma-separated target filename)
python3 scripts/good_ref_download.py --dois "./dois.txt" --out-dir "./pdfs" --workers 4
```

### 3. Custom mirrors or dynamic mirror discovery

```bash
python3 scripts/good_ref_download.py \
  --html "./undownloaded_links.html" \
  --out-dir "./pdfs" \
  --discover-mirrors
```

## Notes
- Sci-Hub's archive mostly covers publications up to ~2021–2022; newer
  paywalled papers (2023–2026) will be reported under `failed` in the JSON
  report.
- For Open Access (`OA: gold/green/hybrid`) papers that fail on Sci-Hub,
  download directly from the publisher or Unpaywall.
