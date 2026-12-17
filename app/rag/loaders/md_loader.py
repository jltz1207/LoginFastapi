from langchain_core.documents import Document


def md_parser_from_bytes(md_bytes: bytes) -> list[Document]:
    """The Markdown source as one Document; markup is kept, it carries the structure."""
    try:
        text = md_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"Markdown file is not valid UTF-8 (invalid byte at offset {exc.start})") from exc
    # The chunker splits on "\n\n", which never matches CRLF paragraphs.
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return [Document(page_content=text)]
