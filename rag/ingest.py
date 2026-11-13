import os
import chromadb
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KNOWLEDGE_DIR = os.path.join(BASE_DIR, "knowledge_base")
CHROMA_DIR = os.path.join(BASE_DIR, "chroma_db")

chroma_client = chromadb.PersistentClient(path=CHROMA_DIR)

collection = chroma_client.get_or_create_collection(
    name="boardroom_knowledge"
)


def get_embedding(text):
    response = client.embeddings.create(
        model="text-embedding-3-small",
        input=text
    )

    return response.data[0].embedding


def load_documents():
    documents = []
    metadatas = []
    ids = []

    for root, _, files in os.walk(KNOWLEDGE_DIR):
        for filename in files:

            if not filename.endswith(".txt"):
                continue

            file_path = os.path.join(root, filename)

            with open(file_path, "r", encoding="utf-8") as file:
                content = file.read().strip()

            if not content:
                continue

            relative_path = os.path.relpath(file_path, KNOWLEDGE_DIR)

            documents.append(content)

            metadatas.append({
                "source": relative_path
            })

            ids.append(relative_path.replace("\\", "/"))

    return documents, metadatas, ids


def ingest_documents():
    documents, metadatas, ids = load_documents()

    if not documents:
        print("No knowledge documents found.")
        return

    embeddings = []

    for document in documents:
        print(f"Creating embedding for: {document[:60]}...")
        embeddings.append(get_embedding(document))

    collection.upsert(
        ids=ids,
        documents=documents,
        embeddings=embeddings,
        metadatas=metadatas
    )

    print(f"\nSuccessfully ingested {len(documents)} documents.")


if __name__ == "__main__":
    ingest_documents()