import glob
import hashlib
import os
import uuid
from typing import Any, Dict, Iterable, List, Optional, Sequence

import easyocr
import numpy as np
import torch
from pdf2image import convert_from_path
from pdf2image.exceptions import PDFInfoNotInstalledError
from sentence_transformers import SentenceTransformer
from supabase import Client, create_client


EMBEDDING_MODEL_NAME = "sentence-transformers/all-mpnet-base-v2"
CHUNKS_TABLE_NAME = "course_chunks"
MAX_SUPABASE_BATCH = 500


DEVICE = "cuda" if torch.cuda.is_available() else "cpu"


model = SentenceTransformer(EMBEDDING_MODEL_NAME, device=DEVICE)
reader = easyocr.Reader(["en"], gpu=torch.cuda.is_available())

_supabase_client: Optional[Client] = None


def split_text(text: str, chunk_size: int = 800, overlap: int = 150) -> List[str]:
    words = text.split()
    if not words:
        return []

    chunks: List[str] = []
    start = 0
    while start < len(words):
        end = min(len(words), start + chunk_size)
        chunk = " ".join(words[start:end]).strip()
        if chunk:
            chunks.append(chunk)
        if end == len(words):
            break
        start = max(0, end - overlap)
    return chunks


def extract_pdf(pdf_path: str) -> Iterable[str]:
    poppler_path = os.getenv("POPPLER_PATH")
    try:
        pages =convert_from_path(pdf_path, dpi=200, poppler_path=poppler_path)
    except PDFInfoNotInstalledError as exc:
        raise RuntimeError(
            "pdf2image/poppler is not installed ",
        ) from exc

    for page_index, page in enumerate(pages, start=1):
        page_array = np.array(page)
        segments = reader.readtext(page_array, detail=0, paragraph=True)
        joined = "\n".join(segment.strip() for segment in segments if segment and segment.strip())
        if joined:
            yield joined


def embed_texts(texts: Sequence[str]) -> np.ndarray:
    if not texts:
        return np.empty((0, 0), dtype=np.float32)

    batch_size = 32 if DEVICE == "cuda" else 8
    embeddings = model.encode(list(texts), batch_size=batch_size, convert_to_numpy=True, normalize_embeddings=True)
    return embeddings.astype(np.float32)


def get_supabase_client() -> Client:
    global _supabase_client

    if _supabase_client is not None:
        return _supabase_client

    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY") or os.getenv("SUPABASE_ANON_KEY")

    if not supabase_url or not supabase_key:
        raise RuntimeError(
            "SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY (or SUPABASE_ANON_KEY) must be set for embedding storage.",
        )

    _supabase_client = create_client(supabase_url, supabase_key)
    return _supabase_client


def is_file_indexed(filename: str) -> bool:
    client = get_supabase_client()
    try:
        response = client.table(CHUNKS_TABLE_NAME).select("chunk_id").eq("filename", filename).limit(1).execute()
        return bool(response.data)
    except Exception as e:
        raise RuntimeError(f"Supabase lookup failed for {filename}: {e}")


def delete_file_chunks(filename: str) -> None:
    client = get_supabase_client()
    try:
        client.table(CHUNKS_TABLE_NAME).delete().eq("filename", filename).execute()
    except Exception as e:
        raise RuntimeError(f"Failed to delete existing chunks for {filename}: {e}")


def add_chunks(filename: str, chunks: Sequence[str], metadata: Sequence[dict]) -> None:
    if not chunks:
        return

    embeddings = embed_texts(chunks)
    client = get_supabase_client()

    supabase_rows: List[Dict[str, Any]] = []
    for text, embedding, meta in zip(chunks, embeddings, metadata):
        chunk_key = f"{filename}|{meta.get('page')}|{meta.get('chunk')}"
        # Deterministic id prevents duplicating embeddings when the same chunk is processed again.
        chunk_id = str(uuid.uuid5(uuid.NAMESPACE_URL, chunk_key))

        supabase_rows.append(
            {
                "chunk_id": chunk_id,
                "filename": filename,
                "page": meta.get("page"),
                "chunk_index": meta.get("chunk"),
                "content": text,
                "metadata": meta,
                "embedding": embedding.tolist(),
                "checksum": hashlib.sha1(text.encode("utf-8")).hexdigest(),
            },
        )

    for start in range(0, len(supabase_rows), MAX_SUPABASE_BATCH):
        batch = supabase_rows[start : start + MAX_SUPABASE_BATCH]
        try:
            client.table(CHUNKS_TABLE_NAME).upsert(batch, on_conflict="chunk_id").execute()
        except Exception as e:
            raise RuntimeError(f"Failed to write embeddings batch to Supabase: {e}")


def process_pdf(pdf_path: str) -> None:
    chunk_texts: List[str] = []
    chunk_meta: List[dict] = []
    filename = os.path.basename(pdf_path)

    for page_number, text in enumerate(extract_pdf(pdf_path), start=1):
        for chunk_number, chunk in enumerate(split_text(text), start=1):
            chunk_texts.append(chunk)
            chunk_meta.append(
                {
                    "filename": filename,
                    "page": page_number,
                    "chunk": chunk_number,
                    "source_path": os.path.abspath(pdf_path),
                },
            )

    add_chunks(filename, chunk_texts, chunk_meta)


def process_all(folder_path: str, refresh: bool = False) -> None:
    pdfs = glob.glob(os.path.join(folder_path, "*.pdf"))
    for pdf_path in pdfs:
        filename = os.path.basename(pdf_path)

        try:
            already_indexed = is_file_indexed(filename)

            if refresh and already_indexed:
                delete_file_chunks(filename)
                already_indexed = False

            if already_indexed:
                print(f"Skipping {filename}, already indexed in Supabase.")
                continue

            print(f"Indexing {filename} into Supabase...")
            process_pdf(pdf_path)
        except Exception as exc:
            print(f"Failed to process {filename}: {exc}")
            raise

#similarity search
def search_similar(query: str, top_k: int = 3) -> List[dict]:
    client = get_supabase_client()
    query_vector = embed_texts([query])[0].tolist()

    # match_course_chunks is a Postgres function that performs vector similarity search via pgvector.
    try:
        response = client.rpc(
            "match_course_chunks",
            {
                "query_embedding": query_vector,
                "match_count": top_k,
            },
        ).execute()
    except Exception as e:
        raise RuntimeError(f"Supabase similarity search failed: {e}")

    rows = response.data or []
    if not rows:
        print(f"No matching chunks returned for query: {query}")
    results: List[dict] = []

    for row in rows:
        metadata = row.get("metadata") or {
            "filename": row.get("filename"),
            "page": row.get("page"),
            "chunk": row.get("chunk_index"),
        }
        results.append(
            {
                "document": row.get("content", ""),
                "metadata": metadata,
                "score": float(row.get("similarity", 0.0)),
            },
        )

    return results
