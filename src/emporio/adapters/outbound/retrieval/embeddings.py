"""Local E5 embeddings with explicit initialization and output validation."""

import math
from collections.abc import Callable
from typing import Any

from huggingface_hub import snapshot_download

from emporio.adapters.outbound.retrieval.inputs import prepare_e5
from emporio.adapters.outbound.retrieval.tokenizer import E5TokenCounter

MODEL_ID = "intfloat/multilingual-e5-small"
DIMENSION = 384
NORM_TOLERANCE = 1e-4


class EmbeddingError(RuntimeError):
    """Model initialization or inference did not complete successfully."""


class LocalE5Embedder:
    """One model instance, loaded from an explicit local snapshot."""

    def __init__(
        self,
        model_id: str = MODEL_ID,
        *,
        revision: str,
        batch_size: int = 16,
        device: str = "cpu",
        model_factory: Callable[..., Any] | None = None,
        tokenizer_factory: Callable[..., Any] | None = None,
        snapshot_resolver: Callable[..., str] = snapshot_download,
    ) -> None:
        if model_id != MODEL_ID or not revision or device != "cpu" or batch_size < 1:
            raise ValueError("Invalid E5 model, revision, device or batch size")
        self.model_id = model_id
        self.requested_revision = revision
        self.batch_size = batch_size
        self.device = device
        try:
            snapshot = snapshot_resolver(
                repo_id=model_id,
                revision=revision,
                local_files_only=True,
                allow_patterns=["*.json", "*.safetensors", "*.model", "*.txt"],
            )
            if model_factory is None:
                from sentence_transformers import SentenceTransformer

                model_factory = SentenceTransformer
            self._model = model_factory(
                snapshot, device=device, local_files_only=True, trust_remote_code=False
            )
            self._tokenizer = (tokenizer_factory or E5TokenCounter)(snapshot)
            dimension = self._model.get_embedding_dimension()
            sequence_length = self._model.max_seq_length
            if dimension is None or sequence_length is None:
                raise ValueError("Model is missing dimension or sequence limit")
            self.dimension = int(dimension)
            self.max_sequence_length = min(int(sequence_length), self._tokenizer.max_tokens)
            if self.dimension != DIMENSION or self.max_sequence_length < 1:
                raise ValueError("Unexpected model dimension or sequence limit")
            self.resolved_revision = (
                revision if snapshot.replace("\\", "/").endswith(revision) else None
            )
        except Exception as error:
            raise EmbeddingError("Unable to initialize the local E5 embedding model") from error

    def _encode(self, values: list[str], kind: str) -> list[list[float]]:
        if not values:
            raise ValueError("At least one embedding input is required")
        prepared = [prepare_e5(value, kind) for value in values]
        if any(self._tokenizer.count(value) > self.max_sequence_length for value in prepared):
            raise ValueError("Embedding input exceeds model sequence length")
        try:
            raw = self._model.encode(
                prepared,
                batch_size=self.batch_size,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
            vectors = [[float(value) for value in row] for row in raw]
            if len(vectors) != len(prepared):
                raise ValueError("Incorrect vector count")
            for vector in vectors:
                if len(vector) != self.dimension or not all(math.isfinite(x) for x in vector):
                    raise ValueError("Invalid embedding vector")
                norm = math.sqrt(sum(x * x for x in vector))
                if not math.isclose(norm, 1.0, rel_tol=NORM_TOLERANCE, abs_tol=NORM_TOLERANCE):
                    raise ValueError("Embedding is not normalized")
            return vectors
        except Exception as error:
            raise EmbeddingError("Local E5 inference failed or produced invalid vectors") from error

    def embed_passages(self, passages: list[str]) -> list[list[float]]:
        return self._encode(passages, "passage")

    @property
    def token_counter(self) -> E5TokenCounter:
        """Expose only the adapter's token counter for compatible chunking."""
        return self._tokenizer

    def embed_query(self, query: str) -> list[float]:
        return self._encode([query], "query")[0]
