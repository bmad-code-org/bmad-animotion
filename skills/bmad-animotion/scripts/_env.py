#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Shared environment discovery, hardware profiling, user config, and auto-venv re-exec for bmad-animotion."""
from __future__ import annotations

import json
import math
import os
import pathlib
import platform
import re
import shutil
import subprocess
import sys
from typing import Any

sys.dont_write_bytecode = True

SKILL_ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_HOME_ROOT = pathlib.Path.home() / ".local" / "share" / "bmad-animotion"
DEFAULT_TOOLS_ROOT = DEFAULT_HOME_ROOT / "2d-tools"
DEFAULT_CONFIG_PATH = DEFAULT_HOME_ROOT / "config.json"

DEFAULT_PREFERENCES: dict[str, Any] = {
    "default_resolution": "1920x1080",
    "default_tier": "living",
    "default_fps": 24,
    "target_lufs": -14.0,
    "projects_folder": "",
}

VALID_TIERS = ("minimal", "living", "cinematic", "obsessive")
VALID_FPS = (24, 30, 60)
REQUIRED_PREFERENCE_KEYS = ("default_resolution", "default_tier", "default_fps")


class ConfigError(RuntimeError):
    """Raised when the user-local bmad-animotion config.json exists but cannot be parsed."""


def parse_resolution(raw: Any) -> str | None:
    """Validate and normalize a WxH resolution string (requiring positive dimensions >= 64)."""
    if not isinstance(raw, str):
        return None
    m = re.fullmatch(r"\s*(\d+)[xX](\d+)\s*", raw)
    if not m:
        return None
    w, h = int(m.group(1)), int(m.group(2))
    if w < 64 or h < 64:
        return None
    return f"{w}x{h}"


def parse_target_lufs(raw: Any) -> float | None:
    """Validate a finite loudness target in LUFS ([-60.0, 0.0])."""
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return None
    val = float(raw)
    if not math.isfinite(val) or val < -60.0 or val > 0.0:
        return None
    return val


def get_preferences(cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return validated effective standalone preferences merged over shipped defaults."""
    data = load_config() if cfg is None else cfg
    saved = data.get("preferences")
    merged = dict(DEFAULT_PREFERENCES)
    if not isinstance(saved, dict):
        return merged
    res = parse_resolution(saved.get("default_resolution"))
    if res is not None:
        merged["default_resolution"] = res
    tier = saved.get("default_tier")
    if isinstance(tier, str) and tier in VALID_TIERS:
        merged["default_tier"] = tier
    fps = saved.get("default_fps")
    if not isinstance(fps, bool) and isinstance(fps, int) and fps in VALID_FPS:
        merged["default_fps"] = fps
    lufs = parse_target_lufs(saved.get("target_lufs"))
    if lufs is not None:
        merged["target_lufs"] = lufs
    proj_dir = saved.get("projects_folder")
    if isinstance(proj_dir, str):
        merged["projects_folder"] = proj_dir.strip()
    return merged


def resolve_config_path() -> pathlib.Path:
    env_cfg = os.environ.get("ANIMOTION_CONFIG_PATH")
    if env_cfg:
        return pathlib.Path(env_cfg).expanduser()
    return DEFAULT_CONFIG_PATH


def resolve_tool_notes_path(override: str | None = None) -> pathlib.Path:
    if override:
        return pathlib.Path(override).expanduser()
    env_notes = os.environ.get("ANIMOTION_TOOL_NOTES_PATH")
    if env_notes:
        return pathlib.Path(env_notes).expanduser()
    return resolve_config_path().parent / "tool-notes.md"


def load_config() -> dict[str, Any]:
    cfg_path = resolve_config_path()
    if not cfg_path.exists():
        return {}
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ConfigError(f"Corrupt or unreadable config at {cfg_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"Expected JSON object in {cfg_path}, got {type(data).__name__}")
    return data


def save_config(cfg: dict[str, Any]) -> pathlib.Path:
    cfg_path = resolve_config_path()
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    return cfg_path


def resolve_tools_root() -> pathlib.Path:
    env_dir = os.environ.get("ANIMOTION_TOOLS_DIR")
    if env_dir:
        return pathlib.Path(env_dir).expanduser()
    cfg = load_config()
    if cfg.get("tools_root"):
        return pathlib.Path(str(cfg["tools_root"])).expanduser()
    return DEFAULT_TOOLS_ROOT


def resolve_venv_python(tools_root: pathlib.Path | None = None) -> pathlib.Path:
    root = tools_root or resolve_tools_root()
    if os.name == "nt":
        win_py = root / ".venv" / "Scripts" / "python.exe"
        if win_py.exists():
            return win_py
    return root / ".venv" / "bin" / "python"


def resolve_hf_cache(tools_root: pathlib.Path | None = None) -> pathlib.Path:
    env_hf = os.environ.get("ANIMOTION_HF_CACHE") or os.environ.get("HF_HOME")
    if env_hf:
        return pathlib.Path(env_hf).expanduser()
    cfg = load_config()
    if cfg.get("hf_cache"):
        return pathlib.Path(str(cfg["hf_cache"])).expanduser()
    root = tools_root or resolve_tools_root()
    return root / "hf-cache"


def resolve_hyperframes_cmd(cwd: pathlib.Path | None = None) -> list[str]:
    """Prefer a local or global hyperframes binary over repeated `npx @latest` lookups."""
    base = cwd or pathlib.Path.cwd()
    local_bin = base / "node_modules" / ".bin" / ("hyperframes.cmd" if os.name == "nt" else "hyperframes")
    if local_bin.exists():
        return [str(local_bin)]
    cfg = load_config()
    cached = cfg.get("hardware", {}).get("hyperframes_bin")
    if cached and pathlib.Path(cached).exists():
        return [str(cached)]
    global_bin = shutil.which("hyperframes")
    if global_bin:
        return [global_bin]
    npx_bin = shutil.which("npx") or "npx"
    return [npx_bin, "--yes", "hyperframes@latest"]


def _detect_ram_gb() -> tuple[float | None, str | None]:
    sys_name = platform.system()
    try:
        if sys_name == "Darwin":
            out = subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True, timeout=5).strip()
            return round(int(out) / (1024**3), 1), None
        if sys_name == "Linux":
            for line in pathlib.Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
                if line.startswith("MemTotal:"):
                    kb = int(line.split()[1])
                    return round(kb / (1024**2), 1), None
            return None, "MemTotal entry missing in /proc/meminfo"
        if sys_name == "Windows":
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(stat)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
            return round(stat.ullTotalPhys / (1024**3), 1), None
        return None, f"unsupported OS for RAM probe: {sys_name}"
    except Exception as exc:
        return None, str(exc)


def _detect_ffmpeg_hw_encoders() -> tuple[list[str], str | None]:
    if not shutil.which("ffmpeg"):
        return [], "ffmpeg not found on PATH"
    try:
        out = subprocess.check_output(
            ["ffmpeg", "-hide_banner", "-encoders"],
            stderr=subprocess.STDOUT,
            text=True,
            timeout=10,
        )
    except Exception as exc:
        return [], str(exc)
    found = []
    for enc in ("h264_videotoolbox", "h264_nvenc", "h264_vaapi", "h264_qsv", "h264_amf"):
        if enc in out:
            found.append(enc)
    return found, None


def _detect_nvidia_vram_gb() -> tuple[float | None, str | None]:
    """Probe NVIDIA VRAM via `nvidia-smi` before PyTorch is installed (returns `(max_gb, error)`)."""
    smi = shutil.which("nvidia-smi")
    if not smi:
        return None, None
    try:
        out = subprocess.check_output(
            [smi, "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
            stderr=subprocess.PIPE,
            text=True,
            timeout=5,
        )
        vals = [float(line.strip()) for line in out.splitlines() if line.strip()]
        if vals:
            return round(max(vals) / 1024.0, 1), None
        return None, "nvidia-smi returned no GPU memory lines"
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        return None, str(exc)


def place_diffusers_pipeline(pipe: Any, device: str, torch_mod: Any, low_vram_gb: float = 13.0) -> Any:
    """Place a diffusers pipeline on `device`, enabling CPU offload + attention slicing on <=12 GB CUDA cards."""
    if device == "cuda" and torch_mod.cuda.is_available():
        try:
            vram_gb = torch_mod.cuda.get_device_properties(0).total_memory / (1024**3)
        except (RuntimeError, OSError, AttributeError, ValueError) as exc:
            print(f"[animotion:cuda] Could not probe GPU VRAM ({exc}); falling back to pipe.to('cuda')", file=sys.stderr)
            vram_gb = 0.0
        if vram_gb and vram_gb <= low_vram_gb:
            if hasattr(pipe, "enable_attention_slicing"):
                pipe.enable_attention_slicing()
            if hasattr(pipe, "enable_model_cpu_offload"):
                try:
                    pipe.enable_model_cpu_offload()
                    return pipe
                except (RuntimeError, OSError, ImportError, AttributeError, ValueError) as exc:
                    print(
                        f"[animotion:cuda] Low-VRAM CPU offload unavailable ({exc}); falling back to pipe.to('cuda')",
                        file=sys.stderr,
                    )
    return pipe.to(device)


def detect_hardware_profile(torch_device: str | None = None, cuda_vram_gb: float | None = None) -> dict[str, Any]:
    """Probe CPU, RAM, GPU encoders, NVIDIA VRAM, and HyperFrames path to compute safe optimal render settings."""
    sys_name = platform.system()
    arch = platform.machine().lower()
    is_apple_silicon = sys_name == "Darwin" and arch in ("arm64", "aarch64")
    cpu_cores = os.cpu_count() or 4
    ram_gb, ram_error = _detect_ram_gb()
    hw_encoders, encoder_error = _detect_ffmpeg_hw_encoders()
    nvidia_vram_error: str | None = None
    if cuda_vram_gb is not None:
        detected_vram: float | None = cuda_vram_gb
    elif is_apple_silicon:
        detected_vram = None
    else:
        detected_vram, nvidia_vram_error = _detect_nvidia_vram_gb()

    device = torch_device
    if not device:
        device = "mps" if is_apple_silicon else ("cuda" if (detected_vram is not None or "h264_nvenc" in hw_encoders) else "cpu")

    # Conservative fallback budget (8 GB assumed) when RAM probe fails, while reporting ram_gb=None transparently.
    budget_ram = ram_gb if ram_gb is not None else 8.0
    ram_worker_cap = max(2, int(max(2.0, budget_ram - 6.0) * 0.75))
    total_worker_budget = min(max(2, cpu_cores - 2), ram_worker_cap, 20)

    if cpu_cores >= 14 and budget_ram >= 48:
        parallel_chapters = 2
        workers_per_chapter = max(4, min(8, total_worker_budget // 2))
    elif cpu_cores >= 10 and budget_ram >= 32:
        parallel_chapters = 2
        workers_per_chapter = max(3, min(6, total_worker_budget // 2))
    else:
        parallel_chapters = 1
        workers_per_chapter = max(2, min(8, total_worker_budget))

    use_gpu_encode = bool(hw_encoders)
    kokoro_backend = "mlx" if is_apple_silicon else "kokoro"

    eff_mem = detected_vram if (device == "cuda" and detected_vram is not None) else budget_ram
    recommended_packs = ["core", "cleanplate"]
    if device in ("mps", "cuda") and eff_mem >= 24:
        recommended_packs.append("lighting")
        recommended_packs.append("audio-fx")
    elif device in ("mps", "cuda") and eff_mem >= 16:
        recommended_packs.append("audio-fx")

    hf_bin = shutil.which("hyperframes")
    probe_errors: dict[str, str] = {}
    if ram_error:
        probe_errors["ram"] = ram_error
    if encoder_error:
        probe_errors["ffmpeg_hw_encoders"] = encoder_error
    if nvidia_vram_error:
        probe_errors["nvidia_vram"] = nvidia_vram_error

    return {
        "os": sys_name,
        "arch": arch,
        "is_apple_silicon": is_apple_silicon,
        "cpu_cores": cpu_cores,
        "ram_gb": ram_gb,
        "device": device,
        "cuda_vram_gb": detected_vram,
        "ffmpeg_hw_encoders": hw_encoders,
        "hyperframes_bin": hf_bin,
        "kokoro_backend": kokoro_backend,
        "probe_errors": probe_errors,
        "render_defaults": {
            "parallel_chapters": parallel_chapters,
            "workers_per_chapter": workers_per_chapter,
            "use_gpu_encode": use_gpu_encode,
            "stop_motion_fps": 24,
            "motion_graphics_fps": 30,
        },
        "recommended_packs": recommended_packs,
    }


def ensure_venv_python() -> None:
    """Re-exec current script inside the 2d-tools Python 3.12 venv if present and not already active."""
    if os.environ.get("ANIMOTION_NO_REEXEC") == "1":
        return
    venv_py = resolve_venv_python()
    if not venv_py.exists():
        return
    cur = pathlib.Path(sys.executable).resolve()
    target = venv_py.resolve()
    if cur != target:
        env = os.environ.copy()
        env["ANIMOTION_NO_REEXEC"] = "1"
        env.setdefault("HF_HOME", str(resolve_hf_cache()))
        if sys.platform == "win32":
            # Windows os.execve spawns a detached child and immediately exits the parent with 0.
            raise SystemExit(subprocess.call([str(venv_py), *sys.argv], env=env))
        os.execve(str(venv_py), [str(venv_py), *sys.argv], env)
