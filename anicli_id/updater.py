"""
Update checker & self-updater untuk anicli-id.
- Cek versi terbaru di GitHub Releases (di-cache 6 jam agar startup tetap cepat)
- Mendukung update untuk instalasi git clone, folder ZIP, maupun pip/pipx.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

from . import __version__
from .storage import get_config_dir

REPO_API_LATEST = "https://api.github.com/repos/zfchial/anicli-id/releases/latest"
REPO_ZIP_URL = "https://github.com/zfchial/anicli-id/archive/refs/heads/main.zip"
CHECK_TTL_SECONDS = 6 * 3600  # 6 jam


def _package_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _parse_version(ver: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", ver or "")
    return tuple(int(n) for n in nums) if nums else (0,)


def _cache_path() -> Path:
    return get_config_dir() / "update_check.json"


def _clear_update_cache() -> None:
    try:
        p = _cache_path()
        if p.exists():
            p.unlink()
    except Exception:
        pass


def check_for_update(force: bool = False) -> dict | None:
    """
    Cek apakah ada rilis lebih baru di GitHub Releases.
    Returns dict {current, latest, url} jika ada update, atau None jika sudah terbaru / gagal cek.
    """
    cache_file = _cache_path()
    now = time.time()

    if not force and cache_file.exists():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            if now - cached.get("checked_at", 0) < CHECK_TTL_SECONDS:
                latest = cached.get("latest", "")
                if latest and _parse_version(latest) > _parse_version(__version__):
                    return {
                        "current": __version__,
                        "latest": latest,
                        "url": cached.get("url", "https://github.com/zfchial/anicli-id/releases/latest"),
                    }
                return None
        except Exception:
            pass

    try:
        req = urllib.request.Request(
            REPO_API_LATEST,
            headers={"User-Agent": f"anicli-id/{__version__}"},
        )
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        latest = str(data.get("tag_name", "")).lstrip("vV").strip()
        html_url = data.get("html_url", "https://github.com/zfchial/anicli-id/releases/latest")

        if latest:
            try:
                cache_file.parent.mkdir(parents=True, exist_ok=True)
                cache_file.write_text(
                    json.dumps({"checked_at": now, "latest": latest, "url": html_url}),
                    encoding="utf-8",
                )
            except Exception:
                pass

            if _parse_version(latest) > _parse_version(__version__):
                return {"current": __version__, "latest": latest, "url": html_url}
    except Exception:
        return None

    return None


def _update_via_zip(root: Path) -> bool:
    print("Mengunduh versi terbaru dari GitHub...")
    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            zip_path = Path(tmpdir) / "anicli-id.zip"
            req = urllib.request.Request(
                REPO_ZIP_URL,
                headers={"User-Agent": f"anicli-id/{__version__}"},
            )
            with urllib.request.urlopen(req, timeout=30) as resp, open(zip_path, "wb") as out_f:
                shutil.copyfileobj(resp, out_f)

            if (root / "pyproject.toml").exists():
                extract_dir = Path(tmpdir) / "src"
                with zipfile.ZipFile(zip_path, "r") as zf:
                    zf.extractall(extract_dir)
                src_root = extract_dir / "anicli-id-main"
                if src_root.exists():
                    shutil.copytree(src_root / "anicli_id", root / "anicli_id", dirs_exist_ok=True)
                    for fname in ("pyproject.toml", "README.md", "install.bat", "install.sh"):
                        src_f = src_root / fname
                        if src_f.exists():
                            shutil.copy2(src_f, root / fname)
                    subprocess.run(
                        [sys.executable, "-m", "pip", "install", "--upgrade", "-e", str(root), "--quiet"]
                    )
                    return True

            res = subprocess.run(
                [sys.executable, "-m", "pip", "install", "--upgrade", "--force-reinstall", str(zip_path)]
            )
            return res.returncode == 0
    except Exception as e:
        print(f"[ERROR] Gagal mengupdate dari ZIP: {e}")
        return False


def _read_installed_version() -> str:
    try:
        out = subprocess.check_output(
            [sys.executable, "-c", "import anicli_id; print(anicli_id.__version__)"],
            text=True,
            timeout=10,
        ).strip()
        return out or __version__
    except Exception:
        return __version__


def run_update() -> bool:
    info = check_for_update(force=True)
    if info:
        print(f"Update tersedia: v{info['current']} -> v{info['latest']}")
    else:
        print(f"Memeriksa pembaruan (versi saat ini: v{__version__})...")

    root = _package_root()
    git_bin = shutil.which("git")
    ok = False

    if (root / ".git").exists() and git_bin:
        print(f"Mengupdate dari git ({root})...")
        status = subprocess.run(
            [git_bin, "-C", str(root), "status", "--porcelain"],
            capture_output=True,
            text=True,
        )
        if status.returncode == 0 and status.stdout.strip():
            print(
                "[PERINGATAN] Terdapat perubahan lokal yang belum di-commit. "
                "Update dibatalkan agar perubahan lokal tidak hilang."
            )
            print("Silakan commit atau stash perubahan lokal terlebih dahulu, lalu coba update lagi.")
            return False
        fetch = subprocess.run([git_bin, "-C", str(root), "fetch", "origin", "main", "--depth", "1"])
        if fetch.returncode == 0:
            reset = subprocess.run([git_bin, "-C", str(root), "reset", "--hard", "origin/main"])
            if reset.returncode == 0:
                subprocess.run(
                    [sys.executable, "-m", "pip", "install", "--upgrade", "-e", str(root), "--quiet"]
                )
                ok = True
        if not ok:
            print("Git update gagal, mencoba metode ZIP...")
            ok = _update_via_zip(root)
    else:
        ok = _update_via_zip(root)

    if ok:
        _clear_update_cache()
        new_ver = _read_installed_version()
        if new_ver != __version__:
            print(f"anicli-id berhasil di-update: v{__version__} -> v{new_ver}!")
            print("Silakan tutup dan buka ulang anicli-id agar versi baru aktif.")
        else:
            print(f"anicli-id sudah di versi terbaru (v{new_ver})!")
        return True

    print("[ERROR] Update gagal. Coba jalankan ulang install.bat / install.sh.")
    return False
