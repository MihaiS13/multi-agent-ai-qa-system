"""Local-only MiniLM and BGE adapters. ML imports occur only at provider construction."""

from .models import EmbeddingConfig, EmbeddingError, EmbeddingProfile
from .provider import BatchProvider
from .snapshot import BGE_MODEL, BGE_REVISION, BGE_SNAPSHOT, MODEL, REVISION, SNAPSHOT, verify


class _LocalEncoder:
    profile = EmbeddingProfile(model_id=MODEL, revision=REVISION, dimensions=384, max_tokens=256)

    def __init__(self, bge: bool) -> None:
        directory = BGE_SNAPSHOT if bge else SNAPSHOT
        if bge:
            self.profile = EmbeddingProfile(
                model_id=BGE_MODEL,
                revision=BGE_REVISION,
                dimensions=768,
                max_tokens=512,
                preparation="heading-path-bge-query-v1",
            )
        verify(directory, bge=bge)
        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer(
            str(directory.resolve()),
            device="cpu",
            local_files_only=True,
            token=False,
            trust_remote_code=False,
            model_kwargs={"use_safetensors": True, "dtype": "float32"},
        )
        if (
            self.model.get_embedding_dimension() != self.profile.dimensions
            or self.model.max_seq_length != self.profile.max_tokens
            or self.model.device.type != "cpu"
        ):
            raise ValueError("profile_mismatch")

    def count(self, text: str) -> int:
        return len(
            self.model.tokenizer(text, add_special_tokens=True, truncation=False, verbose=False)[
                "input_ids"
            ]
        )

    def encode(self, texts: list[str]) -> list[list[float]]:
        # Check the adapter's real preprocessing against untruncated tokenizer IDs.
        expected = self.model.tokenizer(texts, truncation=False, padding=False)["input_ids"]
        features = self.model.preprocess(texts)
        actual = [
            ids[mask.bool()].tolist()
            for ids, mask in zip(features["input_ids"], features["attention_mask"], strict=True)
        ]
        if actual != expected:
            raise ValueError("token_mismatch")
        rows = self.model.encode(
            texts,
            batch_size=len(texts),
            device="cpu",
            precision="float32",
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        if str(rows.dtype) != "float32":
            raise ValueError("precision")
        return rows.tolist()


class SentenceTransformerProvider(BatchProvider):
    def __init__(self, config: EmbeddingConfig | None = None, *, bge: bool = False) -> None:
        try:
            backend = _LocalEncoder(bge)
        except ImportError:
            category = "missing_dependencies"
        except Exception:
            category = "model_unavailable"
        else:
            super().__init__(backend, config)
            return
        raise EmbeddingError(category)
