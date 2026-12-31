"""base_loader.load() with the real loaders: no fakes, so a missing parser dependency fails here."""

import pytest

from app.rag.loaders.base_loader import base_loader

MARKDOWN = "# 退款政策\n\n客戶可在 **30 天**內申請退款。\n\n- 第一點：保留收據\n- 第二點：填寫表格\n"


def test_md_returns_the_source_text_as_one_document():
    (doc,) = base_loader.load("md", MARKDOWN.encode("utf-8"))

    assert doc.page_content == MARKDOWN


def test_md_drops_the_utf8_bom():
    (doc,) = base_loader.load("md", MARKDOWN.encode("utf-8-sig"))

    assert doc.page_content == MARKDOWN


def test_md_normalizes_newlines():
    # The chunker splits on "\n\n", which never matches CRLF paragraphs.
    (doc,) = base_loader.load("md", MARKDOWN.replace("\n", "\r\n").encode("utf-8"))

    assert doc.page_content == MARKDOWN


@pytest.mark.parametrize("encoding", ["big5", "utf-16"])
def test_md_that_is_not_utf8_has_a_clear_error(encoding):
    with pytest.raises(ValueError, match="not valid UTF-8"):
        base_loader.load("md", MARKDOWN.encode(encoding))
