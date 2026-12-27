"""
Self-updater untuk anicli-id (mendukung instalasi git clone maupun ZIP/pip).
"""

import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

REPO_ZIP_URL = "https://github.com/zfchial/anicli-id/archive/refs/heads/main.zip"


def _package_root() -> Path:
    return Path(__file__).resolve().parent.parent


def run_update() -> bool:
    root = _package_root()
    git_bin = shutil.which("git")

    if (root / ".git").exists() and git_bin:
        print(f"Mengupdate dari git ({root})...")
        pull = subprocess.run([git_bin, "-C", str(root), "pull", "--ff-only"])
        if pull.returncode != 0:
            print("[ERROR] git pull gagal. Pastikan tidak ada perubahan lokal yang bentrok.")
            return False

        pip_res = subprocess.run(
            [sys.executable, "-m", "pip", "install", "-e", str(root), "--no-deps", "--quiet"]
        )
        if pip_res.returncode != 0:
            print("[WARN] Source sudah ter-update, tapi reinstall metadata pip gagal.")
        print("anicli-id berhasil di-update!")
        return True

    print("Mengunduh versi terbaru dari GitHub...")
    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            zip_path = Path(tmpdir) / "anicli-id.zip"
            urllib.request.urlretrieve(REPO_ZIP_URL, zip_path)

            if (root / "pyproject.toml").exists():
                extract_dir = Path(tmpdir) / "src"
                with zipfile.ZipFile(zip_path, "r") as zf:
                    zf.extractall(extract_dir)
                src_root = extract_dir / "anicli-id-main"
                if src_root.exists():
                    shutil.copytree(src_root / "anicli_id", root / "anicli_id", dirs_exist_ok=True)
                    if (src_root / "pyproject.toml").exists():
                        shutil.copy2(src_root / "pyproject.toml", root / "pyproject.toml")
                    subprocess.run(
                        [sys.executable, "-m", "pip", "install", "-e", str(root), "--no-deps", "--quiet"]
                    )
                    print("anicli-id berhasil di-update!")
                    return True

            res = subprocess.run([sys.executable, "-m", "pip", "install", "--upgrade", str(zip_path)])
            if res.returncode == 0:
                print("anicli-id berhasil di-update!")
                return True
            return False
    except Exception as e:
        print(f"[ERROR] Gagal mengupdate anicli-id: {e}")
        return False
