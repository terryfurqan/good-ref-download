#!/usr/bin/env python3
"""
good_ref_download.py — Reliable Sci-Hub PDF batch downloader.

Fixes legacy scidownl issues by:
1. Normalizing DOIs to bare `10.xxxx/...` format.
2. Extracting PDF URLs using modern Sci-Hub HTML selectors.
3. Verifying `%PDF-` magic bytes & minimum size before saving to target dir.
"""

import argparse
import json
import os
import re
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, List, Optional, Tuple

import requests
from bs4 import BeautifulSoup

DEFAULT_MIRRORS = [
    "https://sci-hub.ru",
    "https://sci-hub.st",
    "https://sci-hub.se",
]
DOMAIN_SOURCE_URL = "http://tool.yovisun.com/scihub"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
}


def normalize_doi(raw: str) -> str:
    """Strip URL/protocol prefixes and return a bare DOI (e.g. 10.1016/...)."""
    doi = raw.strip()
    for prefix in ("https://doi.org/", "http://doi.org/", "https://dx.doi.org/", "http://dx.doi.org/", "doi:"):
        if doi.lower().startswith(prefix):
            doi = doi[len(prefix):]
    return doi.strip()


def sanitize_filename(name: str) -> str:
    """Ensure a safe .pdf filename."""
    cleaned = re.sub(r'[\\/:*?"<>|]+', "_", name.strip())
    if not cleaned.lower().endswith(".pdf"):
        cleaned += ".pdf"
    return cleaned


def discover_mirrors(timeout: int = 10) -> List[str]:
    """Optionally crawl active Sci-Hub mirrors and merge with defaults."""
    mirrors = list(DEFAULT_MIRRORS)
    try:
        resp = requests.get(DOMAIN_SOURCE_URL, headers=HEADERS, timeout=timeout)
        found = re.findall(r"https?://sci-hub\.[a-z]{2,6}", resp.text)
        for url in found:
            if not url.endswith(".fun") and url not in mirrors:
                mirrors.append(url)
    except Exception:
        pass
    return mirrors


def extract_pdf_url(html: str, base_url: str) -> Optional[str]:
    """Extract PDF URL from Sci-Hub HTML using modern and legacy selectors."""
    soup = BeautifulSoup(html, "html.parser")
    selectors = [
        ("meta[name='citation_pdf_url']", "content"),
        ("div.pdf object", "data"),
        ("div.download a", "href"),
        ("#pdf", "src"),
        ("embed[type='application/pdf']", "src"),
        ("iframe#pdf", "src"),
    ]
    for sel, attr in selectors:
        tag = soup.select_one(sel)
        if tag and tag.get(attr):
            url = tag.get(attr).split("#")[0].strip()
            if url.startswith("//"):
                return "https:" + url
            if url.startswith("/"):
                return base_url.rstrip("/") + url
            if url.startswith("http"):
                return url
    return None


def is_valid_pdf(path: str, min_bytes: int = 10240) -> bool:
    """Check file exists, exceeds min_bytes, and starts with %PDF-."""
    if not os.path.exists(path) or os.path.getsize(path) <= min_bytes:
        return False
    with open(path, "rb") as f:
        return f.read(5) == b"%PDF-"


def parse_html_tasks(html_path: str) -> List[Tuple[str, str, str]]:
    """Parse (id, doi, target_filename) from undownloaded_links.html."""
    with open(html_path, "r", encoding="utf-8") as f:
        soup = BeautifulSoup(f.read(), "html.parser")
    tasks = []
    for idx, row in enumerate(soup.select("tbody tr"), 1):
        slr_id = row.get("data-id") or f"ITEM-{idx:03d}"
        doi_el = row.select_one("a.doi-btn") or row.select_one("a[href*='doi.org']")
        if not doi_el or not doi_el.get("href"):
            continue
        doi = normalize_doi(doi_el["href"])
        fn_el = row.select_one("code.fn-code")
        target_fn = sanitize_filename(fn_el.text) if fn_el else sanitize_filename(doi)
        tasks.append((slr_id, doi, target_fn))
    return tasks


def parse_doi_file(file_path: str) -> List[Tuple[str, str, str]]:
    """Parse DOIs from a text file (one DOI per line, optional target filename after tab/comma)."""
    tasks = []
    with open(file_path, "r", encoding="utf-8") as f:
        for idx, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = re.split(r"[\t,]+", line, maxsplit=1)
            doi = normalize_doi(parts[0])
            target_fn = sanitize_filename(parts[1]) if len(parts) > 1 else sanitize_filename(doi)
            tasks.append((f"DOI-{idx:03d}", doi, target_fn))
    return tasks


def download_one(
    item: Tuple[str, str, str],
    out_dir: str,
    tmp_dir: str,
    mirrors: List[str],
    timeout: int = 20,
) -> Tuple[str, Dict]:
    slr_id, doi, target_fn = item
    target_path = os.path.join(out_dir, target_fn)
    tmp_path = os.path.join(tmp_dir, target_fn)

    if is_valid_pdf(target_path):
        return ("skipped", {"id": slr_id, "doi": doi, "file": target_fn})

    last_err = "not found on scihub"
    for mirror in mirrors:
        try:
            resp = requests.get(
                f"{mirror.rstrip('/')}/{doi}",
                headers=HEADERS,
                timeout=timeout,
                allow_redirects=True,
            )
            if resp.status_code != 200:
                last_err = f"{mirror} HTTP {resp.status_code}"
                continue

            pdf_url = extract_pdf_url(resp.text, mirror)
            if not pdf_url:
                last_err = f"{mirror} article not in Sci-Hub"
                continue

            pdf_resp = requests.get(pdf_url, headers=HEADERS, timeout=max(timeout, 30), stream=True)
            if pdf_resp.status_code != 200:
                last_err = f"PDF HTTP {pdf_resp.status_code}"
                continue

            with open(tmp_path, "wb") as out_f:
                for chunk in pdf_resp.iter_content(chunk_size=8192):
                    if chunk:
                        out_f.write(chunk)

            if is_valid_pdf(tmp_path):
                shutil.move(tmp_path, target_path)
                size_kb = os.path.getsize(target_path) // 1024
                return (
                    "success",
                    {"id": slr_id, "doi": doi, "file": target_fn, "size_kb": size_kb, "mirror": mirror},
                )

            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            last_err = "invalid or empty PDF"
        except Exception as exc:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            last_err = str(exc)

    return ("failed", {"id": slr_id, "doi": doi, "file": target_fn, "reason": last_err})


def main() -> None:
    parser = argparse.ArgumentParser(description="Reliable Sci-Hub PDF batch downloader")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--html", help="Path to HTML file containing DOI links (e.g. undownloaded_links.html)")
    group.add_argument("--dois", help="Path to text file with one DOI per line")
    group.add_argument("--doi", help="Single DOI string to download")

    parser.add_argument("--out-dir", default="./pdfs", help="Target directory for downloaded PDFs")
    parser.add_argument("--workers", type=int, default=4, help="Number of concurrent download workers")
    parser.add_argument("--timeout", type=int, default=20, help="HTTP timeout in seconds")
    parser.add_argument("--mirrors", help="Comma-separated list of Sci-Hub mirror URLs")
    parser.add_argument("--discover-mirrors", action="store_true", help="Also crawl dynamic mirror list")
    parser.add_argument("--report", help="Optional path to write JSON summary report")
    args = parser.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    if args.html:
        tasks = parse_html_tasks(args.html)
    elif args.dois:
        tasks = parse_doi_file(args.dois)
    else:
        doi = normalize_doi(args.doi)
        tasks = [("DOI-001", doi, sanitize_filename(doi))]

    mirrors = [m.strip() for m in args.mirrors.split(",") if m.strip()] if args.mirrors else list(DEFAULT_MIRRORS)
    if args.discover_mirrors:
        mirrors = discover_mirrors()

    results = {"success": [], "failed": [], "skipped": []}
    with tempfile.TemporaryDirectory(prefix="good_ref_dl_") as tmp_dir:
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
            futures = [ex.submit(download_one, t, args.out_dir, tmp_dir, mirrors, args.timeout) for t in tasks]
            for fut in as_completed(futures):
                status, info = fut.result()
                results[status].append(info)
                detail = f"{info['size_kb']} KB" if status == "success" else info.get("reason", "already exists")
                print(f"[{status.upper()}] {info['id']} -> {info['file']} ({detail})")

    for key in results:
        results[key].sort(key=lambda x: x["id"])

    if args.report:
        with open(args.report, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2)

    print("\n=== SUMMARY ===")
    print(f"Total:   {len(tasks)}")
    print(f"Success: {len(results['success'])}")
    print(f"Failed:  {len(results['failed'])}")
    print(f"Skipped: {len(results['skipped'])}")


if __name__ == "__main__":
    main()
