from macommander import messages as M


def _streamtyped(text: str) -> bytes:
    """Build a minimal streamtyped attributedBody blob the decoder understands:
    <prefix> NSString <5 filler bytes> <length byte> <utf-8 text>."""
    body = text.encode("utf-8")
    assert len(body) < 0x81, "use a short string for the single-byte length path"
    return b"\x84\x84" + b"NSString" + b"\x01\x95\x84\x01\x2b" + bytes([len(body)]) + body


def test_decode_attributed_body_roundtrip():
    assert M.decode_attributed_body(_streamtyped("hello world")) == "hello world"


def test_decode_attributed_body_empty():
    assert M.decode_attributed_body(b"") == ""
    assert M.decode_attributed_body(b"no marker here") == ""


def test_text_prefers_plain_text_column():
    assert M._text("plain", _streamtyped("blob")) == "plain"
    assert M._text(None, _streamtyped("blob")) == "blob"
    assert M._text("", None) == ""


def test_applescript_escaping():
    assert M._as_literal('say "hi"') == 'say \\"hi\\"'
    assert M._as_literal("back\\slash") == "back\\\\slash"
