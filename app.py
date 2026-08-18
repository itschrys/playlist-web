import os
import re
import shutil
import threading
import uuid
import zipfile
from datetime import datetime, timedelta

import yt_dlp
from flask import Flask, request, jsonify, send_file, render_template

app = Flask(__name__)

BASE_DIR = os.path.join(os.getcwd(), "downloads")
os.makedirs(BASE_DIR, exist_ok=True)

# job_id -> job dict (guardado em memória; ok pra uso local/single-user)
JOBS = {}
JOBS_LOCK = threading.Lock()


def sanitize_name(name: str) -> str:
    """Remove caracteres inválidos para nomes de arquivo/pasta."""
    return re.sub(r'[\\/*?:"<>|]', "_", (name or "playlist")).strip() or "playlist"


def get_ffmpeg_location():
    ffmpeg_path = shutil.which("ffmpeg")
    ffprobe_path = shutil.which("ffprobe")
    if ffmpeg_path and ffprobe_path:
        return os.path.dirname(ffmpeg_path)

    # Fallback pro caminho de instalação via winget no Windows
    packages_dir = os.path.join(
        os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Packages"
    )
    if not os.path.isdir(packages_dir):
        return None

    for root, _dirs, files in os.walk(packages_dir):
        lower_files = {f.lower() for f in files}
        if "ffmpeg.exe" in lower_files and "ffprobe.exe" in lower_files:
            return root
    return None


@app.route("/")
def index():
    return render_template("index.html", ffmpeg_ok=get_ffmpeg_location() is not None)


@app.route("/api/playlist", methods=["POST"])
def load_playlist():
    url = (request.json or {}).get("url", "").strip()
    if not url:
        return jsonify({"error": "URL inválida."}), 400

    opts = {"quiet": True, "extract_flat": True, "skip_download": True}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except yt_dlp.utils.DownloadError as e:
        return jsonify({"error": f"Erro ao carregar playlist: {e}"}), 400
    except Exception as e:
        return jsonify({"error": f"Erro inesperado: {e}"}), 400

    if not info:
        return jsonify({"error": "Não foi possível obter informações da playlist."}), 400

    entries = info.get("entries") or [info]
    playlist_title = sanitize_name(info.get("title"))

    items = []
    for i, entry in enumerate(entries, start=1):
        if entry is None:
            continue
        item_url = (
            entry.get("webpage_url")
            or entry.get("original_url")
            or entry.get("url")
            or f"https://www.youtube.com/watch?v={entry.get('id', '')}"
        )
        if item_url and not item_url.startswith(("http://", "https://")):
            item_url = f"https://www.youtube.com/watch?v={item_url}"

        items.append(
            {
                "index": i,
                "id": entry.get("id", "") or str(i),
                "title": entry.get("title") or f"Vídeo {i}",
                "uploader": entry.get("uploader") or entry.get("channel") or "—",
                "duration": entry.get("duration"),
                "url": item_url,
            }
        )

    return jsonify({"playlist_title": playlist_title, "items": items})


def _run_job(job_id, items, fmt, playlist_title, use_subfolder):
    job = JOBS[job_id]

    if use_subfolder:
        dest = os.path.join(BASE_DIR, job_id, sanitize_name(playlist_title))
    else:
        dest = os.path.join(BASE_DIR, job_id)
    os.makedirs(dest, exist_ok=True)
    job["dest"] = dest

    ffmpeg_location = get_ffmpeg_location()
    done = 0

    for item in items:
        item_id = item["id"]
        with JOBS_LOCK:
            job["status"][item_id] = "baixando"

        postprocessors = [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3" if fmt == "mp3" else "wav",
                **({"preferredquality": "0"} if fmt == "mp3" else {}),
            }
        ]
        opts = {
            "format": "bestaudio/best",
            "outtmpl": f"{dest}/%(title)s.%(ext)s",
            "postprocessors": postprocessors,
            "quiet": True,
            "no_warnings": True,
            "ignoreerrors": False,
            "restrictfilenames": True,
        }
        if ffmpeg_location:
            opts["ffmpeg_location"] = ffmpeg_location

        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.download([item["url"]])
            with JOBS_LOCK:
                job["status"][item_id] = "concluido"
        except Exception as e:
            with JOBS_LOCK:
                job["status"][item_id] = "erro"
                job["errors"][item_id] = str(e)[:200]

        done += 1
        with JOBS_LOCK:
            job["done"] = done

    # Zipar tudo ao final
    zip_path = os.path.join(BASE_DIR, job_id, f"{sanitize_name(playlist_title)}.zip")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, _dirs, files in os.walk(dest):
            for f in files:
                fp = os.path.join(root, f)
                zf.write(fp, arcname=os.path.relpath(fp, dest))

    with JOBS_LOCK:
        job["zip_path"] = zip_path
        job["finished"] = True


@app.route("/api/download", methods=["POST"])
def start_download():
    data = request.json or {}
    items = data.get("items") or []
    fmt = "wav" if data.get("format") == "wav" else "mp3"
    playlist_title = sanitize_name(data.get("playlist_title"))
    use_subfolder = bool(data.get("use_subfolder", True))

    if not items:
        return jsonify({"error": "Nenhum item selecionado."}), 400

    job_id = uuid.uuid4().hex[:12]
    with JOBS_LOCK:
        JOBS[job_id] = {
            "status": {it["id"]: "pendente" for it in items},
            "errors": {},
            "total": len(items),
            "done": 0,
            "finished": False,
            "zip_path": None,
            "created": datetime.utcnow(),
        }

    t = threading.Thread(
        target=_run_job, args=(job_id, items, fmt, playlist_title, use_subfolder), daemon=True
    )
    t.start()

    return jsonify({"job_id": job_id})


@app.route("/api/status/<job_id>")
def job_status(job_id):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            return jsonify({"error": "Job não encontrado."}), 404
        return jsonify(
            {
                "status": job["status"],
                "errors": job["errors"],
                "total": job["total"],
                "done": job["done"],
                "finished": job["finished"],
                "zip_ready": job["zip_path"] is not None,
            }
        )


@app.route("/api/result/<job_id>")
def job_result(job_id):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
    if not job or not job.get("zip_path") or not os.path.exists(job["zip_path"]):
        return jsonify({"error": "Arquivo ainda não está pronto."}), 404
    return send_file(job["zip_path"], as_attachment=True)


def _cleanup_old_jobs():
    """Remove pastas de jobs com mais de 2h para não acumular lixo em disco."""
    cutoff = datetime.utcnow() - timedelta(hours=2)
    with JOBS_LOCK:
        old_ids = [jid for jid, j in JOBS.items() if j["created"] < cutoff]
        for jid in old_ids:
            JOBS.pop(jid, None)
            shutil.rmtree(os.path.join(BASE_DIR, jid), ignore_errors=True)
    threading.Timer(1800, _cleanup_old_jobs).start()


threading.Timer(1800, _cleanup_old_jobs).start()

if __name__ == "__main__":
    app.run(debug=True, port=int(os.environ.get("PORT", 5000)))
