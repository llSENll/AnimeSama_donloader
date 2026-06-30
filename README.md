# hls_downloader

Un script Python en ligne de commande pour télécharger une vidéo et l'enregistrer en `.mp4`. Il gère trois cas : les flux HLS/m3u8, l'hébergeur Sibnet, et le site anime-sama.

Pour les flux HLS génériques, c'est un wrapper autour de [yt-dlp](https://github.com/yt-dlp/yt-dlp) et [ffmpeg](https://ffmpeg.org/). Pour Sibnet et anime-sama, il utilise un extracteur dédié qui n'a besoin ni de yt-dlp ni de ffmpeg.

## Fonctions

- Téléchargement d'un flux HLS/m3u8 ou d'une page vidéo, fusionné en un seul `.mp4`.
- Extracteur Sibnet (`video.sibnet.ru`) qui ajoute le `Referer` requis — là où yt-dlp renvoie souvent une erreur 403.
- Détection automatique d'un lecteur Sibnet intégré dans une page tierce (iframe présent dans le HTML).
- Support anime-sama : lecture du fichier `episodes.js`, liste des épisodes et des lecteurs, téléchargement d'un épisode, d'une plage, d'une liste ou de toute la saison.
- Choix de la qualité, extraction audio seule, en-têtes HTTP et cookies personnalisés.

## Prérequis

- Python 3.7 ou plus récent.
- yt-dlp et ffmpeg, uniquement pour les flux HLS et les hébergeurs autres que Sibnet.

Le mode Sibnet (y compris via anime-sama) fonctionne avec la bibliothèque standard de Python seule.

## Installation

Récupère le script :

```
git clone https://github.com/<ton-compte>/hls_downloader.git
cd hls_downloader
```

Installe yt-dlp et ffmpeg si tu en as besoin.

Windows :

```
python -m pip install -U yt-dlp
winget install Gyan.FFmpeg
```

Sans pip, yt-dlp existe en exécutable autonome : `winget install yt-dlp.yt-dlp`. Après l'installation de ffmpeg, ferme et rouvre le terminal pour rafraîchir le `PATH`.

macOS :

```
brew install yt-dlp ffmpeg
```

Linux :

```
python3 -m pip install -U yt-dlp
sudo apt install ffmpeg
```

Vérifie :

```
yt-dlp --version
ffmpeg -version
```

## Utilisation

### Flux HLS / m3u8

```
python hls_downloader.py "https://exemple.com/stream/master.m3u8"
python hls_downloader.py "https://exemple.com/video" -o ma_video.mp4
python hls_downloader.py "URL" -q 720
python hls_downloader.py "URL" --list-formats
python hls_downloader.py "URL" --audio-only
```

Pour un flux protégé par un `Referer` :

```
python hls_downloader.py "URL" --referer "https://exemple.com/"
```

### Sibnet

Donne l'URL Sibnet directe :

```
python hls_downloader.py "https://video.sibnet.ru/shell.php?videoid=4543737" -o ep1.mp4
```

Si tu passes une page tierce qui intègre un lecteur Sibnet dans son HTML, le script le détecte tout seul.

### anime-sama

Donne l'URL de la saison, sans `--episode`, pour lister les épisodes et les lecteurs disponibles :

```
python hls_downloader.py "https://anime-sama.fr/catalogue/<titre>/saison1/vostfr/"
```

Puis télécharge. `--episode` accepte un numéro, une plage, une liste ou `all` :

```
python hls_downloader.py "URL_DE_LA_SAISON" --episode 1
python hls_downloader.py "URL_DE_LA_SAISON" --episode 1-12
python hls_downloader.py "URL_DE_LA_SAISON" --episode 1,3,7
python hls_downloader.py "URL_DE_LA_SAISON" --episode 1-3,8,10-12
python hls_downloader.py "URL_DE_LA_SAISON" --episode all
```

Pour ranger les fichiers dans un dossier (le `\` ou `/` final compte) :

```
python hls_downloader.py "URL_DE_LA_SAISON" --episode 1-12 -o "D:\Anime\Titre\"
```

Le lecteur Sibnet est choisi automatiquement quand il existe. Pour en forcer un autre, utilise `--player` (par exemple `--player eps2`).

## Options

| Option | Rôle |
|--------|------|
| `-o`, `--output` | Fichier de sortie, ou dossier si plusieurs épisodes |
| `-q`, `--quality` | `best` (défaut) ou une hauteur max : 1080, 720, 480 |
| `--audio-only` | Extraire l'audio en mp3 |
| `--episode` | anime-sama : `1`, `1-12`, `1,3,7`, `1-3,8`, `all` |
| `--player` | anime-sama : lecteur à utiliser (`eps1`, `eps2`, ...) |
| `--referer` | En-tête Referer |
| `--user-agent` | User-Agent personnalisé |
| `-H`, `--header` | En-tête HTTP additionnel `'Clé: Valeur'` (répétable) |
| `--cookies` | Fichier de cookies au format Netscape |
| `--cookies-from-browser` | Cookies d'un navigateur : chrome, firefox, edge |
| `--concurrent` | Segments téléchargés en parallèle (défaut : 4) |
| `--list-formats` | Lister les formats / épisodes sans télécharger |
| `--use-ytdlp` | Forcer yt-dlp (ignore Sibnet et anime-sama) |
| `--no-sibnet-scan` | Ne pas analyser les pages tierces pour un embed Sibnet |
| `--extra` | Arguments bruts passés à yt-dlp (à mettre en dernier) |

## Comment marche le mode anime-sama

anime-sama n'écrit pas l'iframe du lecteur dans le HTML de la page. Il charge un fichier `episodes.js` dans le dossier de la saison, qui définit une liste d'URL par hébergeur (`eps1`, `eps2`, ...), un élément par épisode. Le script récupère ce fichier, lit les listes, repère celles qui pointent vers Sibnet, et résout l'URL de l'épisode demandé.

Pour les liens Sibnet, il télécharge directement le `.mp4`. Pour les autres hébergeurs, il passe le lien à yt-dlp.

## Limites

La détection d'embed Sibnet sur une page tierce lit le HTML brut. Si un site injecte son lecteur en JavaScript, le lien n'apparaît pas dans le HTML et le script ne le voit pas. Dans ce cas, récupère l'URL du lecteur à la main (clic droit sur la vidéo, « copier l'adresse de la vidéo ») et passe-la au script.

anime-sama est derrière Cloudflare. Si `episodes.js` est refusé, le script l'indique. Tu peux alors copier l'URL du lecteur à la main, ou utiliser `--use-ytdlp` avec `--cookies-from-browser`.

Le format de `episodes.js` dépend du site. S'il change, le parsing peut être à adapter.

## Note

Cet outil est destiné à un usage personnel. Le téléchargement de contenu dépend des droits sur ce contenu et des conditions d'utilisation du site concerné. Vérifie que tu as le droit de télécharger ce que tu récupères.
