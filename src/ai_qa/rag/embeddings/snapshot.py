"""Explicit provisioning and verification of the reviewed MiniLM and BGE files."""

import argparse
from hashlib import file_digest
from pathlib import Path
from shutil import rmtree
from urllib.request import urlopen
from uuid import uuid4

MODEL = "sentence-transformers/all-MiniLM-L6-v2"
REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
SNAPSHOT = Path(".cache/embeddings") / REVISION
FILES = {
    "model.safetensors": "53aa51172d142c89d9012cce15ae4d6cc0ca6895895114379cacb4fab128d9db",
    "sentence_bert_config.json": "fc1993fde0a95c24ec6c022539d41cf6e2f7c9721e5415d6fb6897472a9cd4b7",
    "config.json": "953f9c0d463486b10a6871cc2fd59f223b2c70184f49815e7efbcab5d8908b41",
    "modules.json": "84e40c8e006c9b1d6c122e02cba9b02458120b5fb0c87b746c41e0207cf642cf",
    "config_sentence_transformers.json": (
        "061ca9d39661d6c6d6de5ba27f79a1cd5770ea247f8d46412a68a498dc5ac9f3"
    ),
    "special_tokens_map.json": "303df45a03609e4ead04bc3dc1536d0ab19b5358db685b6f3da123d05ec200e3",
    "tokenizer_config.json": "acb92769e8195aabd29b7b2137a9e6d6e25c476a4f15aa4355c233426c61576b",
    "1_Pooling/config.json": "4be450dde3b0273bb9787637cfbd28fe04a7ba6ab9d36ac48e92b11e350ffc23",
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
}


BGE_MODEL = "BAAI/bge-base-en-v1.5"
BGE_REVISION = "a5beb1e3e68b9ab74eb54cfd186867f64f240e1a"
BGE_SNAPSHOT = Path(".cache/embeddings") / BGE_REVISION
BGE_FILES = {
    "1_Pooling/config.json": "c9bef85e8bbf4b2eab4941b3fb62bd33f88686748b478f2e264d256472d9643b",
    "config.json": "bc00af31a4a31b74040d73370aa83b62da34c90b75eb77bfa7db039d90abd591",
    "config_sentence_transformers.json": (
        "940d5f50db195fa6e5e6a4f122c095f77880de259d74b14a65779ed48bdd7c56"
    ),
    "model.safetensors": "c7c1988aae201f80cf91a5dbbd5866409503b89dcaba877ca6dba7dd0a5167d7",
    "modules.json": "84e40c8e006c9b1d6c122e02cba9b02458120b5fb0c87b746c41e0207cf642cf",
    "sentence_bert_config.json": "84e39fda68ccbff05bfa723ae9c0e70e23e2ec373b76e0f8c6e71af72a693cbf",
    "special_tokens_map.json": "b6d346be366a7d1d48332dbc9fdf3bf8960b5d879522b7799ddba59e76237ee3",
    "tokenizer.json": "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
    "tokenizer_config.json": "9261e7d79b44c8195c1cada2b453e55b00aeb81e907a6664974b4d7776172ab3",
    "vocab.txt": "07eced375cec144d27c900241f3e339478dec958f92fddbc551f295c992038a3",
}


def verify(directory: Path, *, bge: bool = False) -> None:
    files = BGE_FILES if bge else FILES
    if {
        p.relative_to(directory).as_posix() for p in directory.rglob("*") if p.is_file()
    } != files.keys():
        raise ValueError("snapshot_files")
    for name, digest in files.items():
        with (directory / name).open("rb") as stream:
            actual = file_digest(stream, "sha256").hexdigest()
        if actual != digest:
            raise ValueError("snapshot_hash")


def provision(*, bge: bool = False) -> None:
    target, model, revision, files = (
        (BGE_SNAPSHOT, BGE_MODEL, BGE_REVISION, BGE_FILES)
        if bge
        else (SNAPSHOT, MODEL, REVISION, FILES)
    )
    if target.exists():
        verify(target, bge=bge)
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    stage = target.parent / uuid4().hex
    stage.mkdir()
    try:
        for name in files:
            path = stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with urlopen(
                f"https://huggingface.co/{model}/resolve/{revision}/{name}", timeout=90
            ) as response:
                path.write_bytes(response.read())
        verify(stage, bge=bge)
        stage.rename(target)
    finally:
        if stage.exists():
            rmtree(stage)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--download", action="store_true", required=True)
    parser.add_argument("--bge", action="store_true")
    args = parser.parse_args()
    try:
        provision(bge=args.bge)
    except Exception as exc:
        raise SystemExit(f"Provisioning failed ({type(exc).__name__})") from None
    print(f"Verified {BGE_MODEL if args.bge else MODEL} {BGE_REVISION if args.bge else REVISION}")
