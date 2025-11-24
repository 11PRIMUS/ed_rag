import os
import re
from typing import List

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv
from openai import OpenAI

from embedd import process_all, search_similar

load_dotenv()
app = FastAPI(title="nova ai")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

Modules_folder = "./transcript"

class AskRequest(BaseModel):
    query: str

@app.on_event("startup")
def startup_event():
    print("processing course modules for retrieval...")
    refresh = os.getenv("FORCE_REINDEX", "false").lower() in {"1", "true", "yes"}
    process_all(Modules_folder, refresh=refresh)
    print("Processing complete.")


nebius_api_key = os.getenv("NEBIUS_API_KEY")
if not nebius_api_key:
    raise RuntimeError("NEBIUS_API_KEY is not set.")

client = OpenAI(api_key=nebius_api_key, base_url="https://api.tokenfactory.nebius.com/v1")


@app.post("/ask")
async def ask(request: AskRequest):
    try:
        results = search_similar(request.query, top_k=3)
        if not results:
            return {"answer": "I could not find relevant material to answer that.", "sources": []}

        documents = [item["document"] for item in results]
        metadatas = [item["metadata"] for item in results]

        context_snippets: List[str] = []
        for document, meta in zip(documents, metadatas):
            sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", document) if s.strip()]
            excerpt = " ".join(sentences[:4]) if sentences else document.strip()
            label = meta.get("filename") or "course material"
            page = meta.get("page")
            header = f"Source: {label}"
            if page is not None:
                header = f"{header} (page {page})"
            context_snippets.append(f"{header}\n{excerpt}")

        context = "\n\n".join(context_snippets)

        messages = [
            {
                "role": "system",
                "content": (
                    "You are Nova, an expert educational assistant. Answer using the supplied course excerpts. "
                    "Keep responses concise, well structured, and cite sources when possible. If information is "
                    "insufficient, acknowledge that honestly."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Course:\n{context}\n\nQuestion: {request.query}\n"
                    "Respond as a helpful tutor."
                ),
            },
        ]

        llm_response = client.chat.completions.create(
            model="meta-llama/Meta-Llama-3.1-8B-Instruct-fast",
            messages=messages,
            temperature=0.2,
        )

        answer = llm_response.choices[0].message.content.strip()
        return {"answer": answer, "sources": metadatas}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
