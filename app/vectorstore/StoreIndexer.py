from functools import lru_cache

from langchain_core.documents import Document
from langchain_core.vectorstores import VectorStoreRetriever
from app.vectorstore.collection_manager import Collection_manager
from app.vectorstore.events import notify_kb_changed

# A Chroma server rejects large requests: 3000 chunks of 3072 dimensions failed with "Payload too
# large", 2000 worked. client.get_max_batch_size() (5461) does not account for this.
ADD_BATCH_SIZE = 500

class StoreIndexer:
    def __init__(self, collection_manager: Collection_manager | None = None):
        self.collection_manager = collection_manager or Collection_manager()

    @staticmethod
    def scope_filter(tenant_id: str, user_id: str, knowledge_base_id: str) -> dict:
        # Single source of truth for the tenant boundary. Both the dense path
        # (get_dense_retriever) and the BM25 path (get_all_documents_in_kb) must go
        # through this; if they filtered differently, the sparse branch could surface
        # documents the dense branch is not allowed to see.
        return {"$and": [
            {"knowledge_base_id": knowledge_base_id},
            {"user_id": user_id},
            {"tenant_id": tenant_id},
        ]}

    def add_documents(
        self,
        docs: list[Document],
        tenant_id: str,
        user_id: str,
        metadata: dict | None = None,
        ids: list[str] | None = None,
    ):
        metadata = metadata or {}
        # Scope metadata wins over whatever the loader put on the chunk, so a loader key
        # can never overwrite tenant_id / user_id / knowledge_base_id / document_id.
        chunks = [Document(page_content = doc.page_content, metadata= doc.metadata | metadata) for doc in docs]
        try:
            user_collection = self.collection_manager.get_or_create_collection(user_id=user_id, tenant_id=tenant_id)
            # langchain_chroma upserts, so deterministic ids make a re-run overwrite
            # instead of adding a second copy of every chunk.
            for start in range(0, len(chunks), ADD_BATCH_SIZE):
                end = start + ADD_BATCH_SIZE
                user_collection.add_documents(chunks[start:end], ids=ids[start:end] if ids else None)
        finally:
            # Notify even if the write failed midway: Chroma may hold a partial write.
            # Runs on the writing thread, after the write, so a cache rebuilt on notify
            # can never miss it (see app/vectorstore/events.py).
            for knowledge_base_id in sorted({chunk.metadata.get("knowledge_base_id") for chunk in chunks} - {None}):
                notify_kb_changed(tenant_id, user_id, knowledge_base_id)

    def delete_document_chunks(self, tenant_id: str, user_id: str, knowledge_base_id: str, document_id: str) -> None:
        # Always scoped: even a wrong document_id cannot reach another tenant/user/kb.
        where = self.scope_filter(tenant_id, user_id, knowledge_base_id)
        where["$and"].append({"document_id": document_id})
        try:
            user_collection = self.collection_manager.get_or_create_collection(user_id=user_id, tenant_id=tenant_id)
            user_collection.delete(where=where)
        finally:
            notify_kb_changed(tenant_id, user_id, knowledge_base_id)

    def delete_knowledge_base_chunks(self, tenant_id: str, user_id: str, knowledge_base_id: str) -> None:
        # Every chunk of one knowledge base, still limited to its tenant and user.
        where = self.scope_filter(tenant_id, user_id, knowledge_base_id)
        try:
            user_collection = self.collection_manager.get_or_create_collection(user_id=user_id, tenant_id=tenant_id)
            user_collection.delete(where=where)
        finally:
            notify_kb_changed(tenant_id, user_id, knowledge_base_id)

    def get_dense_retriever(
        self,
        tenant_id: str,
        user_id: str,
        knowledge_base_id: str,
        *,
        top_k: int = 8,
        search_type: str = "similarity",
    ) -> VectorStoreRetriever:
        # No extra filter on purpose: the BM25 half of HybridRetriever caches one index
        # per scope and cannot apply it, so a dense-only filter would make the two halves
        # disagree. Add one only together with BM25 support.
        user_collection = self.collection_manager.get_or_create_collection(user_id=user_id, tenant_id=tenant_id)
        return user_collection.as_retriever(
            search_type=search_type,
            search_kwargs={"k": top_k, "filter": self.scope_filter(tenant_id, user_id, knowledge_base_id)},
        )

    def get_all_documents_in_kb(self, tenant_id: str, user_id: str, kb_id: str) -> list[Document]:
        user_collection = self.collection_manager.get_or_create_collection(user_id=user_id, tenant_id=tenant_id)
        raw = user_collection.get(
            where=self.scope_filter(tenant_id, user_id, kb_id),
            include=["documents", "metadatas"]
            )
        documents= [Document(page_content=doc, metadata=metadata) for doc, metadata in zip(raw["documents"], raw["metadatas"])]
        return documents

@lru_cache(maxsize=1)
def get_vector_store_indexer() -> StoreIndexer:
    return StoreIndexer()
