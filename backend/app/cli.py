import argparse

from .config import Settings
from .models import ModelUnavailable, Ollama
from .runtime import Runtime
from .sources import build_embeddings, has_vectors, retrieve_legal, seed_sources


def main():
    parser = argparse.ArgumentParser(description="Manage the curated, public Legal Lite corpus.")
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("embed-sources", help="Embed the official source overviews with Ollama and store them in pgvector.")
    diagnose = commands.add_parser("retrieve", help="Test retrieval with a public synthetic query (prints IDs and scores only).")
    diagnose.add_argument("query")
    diagnose.add_argument("--jurisdiction", default="IN")
    diagnose.add_argument("--document-type", default="rental_agreement")
    args = parser.parse_args()
    settings = Settings()
    runtime = Runtime(settings)
    model = Ollama(settings)
    try:
        with runtime.db.begin() as db:
            seed_sources(db)
            if args.action == "embed-sources":
                print(f"Embedded {build_embeddings(db, model)} provisions using {model.embedding_name}.")
            else:
                vector = model.embed([args.query])[0] if has_vectors(db, model.embedding_name, args.jurisdiction, args.document_type) else None
                for hit in retrieve_legal(db, args.query, jurisdiction=args.jurisdiction, document_type=args.document_type,
                                          vector=vector, embedding_model=model.embedding_name):
                    print(f"{hit.source.source_id} {hit.method} {hit.score:.3f}")
    except ModelUnavailable:
        parser.exit(1, "Ollama embeddings unavailable. Start the private Ollama service and pull the configured model.\n")
    except ValueError:
        parser.exit(1, "Run migrations and configure the PostgreSQL/pgvector database before embedding.\n")
    finally:
        runtime.engine.dispose()


if __name__ == "__main__":
    main()
