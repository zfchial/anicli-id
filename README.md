# anicli-id

**Nonton anime subtitle Indonesia langsung dari terminal!**

CLI tool untuk streaming & download anime Sub Indo dari **Otakudesu** dan **Samehadaku** via **mpv** player.

![Python](https://img.shields.io/badge/Python-3.9+-blue.svg)
![License](https://img.shields.io/badge/License-MIT-green.svg)
![Version](https://img.shields.io/badge/Version-0.4.3-orange.svg)

## Fitur

- Multi-source: **Otakudesu (default)** + Samehadaku + Muse Indonesia
- Browse **Ongoing / Rilisan Terbaru** (`anicli-id -o`) & **Browse berdasarkan Genre** (`anicli-id -g` / `anicli-id -g action`)
- **Lanjut Nonton** (watch history otomatis tersimpan, `anicli-id -c`)
- **Navigasi episode tanpa ulang** (`n` next, `p` prev, `m` ganti mirror, `d` download, `e` pilih episode lain, `a` ganti anime)
- Auto-play kualitas default (bisa diatur di menu Pengaturan) + fallback `mpv + yt-dlp`
- Download episode (`yt-dlp` / `curl` / `wget`)
- Marathon mode — auto-play episode berurutan
- Self-update 1 perintah (`anicli-id --update`) & **Error Solver + Doctor** (`anicli-id --doctor`)
- Discord Rich Presence otomatis
- Tampilan CLI dengan Rich

## Instalasi

### Linux & macOS

**Cara cepat (1 baris):**

```bash
curl -fsSL https://raw.githubusercontent.com/zfchial/anicli-id/main/install.sh | bash
```

Script ini otomatis memasang `mpv`, `python3`, `git` (mendukung `apt`, `pacman`, `dnf`, `zypper`, `apk`, dan `brew` di macOS), membuat virtual environment terisolasi (bebas error PEP 668), memasang `yt-dlp`, serta membuat perintah `anicli-id` di `~/.local/bin`.

**Alternatif dengan `pipx` / `uv`** (pastikan `mpv` sudah terpasang):

```bash
pipx install git+https://github.com/zfchial/anicli-id.git
# atau
uv tool install git+https://github.com/zfchial/anicli-id.git
```

**Cara manual:**

```bash
# 1. Install mpv
sudo apt install mpv          # Debian/Ubuntu
sudo pacman -S mpv            # Arch
sudo dnf install mpv          # Fedora
brew install mpv              # macOS

# 2. Clone & install di virtual environment
git clone https://github.com/zfchial/anicli-id.git
cd anicli-id
python3 -m venv .venv
.venv/bin/pip install -e . yt-dlp
```

### Windows

**Cara cepat (1x klik):** download `install.bat` dari halaman [Releases terbaru](https://github.com/zfchial/anicli-id/releases/latest) (atau langsung [install.bat](https://github.com/zfchial/anicli-id/releases/latest/download/install.bat)), letakkan di folder mana pun, lalu double-click. Script otomatis memasang Python 3.9+, Git, mpv, yt-dlp, mengunduh source, membuat virtual environment, dan membuat shortcut `anicli-id.bat` di Desktop.

Catatan: klik "Ya" jika muncul UAC, dan "More info → Run anyway" jika SmartScreen memperingatkan file .bat. Python otomatis diunduh lewat winget, atau langsung dari python.org jika winget tidak tersedia.

**Cara manual:**

```powershell
# 1. Install Python 3.9+ dari python.org (centang "Add to PATH")

# 2. Install mpv (pilih salah satu):
#    - Download dari https://mpv.io/installation/ lalu tambah ke PATH
#    - Atau via Chocolatey:
choco install mpv
#    - Atau via Scoop:
scoop install mpv

# 3. (Opsional) Install yt-dlp
pip install yt-dlp

# 4. Clone & install
git clone https://github.com/zfchial/anicli-id.git
cd anicli-id
pip install -e .
```

### macOS

Gunakan installer 1 baris pada bagian **Linux & macOS** di atas (menggunakan Homebrew secara otomatis).

## Cara Pakai

### Mode Interaktif

```bash
anicli-id
```

Menu Utama: Cari judul (default Otakudesu) · Browse Ongoing · Browse Genre · Lanjut Nonton · Pengaturan · Update

### Quick Mode

```bash
anicli-id "frieren"                  # Play episode terbaru
anicli-id "frieren" -e 10            # Play episode 10
anicli-id "frieren" -d -e 10         # Download episode 10
anicli-id "frieren" -d -e 5 -q 480p  # Download 480p
anicli-id -o                         # Browse anime ongoing terbaru
anicli-id -g                         # Browse anime berdasarkan genre
anicli-id -g action                  # Langsung buka genre Action
anicli-id -c                         # Lanjut nonton dari riwayat
anicli-id --update                   # Update anicli-id ke versi terbaru
anicli-id --doctor                   # Cek koneksi, mpv, yt-dlp & diagnosis error
```

### Navigasi Episode

Setelah selesai menonton/download satu episode, kamu bisa langsung pindah tanpa mengulang dari awal:

- `n` — Next episode
- `p` — Previous episode
- `m` — Ganti mirror / kualitas untuk episode ini
- `d` — Download episode ini
- `e` — Pilih episode lain / Marathon
- `a` — Ganti anime dari hasil pencarian/ongoing
- `0` — Kembali ke Menu Utama
- `q` — Keluar

### Opsi CLI

| Flag | Fungsi |
|------|--------|
| `-e`, `--episode` | Nomor episode |
| `-o`, `--ongoing` | Browse daftar anime ongoing terbaru |
| `-g`, `--genre [GENRE]` | Browse anime berdasarkan genre (opsional: nama/slug genre) |
| `-c`, `--continue` | Lanjut nonton dari riwayat tontonan |
| `-d`, `--download` | Download mode |
| `-q`, `--quality` | Kualitas: 360p / 480p / 720p / 1080p / best |
| `-s`, `--source` | Source: otakudesu (default) / samehadaku / muse_indonesia / all |
| `-m`, `--marathon` | Marathon mode (auto-play) |
| `--update` | Update `anicli-id` ke versi terbaru |
| `--doctor` | Cek kesehatan sistem (Python, mpv, yt-dlp, koneksi Otakudesu) |
| `-v`, `--version` | Tampilkan versi |

## Dependencies

| Package | Versi | Fungsi |
|---------|-------|--------|
| `requests` | >= 2.31 | HTTP requests |
| `beautifulsoup4` | >= 4.12 | HTML parsing |
| `rich` | >= 13.0 | Tampilan terminal |
| `mpv` | - | Video player (external) |
| `yt-dlp` | - | Opsional, fallback downloader |

## Struktur

```
anicli-id/
├── anicli_id/
│   ├── __init__.py
│   ├── __main__.py       # Entry point + argparse
│   ├── cli.py            # Interface, menu utama & navigasi episode
│   ├── player.py         # mpv/yt-dlp playback & download
│   ├── rpc.py            # Discord Rich Presence
│   ├── sources.py        # Multi-source abstraction
│   ├── storage.py        # Watch history & preferensi lokal
│   ├── updater.py        # Self-updater (git / ZIP)
│   └── scrapers/
│       ├── __init__.py   # Source registry
│       ├── otakudesu.py  # Otakudesu scraper
│       ├── samehadaku.py # Samehadaku scraper
│       └── muse_indonesia.py
├── install.bat
├── install.sh
├── pyproject.toml
└── README.md
```

## Disclaimer

Tool ini hanya untuk penggunaan pribadi. Dukung official release anime dengan menonton dari platform resmi!

## License

MIT License
