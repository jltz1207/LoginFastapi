from langchain_core.documents import Document


def md_parser_from_bytes(md_bytes: bytes) -> list[Document]:
    # Markdown is plain text, so decode it directly. UnstructuredMarkdownLoader needed the
    # `unstructured` package (not a dependency) and a temp file that Windows cannot reopen
    # while it is still open. "utf-8-sig" also strips a BOM if the editor wrote one.
    return [Document(page_content=md_bytes.decode("utf-8-sig"))]
