import os
import chromadb
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHROMA_DIR = os.path.join(BASE_DIR, "chroma_db")

chroma_client = chromadb.PersistentClient(path=CHROMA_DIR)

collection = chroma_client.get_or_create_collection(
    name="boardroom_knowledge"
)


ROLE_CONTEXT = {
    "moderator": """
Focus on knowledge related to:
problem definition, target customers, problem-solution fit,
value proposition, differentiation, pitch clarity, and validation.
""",

    "investor": """
Focus on knowledge related to:
market opportunity, TAM/SAM/SOM, business models, revenue,
competition, customer acquisition, growth, and business risks.
""",

    "cto": """
Focus on knowledge related to:
technical feasibility, architecture, technology choices,
AI/ML systems, data, scalability, security, reliability,
and technical risks.
"""
}


def get_embedding(text):
    response = client.embeddings.create(
        model="text-embedding-3-small",
        input=text
    )

    return response.data[0].embedding


def retrieve_knowledge(query, agent_role=None, top_k=2):

    role_context = ROLE_CONTEXT.get(
        agent_role,
        ""
    )

    retrieval_query = (
        role_context
        + "\nCurrent Boardroom Context:\n"
        + query
    )

    query_embedding = get_embedding(
        retrieval_query
    )

    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=top_k
    )

    documents = results.get(
        "documents",
        [[]]
    )[0]

    metadatas = results.get(
        "metadatas",
        [[]]
    )[0]

    retrieved = []

    for document, metadata in zip(
        documents,
        metadatas
    ):
        retrieved.append({
            "content": document,
            "source": metadata.get(
                "source",
                "unknown"
            )
        })

    return retrieved


if __name__ == "__main__":

    role = input(
        "Enter agent role (moderator/investor/cto): "
    ).strip().lower()

    query = input(
        "Enter a test query: "
    )

    results = retrieve_knowledge(
        query,
        agent_role=role
    )

    print("\nRetrieved Knowledge:\n")

    for result in results:

        print(
            f"Source: {result['source']}"
        )

        print(
            result["content"]
        )

        print("-" * 60)