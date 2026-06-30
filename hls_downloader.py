#!/usr/bin/env python3
"""
hls_downloader — télécharge une vidéo en .mp4.

Trois cas gérés automatiquement selon l'URL :
  - video.sibnet.ru        -> extracteur direct (sans yt-dlp ni ffmpeg)
  - anime-sama.fr / .to     -> lit episodes.js, télécharge le(s) épisode(s)
  - tout le reste (m3u8...)  -> délégué à yt-dlp

Plusieurs épisodes en parallèle avec --jobs (défaut : 3).

Exemples :
  python hls_downloader.py "https://video.sibnet.ru/shell.php?videoid=4543737"
  python hls_downloader.py "https://anime-sama.fr/catalogue/<titre>/saison1/vostfr/"
  python hls_downloader.py "URL_DE_LA_SAISON" --episode 1-12
  python hls_downloader.py "URL_DE_LA_SAISON" --episode 1-12 --jobs 4 -o "D:\\Anime\\"
"""

import argparse
import re
import shutil
import subprocess
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin, urlparse

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
SIBNET_REFERER = "https://video.sibnet.ru/"


def get(url, referer=None):
    """Récupère une page en texte (gère utf-8 / cp1251)."""
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    if referer:
        req.add_header("Referer", referer)
    raw = urllib.request.urlopen(req, timeout=30).read()
    for enc in ("utf-8", "cp1251", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    return raw.decode("utf-8", "replace")


def safe_name(name):
    return re.sub(r'[\\/:*?"<>|]+', "_", name).strip(" .")[:150] or "video"


# ---------------------------------------------------------------- yt-dlp

def download_ytdlp(url, output, quiet=False):
    """Télécharge un flux HLS / une page vidéo via yt-dlp."""
    base = ["yt-dlp"] if shutil.which("yt-dlp") else [sys.executable, "-m", "yt_dlp"]
    cmd = base + ["--merge-output-format", "mp4", "-o", output or "%(title)s.%(ext)s"]
    if quiet:
        cmd += ["--no-progress", "-q"]
    cmd += [url]
    try:
        return subprocess.run(cmd).returncode
    except FileNotFoundError:
        print("yt-dlp introuvable. Installe-le : python -m pip install -U yt-dlp",
              file=sys.stderr)
        return 1


# ---------------------------------------------------------------- Sibnet

def download_sibnet(url, output, quiet=False):
    """Télécharge une vidéo Sibnet (le .mp4 est caché dans le JS du lecteur)."""
    html = get(url, referer=SIBNET_REFERER)
    m = (re.search(r'player\.src\(\s*\[\s*\{\s*src\s*:\s*["\']([^"\']+)', html)
         or re.search(r'src\s*:\s*["\']([^"\']+\.mp4[^"\']*)', html)
         or re.search(r'["\'](/v/[^"\']+\.mp4[^"\']*)["\']', html))
    if not m:
        print("  Sibnet : vidéo introuvable dans la page.", file=sys.stderr)
        return 1
    video = urljoin(url, m.group(1))

    if output:
        dest = Path(output)
    else:
        t = re.search(r"<title>(.*?)</title>", html, re.S | re.I)
        vid = re.search(r"videoid=(\d+)", url)
        name = (re.sub(r"\s*-\s*Sibnet.*$", "", t.group(1), flags=re.I).strip()
                if t else (f"sibnet_{vid.group(1)}" if vid else "video"))
        dest = Path(safe_name(name) + ".mp4")

    if not quiet:
        print(f"  {video}\n  -> {dest}", file=sys.stderr)
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(video, headers={"User-Agent": UA,
                                                 "Referer": SIBNET_REFERER})
    with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            buf = r.read(262144)
            if not buf:
                break
            f.write(buf)
            done += len(buf)
            if not quiet:
                pct = f"{done * 100 // total:3d}%" if total else ""
                print(f"\r  {done / 1e6:6.1f} Mo {pct}", end="", file=sys.stderr)
    if not quiet:
        print(file=sys.stderr)
    return 0


def download_one(target, dest, quiet):
    """Aiguille une URL d'épisode vers le bon téléchargeur."""
    if "sibnet.ru" in target:
        return download_sibnet(target, dest, quiet=quiet)
    return download_ytdlp(target, dest, quiet=quiet)


# ---------------------------------------------------------------- anime-sama

def episode_list(spec, nb):
    """'1' / '1-12' / '1,3,7' / 'all' -> liste triée d'entiers dans 1..nb."""
    spec = (spec or "").strip().lower()
    if spec in ("all", "tout"):
        return list(range(1, nb + 1))
    out = set()
    for part in spec.split(","):
        part = part.strip()
        if "-" in part:
            lo, _, hi = part.partition("-")
            if lo.isdigit() and hi.isdigit():
                a, b = sorted((int(lo), int(hi)))
                out.update(range(a, b + 1))
        elif part.isdigit():
            out.add(int(part))
    return sorted(e for e in out if 1 <= e <= nb)


def download_anime_sama(url, episode, player, output, jobs):
    base = url.split("#")[0].split("?")[0]
    if not base.endswith("/"):
        base += "/"
    js = get(urljoin(base, "episodes.js"), referer=base)

    players = {}
    for m in re.finditer(r'(eps\w+)\s*=\s*\[(.*?)\]', js, re.S):
        urls = re.findall(r'["\'](https?://[^"\']+)["\']', m.group(2))
        if urls:
            players[m.group(1)] = urls
    if not players:
        print("Aucun épisode trouvé dans episodes.js.", file=sys.stderr)
        return 1

    nb = max(len(v) for v in players.values())
    sibnet = [n for n, u in players.items() if any("sibnet.ru" in x for x in u)]

    # Pas d'épisode demandé -> on liste
    if not episode:
        print(f"{nb} épisode(s) trouvé(s).", file=sys.stderr)
        for n, u in players.items():
            print(f"  {n:8} {len(u):>3} ep.  {'(Sibnet)' if n in sibnet else ''}",
                  file=sys.stderr)
        print("Relance avec --episode 1   (ou 1-12, 1,3,7, all)", file=sys.stderr)
        return 0

    name = player or (sibnet[0] if sibnet else next(iter(players)))
    if name not in players:
        print(f"Lecteur '{name}' inconnu. Dispo : {', '.join(players)}", file=sys.stderr)
        return 1
    urls = players[name]
    eps = episode_list(episode, len(urls))
    if not eps:
        print(f"Épisode(s) hors plage (1..{len(urls)}).", file=sys.stderr)
        return 1

    parts = [p for p in urlparse(base).path.split("/") if p]
    title = safe_name("_".join(parts[1:3]) if len(parts) >= 3 else "anime-sama")
    folder = (Path(output) if output and (output.endswith(("/", "\\"))
              or Path(output).is_dir()) else None)

    # (épisode, url, destination)
    plan = []
    for ep in eps:
        if len(eps) == 1 and output and folder is None:
            dest = output
        else:
            dest = str((folder or Path(".")) / f"{title}_ep{ep:02d}.mp4")
        plan.append((ep, urls[ep - 1], dest))

    jobs = max(1, min(jobs, len(plan)))
    quiet = jobs > 1

    def task(item):
        ep, target, dest = item
        print(f"[ep {ep}] début -> {dest}", file=sys.stderr)
        rc = download_one(target, dest, quiet)
        print(f"[ep {ep}] {'terminé' if rc == 0 else 'ÉCHEC'}", file=sys.stderr)
        return ep, rc

    print(f"Lecteur {name} — {len(plan)} épisode(s), {jobs} en parallèle.\n",
          file=sys.stderr)
    failures = []
    if jobs > 1:
        with ThreadPoolExecutor(max_workers=jobs) as ex:
            for ep, rc in ex.map(task, plan):
                if rc:
                    failures.append(ep)
    else:
        for item in plan:
            ep, rc = task(item)
            if rc:
                failures.append(ep)

    if failures:
        print(f"\nÉchec sur : {', '.join(map(str, sorted(failures)))} "
              f"({len(failures)}/{len(plan)}).", file=sys.stderr)
        return 1
    print(f"\nTerminé : {len(plan)} épisode(s).", file=sys.stderr)
    return 0


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description="Télécharge une vidéo en .mp4.")
    ap.add_argument("url", help="URL Sibnet, anime-sama, ou flux m3u8 / page vidéo")
    ap.add_argument("-o", "--output",
                    help="fichier de sortie, ou dossier si plusieurs épisodes")
    ap.add_argument("--episode", help="anime-sama : 1 | 1-12 | 1,3,7 | all")
    ap.add_argument("--player", help="anime-sama : lecteur a utiliser (eps1, eps2...)")
    ap.add_argument("--jobs", type=int, default=3,
                    help="episodes telecharges en parallele (defaut : 3)")
    a = ap.parse_args()

    host = (urlparse(a.url).netloc or "").lower()
    try:
        if "anime-sama" in host:
            return download_anime_sama(a.url, a.episode, a.player, a.output, a.jobs)
        if "sibnet.ru" in host:
            return download_sibnet(a.url, a.output)
        return download_ytdlp(a.url, a.output)
    except KeyboardInterrupt:
        print("\nInterrompu.", file=sys.stderr)
        return 130
    except Exception as e:
        print(f"Erreur : {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
