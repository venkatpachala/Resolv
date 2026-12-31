"""Allowlisted immutable artifact discovery, verification and Hub download."""
import hashlib
import json
import os
import re
import shutil
from pathlib import Path, PurePosixPath

BASE_MODEL = "Qwen/Qwen2.5-1.5B-Instruct"
BASE_REVISION = "989aa7980e4cf806f80c7fef2b1adb7bc71aa306"


def home():
    return Path(os.environ.get("RESOLV_EDGE_HOME", "artifacts/resolv-edge")).expanduser().resolve()


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_manifest(path):
    obj = json.loads(Path(path).read_text())
    if obj.get("schema_version") != 1 or not obj.get("files"):
        raise ValueError("Unsupported or empty release manifest")
    names = set()
    for entry in obj["files"]:
        value = entry["path"]
        name = PurePosixPath(value)
        if name.is_absolute() or ".." in name.parts or "\\" in value or not name.parts or value in names:
            raise ValueError("Unsafe or duplicate artifact path")
        if not re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]):
            raise ValueError("Invalid SHA-256")
        if not isinstance(entry["bytes"], int) or isinstance(entry["bytes"], bool) or entry["bytes"] < 0:
            raise ValueError("Invalid artifact size")
        names.add(value)
    return obj


def selected_files(manifest, component="all"):
    if component not in ("all", "adapter", "gguf"):
        raise ValueError("Unknown artifact component")
    return [f for f in manifest["files"] if component == "all" or (f["path"].endswith(".gguf") == (component == "gguf"))]


def verify(directory, manifest, component="all"):
    root = Path(directory).resolve()
    checked = []
    for entry in selected_files(manifest, component):
        path = root / entry["path"]
        if not path.resolve().is_relative_to(root):
            raise ValueError("Artifact escapes destination")
        if not path.is_file() or path.stat().st_size != entry["bytes"] or sha256(path) != entry["sha256"]:
            raise ValueError(f"Missing or mismatched artifact: {entry['path']}")
        checked.append(entry["path"])
    return checked


def download(kind, output, manifest_path, repo_id=None, revision=None, component="all", offline=False):
    manifest = load_manifest(manifest_path)
    if manifest["kind"] != kind:
        raise ValueError("Manifest kind mismatch")
    registry = json.loads((Path(__file__).parent / "release/registry.json").read_text())
    published = registry.get(kind, {})
    repo_id = repo_id or published.get("repo_id")
    revision = revision or published.get("revision")
    if not repo_id or not revision:
        raise ValueError("No verified Hub release configured. Use a qualified local bundle, or supply --repo and an immutable --revision after access is granted. See docs/reproduction.md.")
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo_id) or not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Require owner/repository and a full immutable 40-character Hub commit")
    from huggingface_hub import hf_hub_download
    root = Path(output).resolve()
    root.mkdir(parents=True, exist_ok=True)
    for entry in selected_files(manifest, component):
        dest = root / entry["path"]
        if not dest.resolve().is_relative_to(root):
            raise ValueError("Artifact path escapes output")
        if dest.exists():
            if dest.stat().st_size == entry["bytes"] and sha256(dest) == entry["sha256"]:
                continue
            raise FileExistsError(f"Refusing to overwrite different local file: {entry['path']}")
        cached = Path(hf_hub_download(repo_id=repo_id, repo_type="dataset" if kind == "dataset" else "model", filename=entry["path"], revision=revision, local_files_only=offline))
        if cached.stat().st_size != entry["bytes"] or sha256(cached) != entry["sha256"]:
            raise ValueError("Downloaded content does not match trusted release manifest")
        dest.parent.mkdir(parents=True, exist_ok=True)
        temporary = dest.with_name(dest.name + ".partial")
        created = False
        try:
            with temporary.open("xb") as target, cached.open("rb") as source:
                created = True
                shutil.copyfileobj(source, target)
            if sha256(temporary) != entry["sha256"]:
                raise ValueError("Local copy checksum mismatch")
            # Never replace an existing destination, including a concurrent writer.
            os.link(temporary, dest)
        finally:
            if created:
                temporary.unlink(missing_ok=True)
    local_manifest = root / "manifest.json"
    trusted_bytes = Path(manifest_path).read_bytes()
    if local_manifest.exists():
        if local_manifest.read_bytes() != trusted_bytes:
            raise FileExistsError("Refusing to overwrite a different local manifest")
    else:
        with local_manifest.open("xb") as stream:
            stream.write(trusted_bytes)
    return verify(root, manifest, component)
