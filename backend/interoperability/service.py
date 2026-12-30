"""Metadata exchange: Dublin Core, JSON/CSV import-export, validation, duplicate detection,
and a working OAI-PMH 2.0 data provider for the repository's own public records.
"""
import csv
import io
import json
import re
from datetime import datetime
from xml.etree import ElementTree as ET

from backend.document_processing.chunker import chunk_pages
from backend.repository import service as repo
from config import BASE_DIR
from models.extensions import logger
from services.runtime import services
from utils.helpers import DOI_RE, ORCID_RE, extract_year, new_id, utc_now_iso

OAI_NS = "http://www.openarchives.org/OAI/2.0/"
DC_NS = "http://purl.org/dc/elements/1.1/"
OAI_DC_NS = "http://www.openarchives.org/OAI/2.0/oai_dc/"
XSI_NS = "http://www.w3.org/2001/XMLSchema-instance"

ET.register_namespace("", OAI_NS)
ET.register_namespace("oai_dc", OAI_DC_NS)
ET.register_namespace("dc", DC_NS)
ET.register_namespace("xsi", XSI_NS)

DC_FIELDS = ("title", "creator", "subject", "description", "date", "publisher",
             "identifier", "type", "format", "language", "rights")
EXPORT_FIELDS = ("_id", "oai_identifier", "title", "authors", "subjects", "keywords",
                 "abstract", "year", "institution", "department", "doi", "orcid",
                 "access", "dc:title", "dc:creator", "dc:subject", "dc:description",
                 "dc:date", "dc:publisher", "dc:identifier")


class InteropError(Exception):
    pass


def _split_list(value) -> list[str]:
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    if not value:
        return []
    return [v.strip() for v in re.split(r"[;|]", str(value)) if v.strip()]


def to_dublin_core(doc: dict) -> dict:
    return {
        "dc:title": doc.get("title", ""),
        "dc:creator": list(doc.get("authors", [])),
        "dc:subject": list(doc.get("subjects", [])) + list(doc.get("keywords", [])),
        "dc:description": doc.get("abstract", ""),
        "dc:date": str(doc.get("year") or ""),
        "dc:publisher": doc.get("institution", ""),
        "dc:identifier": doc.get("doi") or f"oai:scholarsphere.ai:{doc['_id']}",
        "dc:type": "Text",
        "dc:format": "application/pdf",
        "dc:language": "en",
        "dc:rights": doc.get("access", "public"),
    }


def from_dublin_core(record: dict) -> dict:
    """Map either flat DC keys ('dc:title') or OAI DC nested dict into a repository record."""
    dc = record.get("dc") if isinstance(record.get("dc"), dict) else record
    def field(name, alt=None):
        return dc.get(f"dc:{name}", dc.get(name, dc.get(alt) if alt else "")) or ""
    authors = _split_list(field("creator", "authors"))
    subjects = _split_list(field("subject", "subjects"))
    abstract = str(field("description", "abstract") or "")
    year = field("date", "year")
    try:
        year = int(year) if str(year).strip().isdigit() else extract_year(str(year))
    except (TypeError, ValueError):
        year = None
    doi = str(record.get("doi") or "")
    if not doi:
        ident = str(field("identifier") or "")
        doi = DOI_RE.search(ident).group(0) if DOI_RE.search(ident) else ""
    return {
        "title": str(field("title") or "").strip()[:300],
        "authors": authors[:15],
        "abstract": abstract[:5000],
        "keywords": _split_list(record.get("keywords"))[:15],
        "subjects": subjects[:10] or ["Interdisciplinary"],
        "institution": str(record.get("institution") or field("publisher"))[:180],
        "department": str(record.get("department") or "")[:180],
        "year": year,
        "doi": doi,
        "orcid": str(record.get("orcid") or "")[:40],
        "access": str(record.get("access") or "public"),
    }


def validate_metadata(record: dict) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    if not record.get("title") or len(record["title"]) < 5:
        errors.append("Title is required (minimum 5 characters).")
    if not record.get("authors"):
        warnings.append("No authors provided.")
    if record.get("year") is not None:
        try:
            y = int(record["year"])
            if not (1900 <= y <= datetime.utcnow().year + 1):
                errors.append("Publication year is out of range.")
        except (TypeError, ValueError):
            errors.append("Publication year must be an integer.")
    else:
        warnings.append("Publication year missing.")
    if record.get("doi") and not DOI_RE.fullmatch(record["doi"].strip()):
        warnings.append("DOI does not match standard 10.xxxx/... format.")
    if record.get("orcid") and not ORCID_RE.fullmatch(record["orcid"].strip()):
        warnings.append("ORCID does not match 0000-0000-0000-0000 format.")
    return errors, warnings


def _norm_title(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (title or "").lower()).strip()


def detect_duplicates(records: list[dict], existing: list[dict] | None = None) -> list[dict]:
    existing = existing if existing is not None else services.store["documents"].all()
    by_doi = {str(d.get("doi", "")).lower(): d for d in existing if d.get("doi")}
    by_title = {_norm_title(d.get("title", "")): d for d in existing if d.get("title")}
    seen_doi, seen_title = set(), set()
    flagged = []
    for rec in records:
        doi = str(rec.get("doi") or "").lower()
        title = _norm_title(rec.get("title", ""))
        dup = None
        if doi and (doi in by_doi or doi in seen_doi):
            dup = "Duplicate DOI"
        elif title and (title in by_title or title in seen_title):
            dup = "Duplicate title"
        if doi:
            seen_doi.add(doi)
        if title:
            seen_title.add(title)
        flagged.append({"record": rec, "duplicate_reason": dup})
    return flagged


def import_records(records: list[dict], user, source: str = "json") -> dict:
    """Validate, detect duplicates and insert metadata-only records into the repository."""
    if user.role == "guest":
        raise InteropError("Guest accounts cannot import metadata.")
    normalized = []
    invalid = []
    for idx, raw in enumerate(records, start=1):
        if not isinstance(raw, dict):
            invalid.append({"row": idx, "error": "Record is not an object"})
            continue
        rec = from_dublin_core(raw)
        errors, warnings = validate_metadata(rec)
        if errors:
            invalid.append({"row": idx, "title": rec.get("title", "")[:80], "errors": errors})
            continue
        rec["_warnings"] = warnings
        normalized.append(rec)
    checked = detect_duplicates(normalized)
    inserted, duplicates = [], []
    for entry in checked:
        if entry["duplicate_reason"]:
            duplicates.append({"title": entry["record"].get("title", ""), "reason": entry["duplicate_reason"]})
            continue
        rec = entry["record"]
        warnings = rec.pop("_warnings", [])
        doc_id = new_id()
        doc = {
            "_id": doc_id, "key": f"import-{doc_id[:10]}", **rec,
            "file_path": "", "filename": "", "file_size": 0, "page_count": 0,
            "uploader_id": user.id, "uploaded_by": user.full_name,
            "version": 1, "version_chain": [], "superseded_by": None,
            "is_sample": False, "import_source": source, "warnings": warnings,
            "extraction_status": "metadata_only",
            "views": 0, "downloads": 0,
            "created_at": utc_now_iso(), "updated_at": utc_now_iso(),
        }
        doc["dc"] = to_dublin_core(doc)
        services.store["documents"].insert_one(doc)
        abstract = doc.get("abstract", "")
        if abstract:
            services.store["document_chunks"].insert_many(chunk_pages(
                [{"page": 1, "text": f"{doc['title']}\n{abstract}"}], doc_id
            ))
        inserted.append({"_id": doc_id, "title": doc["title"], "warnings": warnings})
    if inserted:
        repo._sync_derived_services()
    return {"inserted": inserted, "duplicates": duplicates, "invalid": invalid,
            "total_input": len(records)}


def parse_json_import(text: str) -> list[dict]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise InteropError(f"Invalid JSON: {exc}") from exc
    if isinstance(data, dict):
        data = data.get("records") or data.get("documents") or [data]
    if not isinstance(data, list):
        raise InteropError("JSON must be a list of records or an object with 'records'.")
    return data


def parse_csv_import(text: str) -> list[dict]:
    try:
        reader = csv.DictReader(io.StringIO(text))
        return [dict(row) for row in reader]
    except csv.Error as exc:
        raise InteropError(f"Invalid CSV: {exc}") from exc


def export_records(fmt: str = "json") -> str:
    docs = services.store["documents"].all()
    rows = []
    for d in docs:
        row = {k: d.get(k) for k in EXPORT_FIELDS}
        row["oai_identifier"] = f"oai:scholarsphere.ai:{d['_id']}"
        row["authors"] = "; ".join(d.get("authors", []))
        row["subjects"] = "; ".join(d.get("subjects", []))
        row["keywords"] = "; ".join(d.get("keywords", []))
        dc = d.get("dc") or to_dublin_core(d)
        for key in ("creator", "subject"):
            val = dc.get(f"dc:{key}", [])
            row[f"dc:{key}"] = "; ".join(val) if isinstance(val, list) else val
        row["dc:description"] = dc.get("dc:description", "")
        rows.append(row)
    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=list(EXPORT_FIELDS))
        writer.writeheader()
        writer.writerows(rows)
        return buf.getvalue()
    if fmt == "json":
        return json.dumps({"records": rows}, ensure_ascii=False, indent=2)
    raise InteropError("Supported export formats: json, csv")


# --- OAI-PMH 2.0 provider (serves the platform's own public records) ---

def _oai_error(code: str, message: str) -> str:
    root = ET.Element(f"{{{OAI_NS}}}OAI-PMH")
    ET.SubElement(root, f"{{{OAI_NS}}}responseDate").text = datetime.utcnow().isoformat() + "Z"
    ET.SubElement(root, f"{{{OAI_NS}}}request").text = "SCHOLARSPHERE"
    err = ET.SubElement(root, f"{{{OAI_NS}}}error", {"code": code})
    err.text = message
    return ET.tostring(root, encoding="unicode", xml_declaration=True)


def _oai_root(request_url: str) -> ET.Element:
    root = ET.Element(f"{{{OAI_NS}}}OAI-PMH")
    ET.SubElement(root, f"{{{OAI_NS}}}responseDate").text = datetime.utcnow().isoformat() + "Z"
    req = ET.SubElement(root, f"{{{OAI_NS}}}request")
    req.text = request_url
    return root


def _oai_header(doc: dict) -> ET.Element:
    header = ET.Element(f"{{{OAI_NS}}}header")
    ET.SubElement(header, f"{{{OAI_NS}}}identifier").text = f"oai:scholarsphere.ai:{doc['_id']}"
    ET.SubElement(header, f"{{{OAI_NS}}}datestamp").text = str(doc.get("created_at", "")[:10])
    for subj in doc.get("subjects", [])[:5]:
        ET.SubElement(header, f"{{{OAI_NS}}}setSpec").text = re.sub(r"[^a-z0-9]+", "_", subj.lower()).strip("_")
    return header


def _oai_dc_record(doc: dict) -> ET.Element:
    record = ET.Element(f"{{{OAI_NS}}}record")
    record.append(_oai_header(doc))
    metadata = ET.SubElement(record, f"{{{OAI_NS}}}metadata")
    dc_root = ET.SubElement(metadata, f"{{{OAI_DC_NS}}}dc", {
        f"{{{XSI_NS}}}schemaLocation": f"{OAI_DC_NS} https://www.openarchives.org/OAI/2.0/oai_dc.xsd",
    })
    dc = doc.get("dc") or to_dublin_core(doc)
    for tag in DC_FIELDS:
        val = dc.get(f"dc:{tag}", "")
        values = val if isinstance(val, list) else ([val] if val else [])
        for v in values:
            ET.SubElement(dc_root, f"{{{DC_NS}}}{tag}").text = str(v)
    return record


def handle_oai_pmh(args: dict, request_url: str = "") -> str:
    verb = args.get("verb", "")
    if verb not in {"Identify", "ListMetadataFormats", "ListIdentifiers", "ListRecords", "GetRecord"}:
        return _oai_error("badVerb", "Illegal or missing OAI-PMH verb.")
    if any(k not in {"verb", "metadataPrefix", "from", "until", "set", "identifier", "resumptionToken"}
           for k in args):
        return _oai_error("badArgument", "Unknown argument supplied.")
    root = _oai_root(request_url)

    if verb == "Identify":
        node = ET.SubElement(root, f"{{{OAI_NS}}}Identify")
        for tag, val in {
            "repositoryName": "ScholarSphere AI Academic Repository",
            "baseURL": request_url or "http://127.0.0.1:5000/api/oai",
            "protocolVersion": "2.0",
            "earliestDatestamp": "2020-01-01",
            "deletedRecord": "no",
            "granularity": "YYYY-MM-DD",
            "adminEmail": "admin@scholarsphere.local",
            "description": "Independent academic prototype; sample records are synthetic.",
        }.items():
            ET.SubElement(node, f"{{{OAI_NS}}}{tag}").text = val
    elif verb == "ListMetadataFormats":
        node = ET.SubElement(root, f"{{{OAI_NS}}}ListMetadataFormats")
        fmt = ET.SubElement(node, f"{{{OAI_NS}}}metadataFormat")
        for tag, val in {"metadataPrefix": "oai_dc", "schema": OAI_DC_NS,
                         "metadataNamespace": DC_NS}.items():
            ET.SubElement(fmt, f"{{{OAI_NS}}}{tag}").text = val
    elif verb in {"ListIdentifiers", "ListRecords"}:
        prefix = args.get("metadataPrefix", "")
        if prefix != "oai_dc":
            return _oai_error("badArgument", "metadataPrefix must be 'oai_dc'.")
        docs = [d for d in services.store["documents"].all() if d.get("access") == "public"]
        if args.get("from"):
            docs = [d for d in docs if str(d.get("created_at", ""))[:10] >= args["from"]]
        if args.get("until"):
            docs = [d for d in docs if str(d.get("created_at", ""))[:10] <= args["until"]]
        if args.get("set"):
            docs = [d for d in docs if args["set"] in
                    {re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_") for s in d.get("subjects", [])}]
        docs.sort(key=lambda d: str(d.get("created_at", "")))
        try:
            offset = max(0, int(args.get("resumptionToken") or 0))
        except ValueError:
            return _oai_error("badResumptionToken", "Invalid resumptionToken.")
        page_size = 25
        chunk = docs[offset:offset + page_size]
        if not chunk:
            return _oai_error("noRecordsMatch", "No records match the request.")
        node = ET.SubElement(root, f"{{{OAI_NS}}}{verb}")
        for doc in chunk:
            if verb == "ListIdentifiers":
                node.append(_oai_header(doc))
            else:
                node.append(_oai_dc_record(doc))
        if offset + page_size < len(docs):
            ET.SubElement(node, f"{{{OAI_NS}}}resumptionToken",
                          {"completeListSize": str(len(docs)), "cursor": str(offset)}).text = str(offset + page_size)
        else:
            ET.SubElement(node, f"{{{OAI_NS}}}resumptionToken")
    elif verb == "GetRecord":
        prefix = args.get("metadataPrefix", "")
        identifier = args.get("identifier", "")
        if prefix != "oai_dc" or not identifier:
            return _oai_error("badArgument", "identifier and metadataPrefix=oai_dc are required.")
        doc_id = identifier.rsplit(":", 1)[-1]
        doc = services.store["documents"].find_one({"_id": doc_id, "access": "public"})
        if not doc:
            return _oai_error("idDoesNotExist", "The specified identifier does not exist.")
        node = ET.SubElement(root, f"{{{OAI_NS}}}GetRecord")
        node.append(_oai_dc_record(doc))
    return ET.tostring(root, encoding="unicode", xml_declaration=True)
