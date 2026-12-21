"""Local text embeddings with multilingual-e5-small (ONNX on the CPU, MIT licence): document text never leaves
the laptop for indexing. Handles English and Telugu (and ~90 other languages) in one vector space."""
import logging
import os

import numpy as np

log = logging.getLogger(__name__)

REPO = "intfloat/multilingual-e5-small"
MODEL_FILE, TOKENIZER_FILE = "onnx/model.onnx", "tokenizer.json"  # about 470 MB + 17 MB, downloaded once
MAX_TOKENS = 512
BATCH = 16


def _download(filename: str, models_dir) -> str:
    """Local copy if present (no network at all), otherwise download it once."""
    from huggingface_hub import hf_hub_download

    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    try:
        return hf_hub_download(REPO, filename, cache_dir=str(models_dir), local_files_only=True)
    except Exception:
        log.info("Downloading %s/%s to %s", REPO, filename, models_dir)
        return hf_hub_download(REPO, filename, cache_dir=str(models_dir))


class Embedder:
    """Slow to construct (loads ~470 MB): do it off the UI thread. embed() is safe to call from several threads."""
    dim = 384

    def __init__(self, models_dir):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.tokenizer = Tokenizer.from_file(_download(TOKENIZER_FILE, models_dir))
        self.tokenizer.enable_truncation(MAX_TOKENS)
        self.tokenizer.enable_padding(pad_id=self.tokenizer.token_to_id("<pad>"), pad_token="<pad>")
        options = ort.SessionOptions()
        options.intra_op_num_threads = max(2, (os.cpu_count() or 4) // 2)  # leave cores for transcription
        self.session = ort.InferenceSession(_download(MODEL_FILE, models_dir), options,
                                            providers=["CPUExecutionProvider"])
        self._inputs = {i.name for i in self.session.get_inputs()}
        log.info("Embedding model ready: %s", REPO)

    def embed(self, texts: list[str], query: bool = False) -> np.ndarray:
        """Unit-length vectors, one row per text. e5 needs the query/passage prefix to work well."""
        prefix = "query: " if query else "passage: "
        rows = []
        for start in range(0, len(texts), BATCH):
            encoded = self.tokenizer.encode_batch([prefix + t for t in texts[start:start + BATCH]])
            ids = np.array([e.ids for e in encoded], np.int64)
            mask = np.array([e.attention_mask for e in encoded], np.int64)
            feeds = {"input_ids": ids, "attention_mask": mask}
            if "token_type_ids" in self._inputs:
                feeds["token_type_ids"] = np.zeros_like(ids)
            hidden = self.session.run(None, feeds)[0]  # (batch, tokens, 384)
            pooled = (hidden * mask[..., None]).sum(1) / mask.sum(1, keepdims=True)  # mean over real tokens
            rows.append(pooled / np.linalg.norm(pooled, axis=1, keepdims=True))
        return np.vstack(rows).astype(np.float32) if rows else np.zeros((0, self.dim), np.float32)
