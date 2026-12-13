#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""
Preflight doctor, hardware auto-optimizer, modular pack installer, and provider configurator
for `bmad-animotion`.

Maintains a portable user-local config at `~/.local/share/bmad-animotion/config.json` (never
committed to project git repos) containing:
  - Auto-detected hardware & optimal render defaults (workers, parallel chapters, GPU encode)
  - User-selected project defaults (`default_fps`) preserved across hardware re-probes
  - Installed optional local packs (`core`, `cleanplate`, `lighting`, `audio-fx`)
  - Pluggable creative providers (image generation source, voice pipeline, music, SFX)

Usage:
  uv run "{skill-root}/scripts/doctor.py"
  uv run "{skill-root}/scripts/doctor.py" --install --pack core,cleanplate
  uv run "{skill-root}/scripts/doctor.py" --configure --image-provider host-agent --voice-provider local-kokoro --music-provider byo-audio --sfx-provider local-ai
  uv run "{skill-root}/scripts/doctor.py" --json
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import shutil
import subprocess
import sys
from typing import Any

sys.dont_write_bytecode = True

_SCRIPTS_DIR = str(pathlib.Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from _env import (  # noqa: E402
    SKILL_ROOT,
    ConfigError,
    detect_hardware_profile,
    load_config,
    resolve_config_path,
    resolve_hf_cache,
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
CORE_PIP_PACKAGES = [
    "torch",
    "torchvision",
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
        print("[install:core] Installing core 2D vision/audio Python packages...", file=log_stream)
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
        "out = {'exists': True, 'python': sys.version.split()[0], 'packages': {}, 'device': 'cpu', 'cuda_vram_gb': None}; "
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
        "except Exception: pass\n"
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
    ap.add_argument("--configure", action="store_true", help="Update user provider & hardware config.json.")
    ap.add_argument("--tools-root", default="", help="Override tools/model cache directory stored in config.json.")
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
    ap.add_argument("--default-fps", type=int, choices=(24, 30, 60), default=0, help="Persist default project FPS.")
    ap.add_argument("--no-save-profile", action="store_true", help="Do not write hardware profile into config.json.")
    ap.add_argument("--json", action="store_true", help="Emit machine-readable JSON report.")
    args = ap.parse_args(argv)

    try:
        cfg = load_config()
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.tools_root:
        cfg["tools_root"] = str(pathlib.Path(args.tools_root).expanduser())
        if not args.no_save_profile:
            save_config(cfg)

    tools_root = resolve_tools_root()
    hf_cache = resolve_hf_cache(tools_root)
    venv_py = resolve_venv_python(tools_root)
    doctor_cmd = f'uv run "{SKILL_ROOT}/scripts/doctor.py"'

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

    # Preserve user-selected defaults (such as default_fps) separately so hardware re-probes never clobber them.
    user_defaults = dict(cfg.get("defaults") or {})
    if args.default_fps:
        user_defaults["fps"] = args.default_fps
    if user_defaults.get("fps"):
        hw["render_defaults"]["stop_motion_fps"] = int(user_defaults["fps"])

    providers = dict(cfg.get("providers") or {})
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

    cfg["tools_root"] = str(tools_root)
    cfg["hf_cache"] = str(hf_cache)
    cfg["hardware"] = hw
    if user_defaults:
        cfg["defaults"] = user_defaults
    if providers:
        cfg["providers"] = providers
    if args.configure or (not args.no_save_profile and (not resolve_config_path().exists() or args.install)):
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
    if hf_local.exists():
        rc, out = run_capture([str(hf_local), "--version"])
        add("cli:hyperframes", rc == 0, f"{hf_local} ({out.splitlines()[-1] if out else ''})", required=True)
    elif hf_global:
        rc, out = run_capture([hf_global, "--version"])
        add("cli:hyperframes", rc == 0, f"{hf_global} ({out.splitlines()[-1] if out else ''})", required=True)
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

    # 6. Pluggable creative providers check
    configured_providers = cfg.get("providers", {})
    missing_providers = [k for k in ("image", "voice", "music", "sfx") if not configured_providers.get(k)]
    add(
        "providers:configured",
        len(missing_providers) == 0,
        json.dumps(configured_providers)
        if configured_providers
        else "not configured yet (ask user once on first run for image/voice/music/SFX preferences)",
        required=False,
        fix=f"{doctor_cmd} --configure --image-provider host-agent --voice-provider local-kokoro --music-provider byo-audio --sfx-provider local-ai",
    )

    req_failed = [c for c in checks if c["required"] and not c["ok"]]
    report = {
        "ok": len(req_failed) == 0,
        "skill_root": str(SKILL_ROOT),
        "config_path": str(resolve_config_path()),
        "tools_root": str(tools_root),
        "hf_cache": str(hf_cache),
        "hardware": hw,
        "defaults": user_defaults,
        "providers": configured_providers,
        "needs_first_run_onboarding": len(missing_providers) > 0,
        "missing_providers": missing_providers,
        "packs": {
            "core": len(req_failed) == 0,
            "cleanplate": lama_ok,
            "lighting": light_ok,
            "audio-fx": sfx_ok,
        },
        "active_backends": active_backends,
        "checks": checks,
    }

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        rd = hw["render_defaults"]
        ram_str = f"{hw['ram_gb']} GB RAM" if hw["ram_gb"] is not None else "RAM unknown"
        print(f"bmad-animotion doctor | config={resolve_config_path()}")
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
        print("-" * 78)
        print("STATUS:", "READY" if report["ok"] else f"MISSING {len(req_failed)} REQUIRED ITEM(S)")

    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
