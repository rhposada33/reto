"""Explicitly download only the approved E5 model assets."""

from huggingface_hub import snapshot_download

from emporio.adapters.outbound.retrieval.embeddings import MODEL_ID
from emporio.bootstrap import load_settings


def main() -> None:
    settings = load_settings()
    if settings.embedding_model != MODEL_ID:
        raise ValueError("Only the approved E5 model may be downloaded")
    path = snapshot_download(
        MODEL_ID,
        revision=settings.embedding_model_revision,
        allow_patterns=["*.json", "*.safetensors", "*.model", "*.txt"],
    )
    print(f"Model snapshot downloaded to {path}")


if __name__ == "__main__":
    main()
