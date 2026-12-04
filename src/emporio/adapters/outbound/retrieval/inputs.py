"""E5 input preparation shared by counting and model inference."""


def prepare_e5(text: str, kind: str) -> str:
    if kind not in ("passage", "query"):
        raise ValueError("Unsupported E5 input kind")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Embedding input must contain text")
    clean = text.strip()
    if clean.startswith(("passage:", "query:")):
        raise ValueError("Embedding input must not include an E5 prefix")
    return f"{kind}: {clean}"
