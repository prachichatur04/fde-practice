"""Safe parsing of uploaded order files into a list of raw order dicts."""

import json
from decimal import Decimal
from xml.etree.ElementTree import ParseError as XmlSyntaxError

from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException

SUPPORTED_TYPES = {".json": "json", ".xml": "xml"}


class ParseError(ValueError):
    """Raised when a whole file cannot be accepted."""


def detect_file_type(filename: str | None) -> str | None:
    if not filename or "." not in filename:
        return None
    ext = "." + filename.rsplit(".", 1)[1].lower()
    return SUPPORTED_TYPES.get(ext)


def parse_json(content: bytes) -> list:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ParseError("File must be UTF-8 encoded")
    try:
        # parse_float=Decimal keeps prices exact (no binary float rounding).
        data = json.loads(text, parse_float=Decimal)
    except json.JSONDecodeError as e:
        raise ParseError(f"Invalid JSON: {e.msg} (line {e.lineno}, column {e.colno})")
    except RecursionError:
        raise ParseError("Invalid JSON: nesting too deep")

    if isinstance(data, dict):
        data = data["orders"] if "orders" in data else [data]
    if not isinstance(data, list):
        raise ParseError('JSON must be an order object, a list of orders, or {"orders": [...]}')
    return data


def parse_xml(content: bytes) -> list:
    try:
        # defusedxml blocks DTDs, entity expansion (billion laughs) and external entities (XXE).
        root = SafeET.fromstring(content, forbid_dtd=True, forbid_entities=True, forbid_external=True)
    except DefusedXmlException as e:
        raise ParseError(f"Unsafe XML rejected ({type(e).__name__}): DTDs and entities are not allowed")
    except XmlSyntaxError as e:
        raise ParseError(f"Invalid XML: {e}")

    if root.tag == "order":
        elements = [root]
    elif root.tag == "orders":
        elements = list(root)
    else:
        raise ParseError(f"XML root element must be <orders> or <order>, got <{root.tag}>")

    orders = []
    for el in elements:
        if el.tag != "order":
            raise ParseError(f"Unexpected element <{el.tag}> inside <orders>; expected <order>")
        record = {}
        for child in el:
            text = (child.text or "").strip()
            if text:  # empty elements count as missing
                record[child.tag] = text
        orders.append(record)
    return orders


def parse_orders(file_type: str, content: bytes) -> list:
    if file_type == "json":
        return parse_json(content)
    if file_type == "xml":
        return parse_xml(content)
    raise ParseError(f"Unsupported file type: {file_type}")
