"""Load only the approved model tokenizer, without loading model weights."""

from transformers import AutoTokenizer


class E5TokenCounter:
    """Count model inputs using locally cached multilingual E5 tokenizer assets."""

    def __init__(
        self, model_id: str = "intfloat/multilingual-e5-small", *, revision: str | None = None
    ) -> None:
        self.model_id = model_id
        self.tokenizer = AutoTokenizer.from_pretrained(
            model_id, revision=revision, local_files_only=True, trust_remote_code=False
        )
        self.max_tokens = int(self.tokenizer.model_max_length)
        self.revision = self.tokenizer.init_kwargs.get("_commit_hash")

    def count(self, text: str) -> int:
        return len(self.tokenizer.encode(text, add_special_tokens=True, truncation=False))
