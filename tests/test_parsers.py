import pytest

from app.parsers import ParseError, detect_file_type, parse_json, parse_xml

ORDER = '{"order_id": "PO-1", "supplier": "A", "product": "B", "quantity": 1, "unit_price": 2.5}'


@pytest.mark.parametrize(
    "filename,expected",
    [("a.json", "json"), ("A.XML", "xml"), ("a.txt", None), ("noext", None), ("", None), (None, None)],
)
def test_detect_file_type(filename, expected):
    assert detect_file_type(filename) == expected


@pytest.mark.parametrize("payload", [ORDER, f"[{ORDER}]", f'{{"orders": [{ORDER}]}}'])
def test_json_shapes_accepted(payload):
    orders = parse_json(payload.encode())
    assert len(orders) == 1 and orders[0]["order_id"] == "PO-1"


def test_json_keeps_decimal_precision():
    orders = parse_json(b'[{"unit_price": 0.1}]')
    assert str(orders[0]["unit_price"]) == "0.1"


@pytest.mark.parametrize("payload", [b"{not json", b'"just a string"', b'{"orders": 5}'])
def test_invalid_json_rejected(payload):
    with pytest.raises(ParseError):
        parse_json(payload)


def test_non_utf8_rejected():
    with pytest.raises(ParseError, match="UTF-8"):
        parse_json(b"\xff\xfe\x00bad")


def test_xml_parses_orders_and_skips_empty_elements():
    xml = b"""<orders><order><order_id>PO-1</order_id><supplier> A </supplier>
              <product/><quantity>2</quantity></order></orders>"""
    assert parse_xml(xml) == [{"order_id": "PO-1", "supplier": "A", "quantity": "2"}]


def test_xml_single_order_root():
    assert parse_xml(b"<order><order_id>X</order_id></order>") == [{"order_id": "X"}]


@pytest.mark.parametrize(
    "payload",
    [b"<orders><order></orders>", b"<invoices/>", b"<orders><item/></orders>"],
)
def test_invalid_xml_rejected(payload):
    with pytest.raises(ParseError):
        parse_xml(payload)


def test_xxe_rejected():
    xxe = b"""<?xml version="1.0"?>
<!DOCTYPE orders [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>
<orders><order><order_id>&xxe;</order_id></order></orders>"""
    with pytest.raises(ParseError, match="Unsafe XML"):
        parse_xml(xxe)


def test_billion_laughs_rejected():
    bomb = b"""<?xml version="1.0"?>
<!DOCTYPE lolz [
  <!ENTITY lol "lol">
  <!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">
  <!ENTITY lol3 "&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;">
]>
<orders><order><order_id>&lol3;</order_id></order></orders>"""
    with pytest.raises(ParseError, match="Unsafe XML"):
        parse_xml(bomb)
