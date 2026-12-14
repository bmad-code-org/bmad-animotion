#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml>=6.0.2,<7"]
# ///
"""
Preflight doctor, hardware auto-optimizer, modular pack installer, and provider configurator
for `bmad-animotion`.

Maintains a portable user-local config at `~/.local/share/bmad-animotion/config.json` (never
committed to project git repos) and reports Annie's living tool notes path at
`~/.local/share/bmad-animotion/tool-notes.md`.

Normal runs work strictly offline (zero network or localhost HTTP calls). Opt-in
`--probe-local-endpoints` (or `--configure`) checks localhost ComfyUI/Automatic1111 APIs over
`urllib.request` with a 0.5s timeout, `--check-updates` queries npm/PyPI over `urllib.request`
with a 4s timeout and degrades gracefully offline, and `--install` downloads user-confirmed
local weights.

Usage:
  uv run "{skill-root}/scripts/doctor.py"
  uv run "{skill-root}/scripts/doctor.py" --json --check-updates
  uv run "{skill-root}/scripts/doctor.py" --install --pack core,cleanplate
  uv run "{skill-root}/scripts/doctor.py" --configure --image-provider host-agent --voice-provider local-kokoro --music-provider byo-audio --sfx-provider local-ai
"""
from __future__ import annotations

import argparse
import concurrent.futures
import datetime
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from typing import Any

sys.dont_write_bytecode = True

_SCRIPTS_DIR = str(pathlib.Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import frontmatter  # noqa: E402
from _env import (  # noqa: E402
    DEFAULT_PREFERENCES,
    REQUIRED_PREFERENCE_KEYS,
    SKILL_ROOT,
    ConfigError,
    detect_hardware_profile,
    get_preferences,
    load_config,
    parse_resolution,
    parse_target_lufs,
    resolve_config_path,
    resolve_hf_cache,
    resolve_tool_notes_path,
    resolve_tools_root,
    resolve_venv_python,
    save_config,
)

CORE_PACKAGES = [
    "torch",
    "transformers",
    "safetensors",
    "cv2",
    "PIL",
    "numpy",
    "scipy",
    "soundfile",
    "huggingface_hub",
]
TORCH_PIP_PACKAGES = ["torch", "torchvision"]
CORE_PIP_PACKAGES = [
    "transformers",
    "safetensors",
    "opencv-python-headless",
    "pillow",
    "numpy",
    "scipy",
    "soundfile",
    "huggingface-hub",
    "timm",
    "einops",
    "kornia",
]

PACK_SPECS = {
    "core": {
        "desc": "Required 2D matting (MIT BiRefNet), 2.5D depth (Depth-Anything-V2-Base), and local audio timing",
        "size_hint": "~1.4 GB",
        "min_ram_gb": 8,
    },
    "cleanplate": {
        "desc": "Local LaMa AI texture-synthesizing clean-plater (Apache 2.0) for erasing baked flames, reels, or moving props",
        "size_hint": "~220 MB",
        "min_ram_gb": 8,
    },
    "lighting": {
        "desc": "Local diffusion normal-map estimator (Marigold-Normals, Apache 2.0) & diffusers stack for dynamic 2D relighting",
        "size_hint": "~3.5 GB",
        "min_ram_gb": 24,
    },
    "audio-fx": {
        "desc": "Local AI foley & ambient SFX pipeline (AudioLDM2, CC-BY-NC-SA-4.0 / diffusers)",
        "size_hint": "~2.8 GB",
        "min_ram_gb": 16,
    },
}

LAMA_URL = "https://github.com/enesmsahin/simple-lama-inpainting/releases/download/v0.1.0/big-lama.pt"

TRACKED_PYPI_PACKAGES = [
    ("transformers", "transformers"),
    ("diffusers", "diffusers"),
    ("huggingface_hub", "huggingface-hub"),
    ("torch", "torch"),
    ("PIL", "pillow"),
]

_SEMVER_RE = re.compile(r"(?<![\d.])v?(\d+\.\d+(?:\.\d+)?)\b")


def extract_version(raw: str) -> str | None:
    m = _SEMVER_RE.search(raw or "")
    return m.group(1) if m else None


def _version_tuple(ver: str) -> tuple[int, ...]:
    nums = [int(p) for p in re.findall(r"\d+", ver)]
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums[:3])


def is_newer_version(installed: str | None, latest: str | None) -> bool:
    if not installed or not latest:
        return False
    return _version_tuple(latest) > _version_tuple(installed)


def _fetch_json(url: str, timeout: float = 4.0) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": "bmad-animotion-doctor/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def detect_local_image_endpoints(timeout: float = 0.5) -> list[dict[str, str]]:
    """Probe common localhost image-generator APIs (ComfyUI, Automatic1111/Forge) without external network access."""
    candidates = [
        ("local-comfyui", "http://127.0.0.1:8188", "http://127.0.0.1:8188/system_stats", "ComfyUI"),
        ("local-cli", "http://127.0.0.1:7860", "http://127.0.0.1:7860/sdapi/v1/sd-models", "Automatic1111 / Forge"),
    ]
    found: list[dict[str, str]] = []
    for provider, endpoint, probe_url, label in candidates:
        try:
            _fetch_json(probe_url, timeout=timeout)
            found.append({"provider": provider, "endpoint": endpoint, "label": label})
        except (OSError, urllib.error.URLError, json.JSONDecodeError, ValueError):
            continue
    return found


def check_tool_updates(
    installed_versions: dict[str, str],
    venv_py: pathlib.Path,
    timeout: float = 4.0,
) -> tuple[list[dict[str, str]], dict[str, str]]:
    """Query npm/PyPI for newer releases of tracked local tools (offline-safe, bounded timeout)."""
    targets: list[tuple[str, str, str, str, str, str]] = []
    if installed_versions.get("hyperframes"):
        targets.append(
            (
                "hyperframes",
                "npm",
                installed_versions["hyperframes"],
                "https://registry.npmjs.org/hyperframes/latest",
                "npm i -D hyperframes@latest",
                "https://www.npmjs.com/package/hyperframes?activeTab=versions",
            )
        )
    for _, pypi_name in TRACKED_PYPI_PACKAGES:
        if installed_versions.get(pypi_name):
            targets.append(
                (
                    pypi_name,
                    "pypi",
                    installed_versions[pypi_name],
                    f"https://pypi.org/pypi/{pypi_name}/json",
                    f'uv pip install --python "{venv_py}" --upgrade {pypi_name}',
                    f"https://pypi.org/project/{pypi_name}/#history",
                )
            )

    updates: list[dict[str, str]] = []
    errors: dict[str, str] = {}

    def _probe(item: tuple[str, str, str, str, str, str]) -> tuple[dict[str, str] | None, tuple[str, str] | None]:
        tool, eco, cur, url, upgrade_hint, release_url = item
        try:
            data = _fetch_json(url, timeout=timeout)
            latest = data.get("version") if eco == "npm" else (data.get("info") or {}).get("version")
            latest_clean = extract_version(str(latest or ""))
            if is_newer_version(cur, latest_clean):
                return (
                    {
                        "tool": tool,
                        "ecosystem": eco,
                        "installed": cur,
                        "latest": str(latest_clean),
                        "upgrade_hint": upgrade_hint,
                        "release_url": release_url,
                    },
                    None,
                )
            return None, None
        except (OSError, urllib.error.URLError, json.JSONDecodeError, ValueError) as exc:
            return None, (tool, str(exc))

    if targets:
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(6, len(targets))) as pool:
            for upd, err in pool.map(_probe, targets):
                if upd:
                    updates.append(upd)
                if err:
                    errors[err[0]] = err[1]

    return updates, errors


def detect_installed_versions(hf_version_str: str | None, venv_info: dict[str, Any]) -> dict[str, str]:
    versions: dict[str, str] = {}
    if hf_version_str:
        v = extract_version(hf_version_str)
        if v:
            versions["hyperframes"] = v
    for bin_name, flag in (("node", "--version"), ("uv", "--version"), ("ffmpeg", "-version")):
        path = shutil.which(bin_name)
        if not path:
            continue
        rc, out = run_capture([path, flag], timeout=5)
        if rc == 0 and out:
            v = extract_version(out.splitlines()[0])
            if v:
                versions[bin_name] = v
    pkgs = venv_info.get("packages") or {}
    for import_name, pypi_name in TRACKED_PYPI_PACKAGES:
        raw = pkgs.get(import_name)
        if isinstance(raw, str):
            v = extract_version(raw)
            if v:
                versions[pypi_name] = v
    return versions


def inspect_project_state(project_dir: pathlib.Path) -> dict[str, Any]:
    """Deterministically inspect a film project folder for resume state and brief.md frontmatter."""
    proj = project_dir.expanduser().resolve()
    brief_path = proj / "brief.md"
    script_path = proj / "script.md"
    sets_path = proj / "assets" / "sets" / "sets.json"
    timeline_path = proj / "audio" / "timeline.json"
    chapters_dir = proj / "comp" / "chapters"
    qa_dir = proj / "qa"

    brief_meta: dict[str, Any] = {}
    brief_error: str | None = None
    if brief_path.is_file():
        try:
            block, _ = frontmatter.split(brief_path.read_text(encoding="utf-8"))
            brief_meta = frontmatter.load(block, typed=True)
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            brief_error = str(exc)

    sets_populated = False
    sets_error: str | None = None
    if sets_path.is_file():
        try:
            sets_data = json.loads(sets_path.read_text(encoding="utf-8"))
            if isinstance(sets_data, dict):
                sets_populated = bool(sets_data)
            else:
                sets_error = f"Expected JSON object in sets.json, got {type(sets_data).__name__}"
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            sets_populated = False
            sets_error = str(exc)

    chapter_dirs = sorted(p.name for p in chapters_dir.iterdir() if p.is_dir()) if chapters_dir.is_dir() else []
    qa_files = sorted(p.name for p in qa_dir.iterdir() if p.is_file()) if qa_dir.is_dir() else []
    artifacts = {
        "brief_md": brief_path.is_file(),
        "script_md": script_path.is_file(),
        "sets_json": sets_path.is_file(),
        "sets_populated": sets_populated,
        "timeline_json": timeline_path.is_file(),
        "chapters": chapter_dirs,
        "qa_files": qa_files,
    }
    exists = any((artifacts["brief_md"], artifacts["script_md"], artifacts["sets_json"], artifacts["timeline_json"], bool(chapter_dirs)))

    if not exists:
        active_gate = "new"
    elif "qa_report.md" in qa_files:
        active_gate = "render_qa"
    elif chapter_dirs:
        active_gate = "production"
    elif artifacts["timeline_json"]:
        active_gate = "production"
    elif sets_populated:
        active_gate = "audio"
    elif artifacts["brief_md"] or artifacts["script_md"]:
        active_gate = "foundry"
    else:
        active_gate = "ideation"

    return {
        "project_dir": str(proj),
        "exists": exists,
        "active_gate": active_gate,
        "brief_frontmatter": brief_meta,
        "brief_error": brief_error,
        "sets_error": sets_error,
        "artifacts": artifacts,
    }


def diff_version_changes(previous: dict[str, Any], current: dict[str, str]) -> list[dict[str, str]]:
    changes: list[dict[str, str]] = []
    for tool, cur in sorted(current.items()):
        prev = previous.get(tool)
        if isinstance(prev, str) and prev and prev != cur:
            changes.append({"tool": tool, "previous": prev, "current": cur})
    return changes


def run_capture(cmd: list[str], env: dict[str, str] | None = None, timeout: int = 30) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            env=env,
            timeout=timeout,
        )
        return proc.returncode, proc.stdout.strip()
    except Exception as exc:
        return 1, str(exc)


def find_cached_model(repo_id: str, extra_roots: list[pathlib.Path]) -> pathlib.Path | None:
    folder = "models--" + repo_id.replace("/", "--")
    for root in extra_roots:
        for base in (root / "hub" / folder, root / folder):
            snaps = base / "snapshots"
            if snaps.exists():
                dirs = sorted([p for p in snaps.iterdir() if p.is_dir()])
                if dirs:
                    return dirs[-1]
    return None


def find_lama_weights(hf_cache: pathlib.Path) -> pathlib.Path | None:
    for p in (
        hf_cache / "lama" / "big-lama.pt",
        pathlib.Path.home() / ".cache" / "torch" / "hub" / "checkpoints" / "big-lama.pt",
    ):
        if p.exists() and p.stat().st_size > 10_000_000:
            return p
    return None


def install_packs(packs: list[str], tools_root: pathlib.Path, hf_cache: pathlib.Path, log_stream=sys.stderr) -> None:
    if not shutil.which("uv"):
        raise SystemExit("Missing `uv`. Install uv first: https://docs.astral.sh/uv/getting-started/installation/")
    tools_root.mkdir(parents=True, exist_ok=True)
    hf_cache.mkdir(parents=True, exist_ok=True)
    venv_dir = tools_root / ".venv"
    venv_py = resolve_venv_python(tools_root)

    def _run(cmd: list[str], env: dict[str, str] | None = None) -> None:
        subprocess.run(cmd, env=env, stdout=log_stream, stderr=log_stream, check=True)

    if not venv_py.exists():
        print(f"[install] Creating Python 3.12 venv at {venv_dir}...", file=log_stream)
        _run(["uv", "venv", "--python", "3.12", str(venv_dir)])

    env = os.environ.copy()
    env["HF_HOME"] = str(hf_cache)

    if "core" in packs:
        print("[install:core] Installing PyTorch (auto CUDA/MPS/CPU backend) + core 2D vision/audio packages...", file=log_stream)
        _run(["uv", "pip", "install", "--torch-backend", "auto", "--python", str(venv_py), *TORCH_PIP_PACKAGES])
        _run(["uv", "pip", "install", "--python", str(venv_py), *CORE_PIP_PACKAGES])
        print("[install:core] Downloading MIT BiRefNet + Depth-Anything-V2-Base-hf...", file=log_stream)
        dl_code = (
            "from huggingface_hub import snapshot_download; "
            "snapshot_download('ZhengPeng7/BiRefNet', allow_patterns=['*.py','*.json','*.safetensors','*.txt']); "
            "snapshot_download('depth-anything/Depth-Anything-V2-Base-hf')"
        )
        _run([str(venv_py), "-c", dl_code], env=env)
        print("[install:core] Core pack ready.", file=log_stream)

    if "cleanplate" in packs:
        dst = hf_cache / "lama" / "big-lama.pt"
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists() and dst.stat().st_size > 10_000_000:
            print(f"[install:cleanplate] LaMa weights already cached at {dst}", file=log_stream)
        else:
            print(f"[install:cleanplate] Downloading TorchScript LaMa weights (~196 MB) -> {dst}...", file=log_stream)
            dl_lama = (
                "import urllib.request, pathlib; "
                f"dst = pathlib.Path({str(dst)!r}); tmp = dst.with_suffix('.part'); "
                f"urllib.request.urlretrieve({LAMA_URL!r}, str(tmp)); "
                "tmp.replace(dst); print('Downloaded', dst, dst.stat().st_size, 'bytes')"
            )
            _run([str(venv_py), "-c", dl_lama], env=env)
        print("[install:cleanplate] Cleanplate pack ready.", file=log_stream)

    if "lighting" in packs:
        print("[install:lighting] Installing diffusers + accelerate + Marigold Normals LCM (~3.5 GB)...", file=log_stream)
        _run(["uv", "pip", "install", "--python", str(venv_py), "diffusers", "accelerate"])
        dl_norm = (
            "from huggingface_hub import snapshot_download; "
            "snapshot_download('prs-eth/marigold-normals-lcm-v0-1', "
            "allow_patterns=['*.json','*.safetensors','*.txt','*/*json','*/*safetensors'])"
        )
        _run([str(venv_py), "-c", dl_norm], env=env)
        print("[install:lighting] Lighting pack ready.", file=log_stream)

    if "audio-fx" in packs:
        print("[install:audio-fx] Installing diffusers + accelerate + caching AudioLDM2 local foley model...", file=log_stream)
        _run(["uv", "pip", "install", "--python", str(venv_py), "diffusers", "accelerate", "scipy"])
        dl_sfx = (
            "from huggingface_hub import snapshot_download; "
            "snapshot_download('cvssp/audioldm2', "
            "allow_patterns=['*.json','*.safetensors','*.bin','*.txt','*.model','*/*json','*/*safetensors','*/*txt','*/*model'], "
            "ignore_patterns=['*.fp16.*','*onnx*','*flax*'])"
        )
        _run([str(venv_py), "-c", dl_sfx], env=env)
        print("[install:audio-fx] Audio-FX pack ready.", file=log_stream)


def probe_venv(venv_py: pathlib.Path) -> dict[str, Any]:
    if not venv_py.exists():
        return {"exists": False, "device": None, "cuda_vram_gb": None, "packages": {}}
    check_pkgs = [
        *CORE_PACKAGES,
        "timm",
        "diffusers",
        "accelerate",
    ]
    probe = (
        "import json, sys; "
        f"pkgs = {check_pkgs!r}; "
        "out = {'exists': True, 'python': sys.version.split()[0], 'packages': {}, 'device': 'cpu', 'cuda_vram_gb': None, 'device_error': None}; "
        "\nfor p in pkgs:\n"
        "  try:\n"
        "    m = __import__(p)\n"
        "    out['packages'][p] = getattr(m, '__version__', 'ok')\n"
        "  except Exception:\n"
        "    out['packages'][p] = None\n"
        "try:\n"
        "  import torch\n"
        "  if torch.backends.mps.is_available(): out['device'] = 'mps'\n"
        "  elif torch.cuda.is_available():\n"
        "    out['device'] = 'cuda'\n"
        "    out['cuda_vram_gb'] = round(torch.cuda.get_device_properties(0).total_memory / (1024**3), 1)\n"
        "except Exception as exc:\n"
        "  out['device_error'] = f'{type(exc).__name__}: {exc}'\n"
        "print(json.dumps(out))"
    )
    rc, out = run_capture([str(venv_py), "-c", probe])
    if rc != 0:
        return {"exists": True, "error": out, "device": None, "cuda_vram_gb": None, "packages": {}}
    return json.loads(out.splitlines()[-1])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Preflight doctor, hardware optimizer, pack installer, and provider setup for bmad-animotion."
    )
    ap.add_argument("--install", action="store_true", help="Install missing packages/models for selected --pack.")
    ap.add_argument(
        "--pack",
        default="core",
        help="Comma-separated packs to install with --install: core,cleanplate,lighting,audio-fx,all (default: core)",
    )
    ap.add_argument(
        "--status",
        action="store_true",
        help="Fast zero-subprocess status check of saved config, preferences, providers, and cached packs (for activation).",
    )
    ap.add_argument("--configure", action="store_true", help="Update user provider, preference & hardware config.json.")
    ap.add_argument("--tools-root", default="", help="Override tools/model cache directory stored in config.json.")
    ap.add_argument(
        "--default-resolution",
        default="",
        help="Default output resolution stored in config.json (e.g. 1920x1080, 3840x2160, 1080x1920).",
    )
    ap.add_argument(
        "--default-tier",
        choices=("minimal", "living", "cinematic", "obsessive"),
        default="",
        help="Default Craft & Atmosphere Tier stored in config.json.",
    )
    ap.add_argument(
        "--default-fps",
        type=int,
        choices=(24, 30, 60),
        default=None,
        help="Default frame rate stored in config.json (24, 30, or 60).",
    )
    ap.add_argument(
        "--target-lufs",
        type=float,
        default=None,
        help="Default mastered integrated loudness in LUFS stored in config.json (e.g. -14.0 or -24.0).",
    )
    ap.add_argument(
        "--projects-folder",
        default=None,
        help="Optional default parent folder for new film projects stored in config.json.",
    )
    ap.add_argument(
        "--image-provider",
        choices=("host-agent", "local-comfyui", "local-cli", "byo-manual"),
        default="",
        help="How still art / sprite sheets are supplied or generated.",
    )
    ap.add_argument("--image-endpoint", default="", help="Optional local ComfyUI URL or image CLI command.")
    ap.add_argument(
        "--voice-provider",
        choices=("local-kokoro", "byo-stems", "external-tts"),
        default="",
        help="Primary dialogue voice source (local Kokoro scratch -> final stem swap is always supported).",
    )
    ap.add_argument(
        "--music-provider",
        choices=("local-acestep", "byo-audio", "host-media"),
        default="",
        help="Background music source.",
    )
    ap.add_argument("--music-cmd", default="", help="Optional local music generator script/command path.")
    ap.add_argument(
        "--sfx-provider",
        choices=("local-ai", "host-media", "byo-audio"),
        default="",
        help="Sound-effects / ambient foley source (`local-ai` uses AudioLDM2 via --pack audio-fx).",
    )
    ap.add_argument(
        "--project",
        default="",
        help="Optional film project directory to inspect for brief.md frontmatter, artifacts, and active gate.",
    )
    ap.add_argument(
        "--tool-notes-path",
        default="",
        help="Override tool-notes.md path (defaults to ~/.local/share/bmad-animotion/tool-notes.md).",
    )
    ap.add_argument(
        "--probe-local-endpoints",
        action="store_true",
        help="Probe localhost image-generator ports (127.0.0.1:8188 ComfyUI, 127.0.0.1:7860 Forge).",
    )
    ap.add_argument(
        "--check-updates",
        action="store_true",
        help="Check npm/PyPI for newer versions of tracked tools (offline-safe, 4s timeout).",
    )
    ap.add_argument("--no-save-profile", action="store_true", help="Do not write hardware profile into config.json.")
    ap.add_argument("--json", action="store_true", help="Emit machine-readable JSON report.")
    args = ap.parse_args(argv)

    try:
        cfg = load_config()
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    has_config_flag = any(
        [
            args.configure,
            args.image_provider,
            args.image_endpoint,
            args.voice_provider,
            args.music_provider,
            args.music_cmd,
            args.sfx_provider,
            args.default_resolution,
            args.default_tier,
            args.default_fps is not None,
            args.target_lufs is not None,
            args.projects_folder is not None,
        ]
    )

    if args.status:
        incompatible = [
            flag
            for flag, active in [
                ("--configure", args.configure),
                ("--install", args.install),
                ("--tools-root", bool(args.tools_root)),
                ("--check-updates", args.check_updates),
                ("--probe-local-endpoints", args.probe_local_endpoints),
                ("--project", bool(args.project)),
                ("provider/preference flags", has_config_flag and not args.configure),
            ]
            if active
        ]
        if incompatible:
            print(
                f"error: --status is a read-only check and cannot be combined with: {', '.join(incompatible)}",
                file=sys.stderr,
            )
            return 1

    if args.tools_root:
        cfg["tools_root"] = str(pathlib.Path(args.tools_root).expanduser())
        if not args.no_save_profile:
            save_config(cfg)

    tools_root = resolve_tools_root()
    hf_cache = resolve_hf_cache(tools_root)
    venv_py = resolve_venv_python(tools_root)
    doctor_cmd = f'uv run "{SKILL_ROOT}/scripts/doctor.py"'
    tool_notes_path = resolve_tool_notes_path(override=args.tool_notes_path or None)

    if args.status:
        cache_roots = [hf_cache, pathlib.Path.home() / ".cache" / "huggingface"]
        birefnet = find_cached_model("ZhengPeng7/BiRefNet", cache_roots) or find_cached_model("ZhengPeng7/BiRefNet_HR", cache_roots)
        rmbg = find_cached_model("briaai/RMBG-1.4", cache_roots)
        rmbg_ok = bool(rmbg and (rmbg / "model.safetensors").exists() and (rmbg / "briarmbg.py").exists())
        depth = find_cached_model("depth-anything/Depth-Anything-V2-Base-hf", cache_roots) or find_cached_model(
            "depth-anything/Depth-Anything-V2-Small-hf", cache_roots
        )
        venv_exists = venv_py.exists()
        lama_ok = venv_exists and (find_lama_weights(hf_cache) is not None)
        marigold_ok = venv_exists and bool(
            find_cached_model("prs-eth/marigold-normals-lcm-v0-1", cache_roots)
            or find_cached_model("prs-eth/marigold-normals-v1-1", cache_roots)
        )
        audioldm2_ok = venv_exists and bool(find_cached_model("cvssp/audioldm2", cache_roots))
        kokoro_ok = bool(
            find_cached_model("mlx-community/Kokoro-82M-bf16", cache_roots)
            or find_cached_model("hexgrad/Kokoro-82M", cache_roots)
        )
        whisper_ok = bool(
            find_cached_model("Systran/faster-whisper-base.en", cache_roots)
            or find_cached_model("Systran/faster-whisper-tiny.en", cache_roots)
        )
        configured_providers = cfg.get("providers") if isinstance(cfg.get("providers"), dict) else {}
        saved_preferences = cfg.get("preferences") if isinstance(cfg.get("preferences"), dict) else {}
        effective_preferences = get_preferences(cfg)
        missing_providers = [k for k in ("image", "voice", "music", "sfx") if not configured_providers.get(k)]
        missing_preferences = [k for k in REQUIRED_PREFERENCE_KEYS if saved_preferences.get(k) in (None, "")]
        status_report = {
            "config_exists": resolve_config_path().exists(),
            "config_path": str(resolve_config_path()),
            "tool_notes_path": str(tool_notes_path),
            "tool_notes_exists": tool_notes_path.is_file(),
            "venv_exists": venv_exists,
            "tools_root": str(tools_root),
            "hardware": cfg.get("hardware") if isinstance(cfg.get("hardware"), dict) else {},
            "providers": configured_providers,
            "missing_providers": missing_providers,
            "preferences": saved_preferences,
            "effective_preferences": effective_preferences,
            "missing_preferences": missing_preferences,
            "needs_first_run_onboarding": bool(missing_providers or missing_preferences),
            "installed_packs_hint": {
                "core": bool(venv_exists and (birefnet or rmbg_ok) and depth),
                "cleanplate": lama_ok,
                "lighting": marigold_ok,
                "audio-fx": audioldm2_ok,
                "voice": kokoro_ok and whisper_ok,
            },
        }
        if args.json:
            print(json.dumps(status_report, indent=2))
        else:
            installed_names = [k for k, v in status_report["installed_packs_hint"].items() if v]
            ep = effective_preferences
            print(f"bmad-animotion status | config={'present' if status_report['config_exists'] else 'not created yet'}")
            print(f"installed packs: {', '.join(installed_names) if installed_names else 'none yet'}")
            print(
                f"defaults: resolution={ep['default_resolution']}, tier={ep['default_tier']}, "
                f"fps={ep['default_fps']}, target_lufs={ep['target_lufs']}"
            )
            if status_report["needs_first_run_onboarding"]:
                print(
                    f"onboarding needed: missing_providers={missing_providers}, "
                    f"missing_preferences={missing_preferences}"
                )
        return 0

    if args.install:
        raw_packs = [p.strip().lower() for p in args.pack.split(",") if p.strip()]
        if "all" in raw_packs:
            selected = ["core", "cleanplate", "lighting", "audio-fx"]
        else:
            unknown = [p for p in raw_packs if p not in PACK_SPECS]
            if unknown:
                raise SystemExit(f"Unknown pack(s): {', '.join(unknown)}. Valid: {', '.join(PACK_SPECS)} or all")
            selected = raw_packs
        install_packs(selected, tools_root, hf_cache, log_stream=sys.stderr if args.json else sys.stdout)

    venv_info = probe_venv(venv_py)
    hw = detect_hardware_profile(
        torch_device=venv_info.get("device"),
        cuda_vram_gb=venv_info.get("cuda_vram_gb"),
    )
    if venv_info.get("device_error"):
        hw.setdefault("probe_errors", {})["torch_device"] = venv_info["device_error"]

    providers = dict(cfg["providers"]) if isinstance(cfg.get("providers"), dict) else {}
    if args.image_provider:
        providers["image"] = args.image_provider
    if args.image_endpoint:
        providers["image_endpoint"] = args.image_endpoint
    if args.voice_provider:
        providers["voice"] = args.voice_provider
    if args.music_provider:
        providers["music"] = args.music_provider
    if args.music_cmd:
        providers["music_cmd"] = args.music_cmd
    if args.sfx_provider:
        providers["sfx"] = args.sfx_provider

    preferences = dict(cfg["preferences"]) if isinstance(cfg.get("preferences"), dict) else {}
    if args.default_resolution:
        res_clean = parse_resolution(args.default_resolution)
        if res_clean is None:
            print(
                f"error: invalid --default-resolution '{args.default_resolution}' "
                "(expected positive WxH >= 64x64, e.g. 1920x1080)",
                file=sys.stderr,
            )
            return 1
        preferences["default_resolution"] = res_clean
    if args.default_tier:
        preferences["default_tier"] = args.default_tier
    if args.default_fps is not None:
        preferences["default_fps"] = args.default_fps
    if args.target_lufs is not None:
        lufs_val = parse_target_lufs(args.target_lufs)
        if lufs_val is None:
            print(
                f"error: invalid --target-lufs '{args.target_lufs}' (expected finite LUFS between -60.0 and 0.0)",
                file=sys.stderr,
            )
            return 1
        preferences["target_lufs"] = lufs_val
    if args.projects_folder is not None:
        preferences["projects_folder"] = args.projects_folder.strip()

    cfg["tools_root"] = str(tools_root)
    cfg["hf_cache"] = str(hf_cache)
    cfg["hardware"] = hw
    if providers:
        cfg["providers"] = providers
    if preferences:
        cfg["preferences"] = preferences
    if has_config_flag or (not args.no_save_profile and (not resolve_config_path().exists() or args.install)):
        if not args.no_save_profile or args.configure:
            save_config(cfg)

    checks: list[dict[str, Any]] = []

    def add(name: str, ok: bool, detail: str, required: bool = True, fix: str = "") -> None:
        checks.append({"name": name, "ok": ok, "required": required, "detail": detail, "fix": fix})

    # 1. Core CLI binaries
    for bin_name, hint in [
        ("node", "Install Node.js 22+ (https://nodejs.org)"),
        ("npx", "Install Node.js 22+ (https://nodejs.org)"),
        ("ffmpeg", "Install FFmpeg (macOS: `brew install ffmpeg`, Linux: `apt install ffmpeg`)"),
        ("ffprobe", "Install FFmpeg (includes ffprobe)"),
        ("uv", "Install uv (https://docs.astral.sh/uv/)"),
    ]:
        path = shutil.which(bin_name)
        add(f"cli:{bin_name}", bool(path), path or "not found", required=True, fix=hint)

    hf_local = pathlib.Path.cwd() / "node_modules" / ".bin" / ("hyperframes.cmd" if os.name == "nt" else "hyperframes")
    hf_global = shutil.which("hyperframes")
    hf_version_str: str | None = None
    if hf_local.exists():
        rc, out = run_capture([str(hf_local), "--version"])
        hf_version_str = out.splitlines()[-1] if (rc == 0 and out) else None
        add("cli:hyperframes", rc == 0, f"{hf_local} ({hf_version_str or ''})", required=True)
    elif hf_global:
        rc, out = run_capture([hf_global, "--version"])
        hf_version_str = out.splitlines()[-1] if (rc == 0 and out) else None
        add("cli:hyperframes", rc == 0, f"{hf_global} ({hf_version_str or ''})", required=True)
    else:
        add(
            "cli:hyperframes",
            bool(shutil.which("npx")),
            "available via `npx --yes hyperframes@latest` (tip: `npm i -D hyperframes` avoids repeat lookups)",
            required=True,
            fix="npm i -D hyperframes",
        )

    # 2. Core Python 3.12 2d-tools venv
    if venv_info.get("exists") and not venv_info.get("error"):
        pkgs = venv_info["packages"]
        missing = [k for k in CORE_PACKAGES if not pkgs.get(k)]
        add(
            "venv:2d-tools",
            len(missing) == 0,
            f"Python {venv_info.get('python')} ({venv_info.get('device')}) at {venv_py}"
            + (f"; missing: {', '.join(missing)}" if missing else ""),
            required=True,
            fix=f"{doctor_cmd} --install --pack core",
        )
    else:
        add(
            "venv:2d-tools",
            False,
            venv_info.get("error") or f"missing at {venv_py}",
            required=True,
            fix=f"{doctor_cmd} --install --pack core",
        )

    # 3. Core vision models (BiRefNet MIT preferred, legacy RMBG-1.4 recognized if cached; Depth-Anything-V2 Base or Small)
    cache_roots = [hf_cache, pathlib.Path.home() / ".cache" / "huggingface"]
    birefnet = find_cached_model("ZhengPeng7/BiRefNet", cache_roots) or find_cached_model("ZhengPeng7/BiRefNet_HR", cache_roots)
    rmbg = find_cached_model("briaai/RMBG-1.4", cache_roots)
    rmbg_ok = bool(rmbg and (rmbg / "model.safetensors").exists() and (rmbg / "briarmbg.py").exists())
    matte_ok = bool(birefnet) or rmbg_ok
    matte_detail = (
        f"BiRefNet (MIT): {birefnet}" if birefnet else (f"RMBG-1.4 (cached): {rmbg}" if rmbg_ok else f"not cached in {hf_cache}")
    )
    add(
        "model:matting",
        matte_ok,
        matte_detail,
        required=True,
        fix=f"{doctor_cmd} --install --pack core",
    )

    depth_base = find_cached_model("depth-anything/Depth-Anything-V2-Base-hf", cache_roots)
    depth_small = find_cached_model("depth-anything/Depth-Anything-V2-Small-hf", cache_roots)
    depth = depth_base or depth_small
    depth_detail = (
        f"Depth-Anything-V2-Base: {depth_base}"
        if depth_base
        else (f"Depth-Anything-V2-Small (Apache-2.0): {depth_small}" if depth_small else f"not cached in {hf_cache}")
    )
    add(
        "model:Depth-Anything-V2",
        bool(depth),
        depth_detail,
        required=True,
        fix=f"{doctor_cmd} --install --pack core",
    )

    # 4. Audio-first scratch TTS & alignment (platform-aware via PEP 723 in build_audio.py)
    if hw["kokoro_backend"] == "mlx":
        kokoro = find_cached_model("mlx-community/Kokoro-82M-bf16", cache_roots)
        kokoro_detail = str(kokoro) if kokoro else "auto-installs on first `build_audio.py` run via `uv run` (mlx-audio)"
    else:
        kokoro = find_cached_model("hexgrad/Kokoro-82M", cache_roots)
        kokoro_detail = str(kokoro) if kokoro else "auto-installs on first `build_audio.py` run via `uv run` (kokoro)"
    add(f"audio:kokoro ({hw['kokoro_backend']})", bool(kokoro), kokoro_detail, required=False)

    if hw["kokoro_backend"] == "kokoro":
        espeak = shutil.which("espeak-ng") or shutil.which("espeak")
        add(
            "audio:espeak-ng",
            bool(espeak),
            espeak or "optional phonemizer fallback (install if PyTorch `kokoro` reports missing espeak-ng)",
            required=False,
            fix="Install espeak-ng (Windows: `winget install eSpeak-NG.eSpeak-NG`, Linux: `sudo apt install espeak-ng`)",
        )

    whisper = find_cached_model("Systran/faster-whisper-base.en", cache_roots) or find_cached_model(
        "Systran/faster-whisper-tiny.en", cache_roots
    )
    add(
        "audio:faster-whisper",
        bool(whisper),
        str(whisper) if whisper else "downloads on first `build_audio.py` run",
        required=False,
    )

    # 5. Optional local capability packs
    pkgs = venv_info.get("packages", {})
    lama_weights = find_lama_weights(hf_cache)
    lama_ok = lama_weights is not None
    add(
        "pack:cleanplate (LaMa)",
        lama_ok,
        f"ready ({lama_weights})" if lama_ok else f"optional ({PACK_SPECS['cleanplate']['size_hint']}; OpenCV fallback active)",
        required=False,
        fix=f"{doctor_cmd} --install --pack cleanplate",
    )

    marigold_norm = find_cached_model("prs-eth/marigold-normals-lcm-v0-1", cache_roots) or find_cached_model(
        "prs-eth/marigold-normals-v1-1", cache_roots
    )
    light_ok = bool(pkgs.get("diffusers") and marigold_norm)
    add(
        "pack:lighting (Normals)",
        light_ok,
        f"Marigold-Normals ready ({marigold_norm})"
        if light_ok
        else f"optional ({PACK_SPECS['lighting']['size_hint']}; depth-gradient normals work out of the box)",
        required=False,
        fix=f"{doctor_cmd} --install --pack lighting",
    )

    audioldm2 = find_cached_model("cvssp/audioldm2", cache_roots)
    sfx_ok = bool(pkgs.get("diffusers") and pkgs.get("accelerate") and audioldm2)
    add(
        "pack:audio-fx (AudioLDM2)",
        sfx_ok,
        f"AudioLDM2 ready ({audioldm2})"
        if sfx_ok
        else f"optional ({PACK_SPECS['audio-fx']['size_hint']}; install for local AI foley or use BYO/host-media SFX)",
        required=False,
        fix=f"{doctor_cmd} --install --pack audio-fx",
    )

    active_backends = {
        "matting": "birefnet" if birefnet else ("rmbg" if rmbg_ok else "none"),
        "depth": "depth-anything-v2-base" if depth_base else ("depth-anything-v2-small" if depth_small else "none"),
        "cleanplate": "lama" if lama_ok else "opencv",
        "normals": "marigold" if light_ok else "depth-grad",
        "sfx": "audioldm2" if sfx_ok else "none",
    }

    # 6. Pluggable creative providers & opt-in localhost image-generator probe
    detected_local_image_endpoints = (
        detect_local_image_endpoints() if (args.probe_local_endpoints or args.configure) else []
    )
    configured_providers = cfg.get("providers") if isinstance(cfg.get("providers"), dict) else {}
    missing_providers = [k for k in ("image", "voice", "music", "sfx") if not configured_providers.get(k)]
    saved_preferences = cfg.get("preferences") if isinstance(cfg.get("preferences"), dict) else {}
    effective_preferences = get_preferences(cfg)
    missing_preferences = [k for k in REQUIRED_PREFERENCE_KEYS if saved_preferences.get(k) in (None, "")]
    add(
        "providers:configured",
        len(missing_providers) == 0,
        json.dumps(configured_providers)
        if configured_providers
        else "not configured yet (ask user once on first run for image/voice/music/SFX preferences)",
        required=False,
        fix=f"{doctor_cmd} --configure --image-provider host-agent --voice-provider local-kokoro --music-provider byo-audio --sfx-provider local-ai",
    )
    add(
        "preferences:configured",
        len(missing_preferences) == 0,
        json.dumps(saved_preferences)
        if saved_preferences
        else f"using shipped defaults ({DEFAULT_PREFERENCES['default_resolution']}, {DEFAULT_PREFERENCES['default_tier']}, {DEFAULT_PREFERENCES['default_fps']}fps)",
        required=False,
        fix=f"{doctor_cmd} --configure --default-resolution 1920x1080 --default-tier living --default-fps 24",
    )

    # 7. Tool versions, version-change tracking, optional update check, and Annie's living tool-notes path
    installed_versions = detect_installed_versions(hf_version_str, venv_info)
    prev_versions = cfg.get("last_seen_versions") or {}
    version_changes = diff_version_changes(prev_versions, installed_versions)
    updates_available: list[dict[str, str]] = []
    update_check_errors: dict[str, str] = {}
    if args.check_updates:
        updates_available, update_check_errors = check_tool_updates(installed_versions, venv_py)
        cfg["last_update_check"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")

    merged_versions = dict(prev_versions)
    merged_versions.update(installed_versions)
    if merged_versions != prev_versions or args.check_updates:
        cfg["last_seen_versions"] = merged_versions
        if not args.no_save_profile and resolve_config_path().exists():
            save_config(cfg)

    req_failed = [c for c in checks if c["required"] and not c["ok"]]
    report = {
        "ok": len(req_failed) == 0,
        "skill_root": str(SKILL_ROOT),
        "config_path": str(resolve_config_path()),
        "tool_notes_path": str(tool_notes_path),
        "tool_notes_exists": tool_notes_path.is_file(),
        "tools_root": str(tools_root),
        "hf_cache": str(hf_cache),
        "hardware": hw,
        "device_error": venv_info.get("device_error"),
        "providers": configured_providers,
        "preferences": saved_preferences,
        "effective_preferences": effective_preferences,
        "local_endpoints_probed": bool(args.probe_local_endpoints or args.configure),
        "detected_local_image_endpoints": detected_local_image_endpoints,
        "needs_first_run_onboarding": len(missing_providers) > 0 or len(missing_preferences) > 0,
        "missing_providers": missing_providers,
        "missing_preferences": missing_preferences,
        "packs": {
            "core": len(req_failed) == 0,
            "cleanplate": lama_ok,
            "lighting": light_ok,
            "audio-fx": sfx_ok,
        },
        "active_backends": active_backends,
        "installed_versions": installed_versions,
        "version_changes": version_changes,
        "updates_checked": bool(args.check_updates),
        "updates_available": updates_available,
        "update_check_errors": update_check_errors,
        "checks": checks,
    }
    if args.project:
        report["project_state"] = inspect_project_state(pathlib.Path(args.project))

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        rd = hw["render_defaults"]
        ram_str = f"{hw['ram_gb']} GB RAM" if hw["ram_gb"] is not None else "RAM unknown"
        print(f"bmad-animotion doctor | config={resolve_config_path()}")
        print(f"tool notes: {tool_notes_path} ({'present' if tool_notes_path.is_file() else 'not created yet'})")
        print(
            f"hardware: {hw['os']} {hw['arch']} | {hw['cpu_cores']} cores | {ram_str} | "
            f"device={hw['device']} | hw_enc={','.join(hw['ffmpeg_hw_encoders']) or 'cpu'}"
        )
        print(
            f"auto-tuned render: parallel_chapters={rd['parallel_chapters']}, "
            f"workers={rd['workers_per_chapter']}, gpu_encode={rd['use_gpu_encode']}, "
            f"active_backends={json.dumps(active_backends)}"
        )
        print("-" * 78)
        for c in checks:
            tag = "OK  " if c["ok"] else ("FAIL" if c["required"] else "OPT ")
            print(f"[{tag}] {c['name']:28s} {c['detail']}")
            if not c["ok"] and c["fix"]:
                print(f"       fix: {c['fix']}")
        if version_changes:
            print("-" * 78)
            print("VERSION CHANGES SINCE LAST SESSION:")
            for vc in version_changes:
                print(f"  - {vc['tool']}: {vc['previous']} -> {vc['current']}")
        if updates_available:
            print("-" * 78)
            print("TOOL UPDATES AVAILABLE:")
            for upd in updates_available:
                print(f"  - {upd['tool']}: {upd['installed']} -> {upd['latest']}  ({upd['upgrade_hint']})")
        ps = report.get("project_state") or {}
        for err_key in ("brief_error", "sets_error"):
            if ps.get(err_key):
                print(f"PROJECT ERROR ({err_key}): {ps[err_key]}")
        print("-" * 78)
        print("STATUS:", "READY" if report["ok"] else f"MISSING {len(req_failed)} REQUIRED ITEM(S)")

    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
