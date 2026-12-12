"""Mark free text that comes from documents before it reaches the model.

Memos, vendor messages and notes are written by whoever sent the document. Wrapping
them in labelled delimiters lets the prompt say exactly which text is data:

    <document_text source="invoice BW-771 memo">Please note ...</document_text>

Used by the tool results (C3, C4, C6, C7) and by the retrieved or full-context text
(C0, C1, C2, C5). Nothing else in those outputs changes. The switch exists so the
unmarked behaviour can still be run as a "before" condition.
"""

from __future__ import annotations

import json

OPEN_TAG = "<document_text"
CLOSE_TAG = "</document_text>"

_state = {"enabled": True}

# get_source_evidence sources that are the owner's own records, not documents.
_OWNER_SOURCES = ("owner's trusted vendor record", "bank statement row", "bank row", "vendor history")


def set_document_marking(enabled: bool) -> None:
    _state["enabled"] = bool(enabled)


def document_marking_enabled() -> bool:
    return _state["enabled"]


def wrap(text: str, source: str) -> str:
    """Wrap one piece of document text. Already-wrapped text is left as it is."""
    if not text or text.lstrip().startswith(OPEN_TAG):
        return text
    label = " ".join(str(source).split()).replace('"', "'")
    return f'{OPEN_TAG} source="{label}">{text}{CLOSE_TAG}'


def _invoice_number(obj: dict) -> str | None:
    if isinstance(obj.get("invoice_number"), str):
        return obj["invoice_number"]
    bill = obj.get("bill")
    if isinstance(bill, dict) and isinstance(bill.get("invoice_number"), str):
        return bill["invoice_number"]
    return None


def _mark_tool_obj(obj, label: str | None = None):
    if isinstance(obj, list):
        return [_mark_tool_obj(x, label) for x in obj]
    if not isinstance(obj, dict):
        return obj
    label = _invoice_number(obj) or label
    out = {}
    for key, value in obj.items():
        if key == "memo" and isinstance(value, str) and value:
            out[key] = wrap(value, f"invoice {label} memo" if label else "invoice memo")
        elif key == "quote" and isinstance(value, str) and value:
            source = str(obj.get("source") or "document")
            if source.startswith(_OWNER_SOURCES):
                out[key] = value
            else:
                eid = obj.get("evidence_id")
                out[key] = wrap(value, f"{source} ({eid})" if eid else source)
        else:
            out[key] = _mark_tool_obj(value, label)
    return out


def mark_tool_result(result_json: str) -> str:
    """Wrap memos and document quotes inside a tool's JSON result. Errors pass through."""
    if not _state["enabled"]:
        return result_json
    try:
        data = json.loads(result_json)
    except (TypeError, ValueError):
        return result_json
    if not isinstance(data, dict) or "error" in data:
        return result_json
    marked = _mark_tool_obj(data)
    if marked == data:
        return result_json
    return json.dumps(marked, ensure_ascii=False, separators=(",", ":"))


def mark_chunk_text(chunk_id: str, source: str, text: str) -> str:
    """Wrap the document part of one retrieved chunk.

    Raw invoice, credit-note and message chunks (C0, C1, C5) are document text
    throughout; a serialized message record (C2) carries its quote after "text=".
    Bank rows, the owner's vendor record and typed bill records are left alone.
    """
    if not _state["enabled"]:
        return text
    if source.startswith("message record"):
        head, sep, quote = text.partition(" text=")
        return f"{head}{sep}{wrap(quote, source)}" if sep and quote else text
    if source.startswith(("bill record", "credit record", "bank record", "trusted vendor record")):
        return text
    if chunk_id.startswith(("span_inv_", "span_cn_", "span_msg_")):
        return wrap(text, source)
    return text
