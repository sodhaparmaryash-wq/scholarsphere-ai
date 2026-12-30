"""OAI-PMH 2.0 harvesting client.

Makes real HTTP requests to a user-supplied OAI-PMH base URL and parses ListRecords
responses (including resumptionToken pagination). Never invents or mocks responses.
"""
from urllib.parse import urlencode
import xml.etree.ElementTree as ET
import requests

from backend.interoperability.service import OAI_NS, DC_NS, from_dublin_core

OAI_ERRORS = {
    "badVerb", "badArgument", "badResumptionToken", "cannotDisseminateFormat",
    "idDoesNotExist", "noRecordsMatch", "noMetadataFormats", "noSetHierarchy",
}


class HarvestError(Exception):
    pass


class OAIHarvester:
    def __init__(self, base_url: str, timeout: int = 20, max_records: int = 200):
        self.base_url = (base_url or "").strip().rstrip("?&")
        self.timeout = timeout
        self.max_records = max_records
        if not self.base_url.startswith(("http://", "https://")):
            raise HarvestError("A valid http(s) OAI-PMH base URL is required.")

    def _fetch(self, params: dict) -> ET.Element:
        try:
            resp = requests.get(self.base_url, params=params, timeout=self.timeout)
            resp.raise_for_status()
            return ET.fromstring(resp.content)
        except (requests.RequestException, ET.ParseError) as exc:
            raise HarvestError(f"OAI-PMH request failed: {exc}") from exc

    @staticmethod
    def _check_error(root: ET.Element) -> None:
        err = root.find(f"{{{OAI_NS}}}error")
        if err is not None and err.get("code") in OAI_ERRORS:
            raise HarvestError(f"OAI-PMH {err.get('code')}: {err.text or ''}")

    def harvest(self, metadata_prefix: str = "oai_dc", from_date: str = "",
                until_date: str = "", set_spec: str = "") -> list[dict]:
        params = {"verb": "ListRecords", "metadataPrefix": metadata_prefix}
        if from_date:
            params["from"] = from_date
        if until_date:
            params["until"] = until_date
        if set_spec:
            params["set"] = set_spec
        records, token = [], None
        while len(records) < self.max_records:
            req_params = {"verb": "ListRecords", "resumptionToken": token} if token else params
            root = self._fetch(req_params)
            self._check_error(root)
            list_records = root.find(f"{{{OAI_NS}}}ListRecords")
            if list_records is None:
                raise HarvestError("Response did not contain ListRecords.")
            for rec in list_records.findall(f"{{{OAI_NS}}}record"):
                header = rec.find(f"{{{OAI_NS}}}header")
                if header is not None and header.get("status") == "deleted":
                    continue
                dc = rec.find(f".//{{{DC_NS}}}title")
                if dc is None:
                    continue
                raw = {}
                for elem in rec.findall(f".//{{{DC_NS}}}*"):
                    tag = elem.tag.split("}")[-1]
                    raw.setdefault(f"dc:{tag}", []).append((elem.text or "").strip())
                flat = {k: (v[0] if len(v) == 1 else v) for k, v in raw.items()}
                identifier = header.findtext(f"{{{OAI_NS}}}identifier") if header is not None else ""
                records.append(from_dublin_core({**flat, "oai_identifier": identifier}))
                if len(records) >= self.max_records:
                    break
            token_el = list_records.find(f"{{{OAI_NS}}}resumptionToken")
            token = (token_el.text or "").strip() if token_el is not None and token_el.text else None
            if not token:
                break
        return records

    def identify(self) -> dict:
        root = self._fetch({"verb": "Identify"})
        self._check_error(root)
        node = root.find(f"{{{OAI_NS}}}Identify")
        if node is None:
            raise HarvestError("Response did not contain Identify.")
        return {el.tag.split("}")[-1]: el.text for el in node}
