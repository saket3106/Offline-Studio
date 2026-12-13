"""Find the GGUF models Ollama and LM Studio already keep on this PC, so they can be used in place.

Owner 2026-12-14: "Allow linking/reading existing local Ollama and LM Studio GGUF folders on disk without copying
gigabytes of weights." Nothing here writes, links, moves or deletes anything in their folders: it reads Ollama's small
manifest files and lists file names and sizes. Adding a found model stores a reference to the file where it is (the
Model Manager registry, `ModelLibrary.import_file`); the weights stay owned by the other app.

Ollama keeps each model as a manifest (manifests/<registry>/<namespace>/<model>/<tag>, JSON) whose "model" layer names
a blob (blobs/sha256-<hex>): a GGUF file without the extension. LM Studio keeps ordinary .gguf files under
~/.lmstudio/models/<publisher>/<model>/ (older versions: ~/.cache/lm-studio/models)."""
from __future__ import annotations

import json
import os
from pathlib import Path

MODEL_LAYER = "application/vnd.ollama.image.model"
PROJECTOR_LAYER = "application/vnd.ollama.image.projector"
MAX_MANIFESTS = 2000
MAX_FILES = 4000


def _home():
    return Path(os.environ.get("USERPROFILE") or os.path.expanduser("~"))


def ollama_root(env=None, home=None):
    env = os.environ if env is None else env
    configured = str(env.get("OLLAMA_MODELS") or "").strip()
    return Path(configured) if configured else (home or _home()) / ".ollama" / "models"


def lmstudio_roots(home=None):
    home = home or _home()
    roots = [home / ".lmstudio" / "models", home / ".cache" / "lm-studio" / "models"]
    try:  # a moved models folder is named in LM Studio's own settings
        settings = json.loads((home / ".lmstudio" / "settings.json").read_text(encoding="utf-8"))
        folder = settings.get("downloadsFolder") if isinstance(settings, dict) else None
        if isinstance(folder, str) and folder.strip():
            roots.insert(0, Path(folder.strip()))
    except (OSError, ValueError):
        pass
    unique = []
    for root in roots:
        if all(os.path.normcase(str(root)) != os.path.normcase(str(u)) for u in unique):
            unique.append(root)
    return unique


PICTURE_ARCHITECTURES = {"flux", "sd", "sd1", "sd2", "sdxl", "sd3", "wan", "qwen_image", "lumina", "chroma", "hidream",
                         "clip", "t5", "t5encoder", "umt5", "vae"}


def architecture(path):
    """general.architecture from the GGUF header, reading only the first few keys (about 1 ms); '' if unknown."""
    import struct
    try:
        with open(path, "rb") as stream:
            if stream.read(4) != b"GGUF":
                return ""
            version = struct.unpack("<I", stream.read(4))[0]
            if version < 2:
                return ""
            _tensors, count = struct.unpack("<QQ", stream.read(16))
            sizes = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}
            for _ in range(min(count, 16)):
                key = stream.read(struct.unpack("<Q", stream.read(8))[0]).decode("utf-8", "replace")
                kind = struct.unpack("<I", stream.read(4))[0]
                if kind == 8:
                    value = stream.read(struct.unpack("<Q", stream.read(8))[0])
                    if key == "general.architecture":
                        return value.decode("utf-8", "replace")[:40]
                elif kind in sizes:
                    stream.read(sizes[kind])
                else:
                    return ""  # an array before the architecture: stop rather than parse it
    except (OSError, struct.error, ValueError):
        return ""
    return ""


def _is_gguf(path):
    try:
        with open(path, "rb") as stream:
            return stream.read(4) == b"GGUF"
    except OSError:
        return False


def _ollama_name(parts):
    """('registry.ollama.ai', 'library', 'llama3.2', '3b') -> 'llama3.2:3b'; other registries keep their path."""
    registry, *middle, tag = parts
    if registry == "registry.ollama.ai" and middle[:1] == ["library"]:
        middle = middle[1:]
    elif registry != "registry.ollama.ai":
        middle = [registry, *middle]
    return "/".join(middle) + (":" + tag if tag else "")


def scan_ollama(root=None):
    root = Path(root) if root else ollama_root()
    manifests, blobs, found = root / "manifests", root / "blobs", []
    if not manifests.is_dir():
        return found
    seen = 0
    for folder, _dirs, files in os.walk(manifests):
        for name in files:
            seen += 1
            if seen > MAX_MANIFESTS:
                return found
            path = Path(folder) / name
            try:
                if path.stat().st_size > 256 * 1024:
                    continue
                manifest = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            layers = manifest.get("layers") if isinstance(manifest, dict) else None
            if not isinstance(layers, list):
                continue

            def blob(media):
                layer = next((l for l in layers if isinstance(l, dict) and l.get("mediaType") == media), None)
                digest = str((layer or {}).get("digest") or "")
                if not digest.startswith("sha256:"):
                    return None, 0
                file = blobs / digest.replace(":", "-", 1)
                return (file, int(layer.get("size") or 0)) if file.is_file() else (None, 0)

            weights, size = blob(MODEL_LAYER)
            if weights is None or not _is_gguf(weights):
                continue
            projector, _ = blob(PROJECTOR_LAYER)
            parts = path.relative_to(manifests).parts
            found.append({"source": "Ollama", "name": _ollama_name(list(parts)) if len(parts) >= 2 else name,
                          "path": str(weights), "sizeBytes": size or weights.stat().st_size,
                          "projector": str(projector) if projector and _is_gguf(projector) else ""})
    return found


def scan_lmstudio(roots=None):
    found, seen = [], 0
    for root in (roots if roots is not None else lmstudio_roots()):
        root = Path(root)
        if not root.is_dir():
            continue
        for folder, dirs, files in os.walk(root):
            depth = len(Path(folder).relative_to(root).parts)
            if depth >= 3:
                dirs[:] = []
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            ggufs = [f for f in files if f.lower().endswith(".gguf")]
            projector = next((f for f in ggufs if "mmproj" in f.lower()), "")
            for name in ggufs:
                seen += 1
                if seen > MAX_FILES:
                    return found
                if "mmproj" in name.lower():
                    continue
                path = Path(folder) / name
                if not _is_gguf(path):
                    continue
                rel = path.relative_to(root).parts
                found.append({"source": "LM Studio", "name": "/".join(rel[:-1] + (Path(name).stem,)) if len(rel) > 1 else Path(name).stem,
                              "path": str(path), "sizeBytes": path.stat().st_size,
                              "projector": str(Path(folder) / projector) if projector else ""})
    return found


def scan(added_paths=(), *, ollama=None, lmstudio=None):
    """Every model the two apps keep, largest first, marked when it is already in the Model Manager."""
    added = {os.path.normcase(str(p)) for p in added_paths if p}
    rows = scan_ollama(ollama) + scan_lmstudio(lmstudio)
    unique, paths = [], set()
    for row in rows:
        key = os.path.normcase(row["path"])
        if key in paths:
            continue
        paths.add(key)
        arch = architecture(row["path"])
        unique.append({**row, "added": key in added, "architecture": arch,
                       "kind": "picture" if arch.lower() in PICTURE_ARCHITECTURES else "chat"})
    unique.sort(key=lambda r: (r["source"], -r["sizeBytes"]))
    return {"models": unique, "ollamaFolder": str(ollama or ollama_root()),
            "lmstudioFolders": [str(r) for r in (lmstudio if lmstudio is not None else lmstudio_roots())]}
