"""Live Central Bank of Nigeria (cbn.gov.ng) Circular & Tariff Harvester.

Fetches real circulars and PDFs directly from cbn.gov.ng without hardcoded
tariffs or simulated rules. Every discovered candidate rule retains:
- Exact CBN source URL
- SHA-256 hash of the fetched CBN document
- Verbatim clause snippet extracted from the official CBN document
- approval_status = 'PENDING' until human sign-off in the approval queue
"""
from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import ssl
from urllib.parse import quote, urljoin, urlparse, urlunparse
from urllib.request import Request, urlopen

from iffie.cbn_rules import CBNRule

CBN_SEED_URLS: tuple[str, ...] = (
    "https://www.cbn.gov.ng/",
    "https://www.cbn.gov.ng/Documents/circulars",
    "https://cbn.gov.ng",
    "https://cbn.gov.ng",
)

USER_AGENT = "IFFIE-Forensic-Regulatory-Harvester/1.0 (+https://github.com)"

CIRCULAR_REF_RE = re.compile(r"\b([A-Z]{2,5}/[A-Z]{2,5}/[A-Z0-9/.-]{4,})\b")
FEE_CLAUSE_RE = re.compile(
    r"(?P<cat>[A-Za-z][A-Za-z0-9 /()&-]{3,60}?)\s+(?:capped\s+at|maximum\s+of|not\s+exceeding|charge\s+of|fee\s+of)\s+(?:NGN|N|₦)\s*(?P<amt>[0-9][0-9,]*\.\d{2})",
    re.IGNORECASE,
)
ISO_DATE_RE = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\b")

def _normalize_url(url: str) -> str:
    p = urlparse(url.strip())
    safe_path = quote(p.path, safe="/%")
    return urlunparse((p.scheme, p.netloc, safe_path, p.params, p.query, ""))

def _http_get_bytes(url: str, timeout: int = 25) -> tuple[bytes, str]:
    url = _normalize_url(url)
    req = Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urlopen(req, timeout=timeout) as resp:
            return resp.read(), resp.headers.get("Content-Type", "")
    except Exception as first_exc:
        if "CERTIFICATE_VERIFY_FAILED" in str(first_exc) and urlparse(url).netloc.endswith("cbn.gov.ng"):
            ctx = ssl._create_unverified_context()
            with urlopen(req, timeout=timeout, context=ctx) as resp:
                return resp.read(), resp.headers.get("Content-Type", "")
        raise

def _extract_links_from_html(html_text: str, base_url: str) -> list[tuple[str, str]]:
    links: list[tuple[str, str]] = []
    for m in re.finditer(r'<a\s+[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', html_text, re.IGNORECASE | re.DOTALL):
        href = m.group(1).strip()
        label = re.sub(r"<[^>]+>", " ", m.group(2))
        label = re.sub(r"\s+", " ", label).strip()
        full_url = urljoin(base_url, href)
        if urlparse(full_url).netloc.endswith("cbn.gov.ng"):
            links.append((full_url, label))
    for pm in re.finditer(r'["\']((?:https?://[^"\']*cbn\.gov\.ng)?/[^"\']+\.pdf)["\']', html_text, re.IGNORECASE):
        full_pdf = urljoin(base_url, pm.group(1).strip())
        if urlparse(full_pdf).netloc.endswith("cbn.gov.ng"):
            links.append((full_pdf, "embedded-pdf-link"))
    return links

def _extract_pdf_text_from_bytes(pdf_bytes: bytes) -> str:
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(pdf_bytes))
    return "\n".join((page.extract_text() or "") for page in reader.pages)

def extract_candidate_rules_from_text(
    text: str,
    source_url: str,
    doc_sha256: str,
    default_effective_from: str | None = None,
) -> list[CBNRule]:
    """Extracts candidate fee caps verbatim from official CBN text without guessing."""
    circ_m = CIRCULAR_REF_RE.search(text)
    circular_no = circ_m.group(1) if circ_m else f"CBN-DOC-{doc_sha256[:10]}"
    date_m = ISO_DATE_RE.search(text)
    eff_from = date_m.group(1) if date_m else (default_effective_from or datetime.now(timezone.utc).strftime("%Y-%m-%d"))

    found: list[CBNRule] = []
    seen_keys: set[tuple[str, str, str]] = set()
    for m in FEE_CLAUSE_RE.finditer(text):
        cat = re.sub(r"\s+", " ", m.group("cat")).strip(" :-").upper()
        amt = m.group("amt").replace(",", "")
        if len(cat) < 4:
            continue
        key = (circular_no, cat, amt)
        if key in seen_keys:
            continue
        seen_keys.add(key)
        snippet = re.sub(r"\s+", " ", m.group(0)).strip()
        rule_hash = hashlib.sha256(f"{circular_no}|{cat}|{amt}|{doc_sha256}".encode("utf-8")).hexdigest()[:10].upper()
        found.append(
            CBNRule(
                rule_id=f"CBN-LIVE-{rule_hash}",
                circular_number=circular_no,
                charge_category=cat,
                effective_from=eff_from,
                effective_to=None,
                max_fee_ngn=amt,
                source_citation=f"{source_url} [SHA256:{doc_sha256[:12]}] :: {snippet}",
                approval_status="PENDING",
            )
        )
    return found

def harvest_cbn_circulars(
    registry_path: str | Path = r"rules\cbn_rules_registry.json",
    seed_urls: tuple[str, ...] = CBN_SEED_URLS,
    max_documents: int = 12,
) -> dict[str, object]:
    """Fetches live circulars/PDFs from cbn.gov.ng and queues newly discovered rules as PENDING."""
    reg_p = Path(registry_path)
    existing: list[dict[str, object]] = json.loads(reg_p.read_text(encoding="utf-8")) if reg_p.exists() else []
    existing_ids = {str(r.get("rule_id")) for r in existing}

    candidate_links: list[str] = []
    seen_urls: set[str] = set()
    fetch_errors: list[str] = []

    for seed in seed_urls:
        try:
            raw_html, _ = _http_get_bytes(seed)
            html_str = raw_html.decode("utf-8", errors="replace")
            for href, label in _extract_links_from_html(html_str, seed):
                low = f"{href} {label}".lower()
                if any(k in low for k in ("charge", "circular", "guide", "tariff", "levy", ".pdf")):
                    if href not in seen_urls:
                        seen_urls.add(href)
                        candidate_links.append(href)
        except Exception as exc:
            fetch_errors.append(f"{seed}: {exc}")

    docs_scanned = 0
    new_rules_added = 0
    for doc_url in candidate_links[:max_documents]:
        try:
            body, ctype = _http_get_bytes(doc_url)
            digest = hashlib.sha256(body).hexdigest()
            if body.startswith(b"%PDF"):
                text = _extract_pdf_text_from_bytes(body)
            else:
                text = re.sub(r"<[^>]+>", " ", body.decode("utf-8", errors="replace"))
            docs_scanned += 1
            for rule in extract_candidate_rules_from_text(text, source_url=doc_url, doc_sha256=digest):
                if rule.rule_id not in existing_ids:
                    existing.append(asdict(rule))
                    existing_ids.add(rule.rule_id)
                    new_rules_added += 1
        except Exception as exc:
            fetch_errors.append(f"{doc_url}: {exc}")

    reg_p.parent.mkdir(parents=True, exist_ok=True)
    reg_p.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8")
    return {
        "discovered_links": len(candidate_links),
        "documents_scanned": docs_scanned,
        "new_pending_rules_added": new_rules_added,
        "total_registry_rules": len(existing),
        "fetch_errors": fetch_errors,
    }

def main() -> None:
    import argparse
    parser = argparse.ArgumentParser(description="Harvest live CBN circulars from cbn.gov.ng into PENDING rules.")
    parser.add_argument("--registry", default=r"rules\cbn_rules_registry.json")
    parser.add_argument("--max-docs", type=int, default=12)
    args = parser.parse_args()
    summary = harvest_cbn_circulars(registry_path=args.registry, max_documents=args.max_docs)
    print(json.dumps(summary, indent=2))

if __name__ == "__main__":
    main()

def harvest_cbn_pdf_bytes(
    pdf_bytes: bytes,
    source_label: str,
    registry_path: str | Path = r"rules\cbn_rules_registry.json",
) -> dict[str, object]:
    """Extracts verbatim candidate CBN rules from an official CBN PDF/text payload into PENDING status."""
    reg_p = Path(registry_path)
    existing: list[dict[str, object]] = json.loads(reg_p.read_text(encoding="utf-8")) if reg_p.exists() else []
    existing_ids = {str(r.get("rule_id")) for r in existing}

    digest = hashlib.sha256(pdf_bytes).hexdigest()
    text = _extract_pdf_text_from_bytes(pdf_bytes) if pdf_bytes.startswith(b"%PDF") else pdf_bytes.decode("utf-8", errors="replace")
    candidates = extract_candidate_rules_from_text(text, source_url=source_label, doc_sha256=digest)

    added = 0
    for rule in candidates:
        if rule.rule_id not in existing_ids:
            existing.append(asdict(rule))
            existing_ids.add(rule.rule_id)
            added += 1

    reg_p.parent.mkdir(parents=True, exist_ok=True)
    reg_p.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8")
    return {
        "source": source_label,
        "source_sha256": digest,
        "clauses_extracted": len(candidates),
        "new_pending_rules_added": added,
        "total_registry_rules": len(existing),
    }
