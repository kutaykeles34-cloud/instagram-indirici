"""
Instagram Video İndirici
------------------------
Instagram gönderi / reels / IGTV linkinden videonun yüklendiği tüm kalite
seçeneklerini (4K, 2K, 1080p, 720p, 480p, 360p ...) listeler ve seçilen
kalitede MP4 olarak indirir.

Çalıştırma:  python app.py   ->  http://127.0.0.1:5000
"""

import os
import re
import shutil
import tempfile
import threading
import time
from collections import defaultdict, deque

import imageio_ffmpeg
import yt_dlp
from flask import Flask, jsonify, render_template, request, send_file, after_this_request

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
COOKIE_FILE = os.path.join(BASE_DIR, "cookies.txt")  # isteğe bağlı (özel/giriş isteyen videolar için)

# Sunucuda dosya yerine ortam değişkeniyle de çerez verilebilir (IG_COOKIES = cookies.txt içeriği)
if os.environ.get("IG_COOKIES") and not os.path.isfile(COOKIE_FILE):
    COOKIE_FILE = os.path.join(tempfile.gettempdir(), "ig_cookies.txt")
    with open(COOKIE_FILE, "w", encoding="utf-8") as fh:
        fh.write(os.environ["IG_COOKIES"].replace("\\n", "\n").replace("\\t", "\t"))

# Basit hız sınırı: aynı IP dakikada en fazla RATE_LIMIT istek (varsayılan 20)
RATE_LIMIT = int(os.environ.get("RATE_LIMIT", "20"))
DOWNLOAD_RATE_LIMIT = int(os.environ.get("DOWNLOAD_RATE_LIMIT", "40"))  # toplu indirme için
_hits = defaultdict(deque)
_hits_lock = threading.Lock()


def client_ip():
    fwd = request.headers.get("X-Forwarded-For", "")
    return fwd.split(",")[0].strip() or request.remote_addr or "?"


@app.before_request
def rate_limit():
    if not request.path.startswith("/api/"):
        return None
    now, ip = time.time(), client_ip()
    is_dl = request.path.startswith("/api/download")
    limit = DOWNLOAD_RATE_LIMIT if is_dl else RATE_LIMIT
    with _hits_lock:
        q = _hits[(ip, is_dl)]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= limit:
            return jsonify(error="Çok fazla istek gönderdiniz, lütfen 1 dakika sonra tekrar deneyin."), 429
        q.append(now)
    return None
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()              # ffmpeg otomatik gelir, ayrıca kurmaya gerek yok

INSTAGRAM_RE = re.compile(r"^https?://([\w-]+\.)?(instagram\.com|instagr\.am)/", re.I)
URL_IN_TEXT_RE = re.compile(r"https?://\S+", re.I)
TIKTOK_RE = re.compile(r"^https?://([\w-]+\.)?tiktok\.com/", re.I)


TIKTOK_PROFILE_RE = re.compile(r"^https?://(?:www\.|m\.)?tiktok\.com/@([\w.\-]+)/?$", re.I)
PROFILE_PAGE = 30


def is_supported(url):
    return bool(INSTAGRAM_RE.match(url) or TIKTOK_RE.match(url))
MEDIA_RE = re.compile(r"/(?:(?!share/)[\w.]+/)?(p|reel|reels|tv)/([\w-]+)", re.I)
SHORTCODE_IN_HTML_RE = re.compile(r"instagram\.com/(?:[\w.]+/)?(p|reel|reels|tv)/([\w-]{5,})", re.I)


def resolve_share(url):
    """instagram.com/share/... linkini gerçek gönderi linkine çevirir."""
    import urllib.request
    from urllib.parse import parse_qs, unquote, urlparse

    uas = [
        "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
        "(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0 Safari/537.36",
    ]
    opener = urllib.request.build_opener()
    if os.path.isfile(COOKIE_FILE):
        import http.cookiejar
        jar = http.cookiejar.MozillaCookieJar(COOKIE_FILE)
        try:
            jar.load(ignore_discard=True, ignore_expires=True)
            opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        except Exception:
            pass
    for ua in uas:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept-Language": "tr,en;q=0.8"})
            with opener.open(req, timeout=15) as resp:
                final = resp.geturl()
                body = resp.read(400_000).decode("utf-8", "ignore")
        except Exception as e:  # noqa
            app.logger.warning("share link çözülemedi (%s): %s", ua[:20], e)
            continue
        if "/share/" not in final and MEDIA_RE.search(urlparse(final).path):
            return final
        nxt = parse_qs(urlparse(final).query).get("next")  # giriş sayfasına düştüyse
        if nxt and MEDIA_RE.search(unquote(nxt[0])):
            return "https://www.instagram.com" + unquote(nxt[0])
        m = SHORTCODE_IN_HTML_RE.search(body)  # sayfa içindeki og:url / canonical
        if m:
            return f"https://www.instagram.com/{m.group(1)}/{m.group(2)}/"
    return None


def normalize_url(raw):
    """Telefondan kopyalanan her türlü linki temiz bir gönderi linkine çevirir.
    Örn: instagram.com/share/reel/XYZ, ...?igsh=..., m.instagram.com, kullanıcı/reel/ID,
    ya da 'Şu videoya bak: https://...' gibi metin içindeki linkler."""
    raw = (raw or "").strip()
    m = URL_IN_TEXT_RE.search(raw)
    if m:
        raw = m.group(0).rstrip(".,;)")
    if TIKTOK_RE.match(raw):
        return raw.split("?")[0]  # vm.tiktok.com kısa linkleri dahil, yt-dlp çözer
    if not INSTAGRAM_RE.match(raw):
        return None

    # /share/ linkleri (telefon uygulaması bunları verir) gerçek video kodunu içermez,
    # Instagram'ın yönlendirmesini takip edip gerçek linki bulmamız gerekir.
    if re.search(r"/share/", raw, re.I):
        resolved = resolve_share(raw)
        if not resolved:
            return raw  # çözülemedi, yt-dlp kendisi denesin
        raw = resolved

    m = MEDIA_RE.search(raw.split("?")[0])
    if m:
        kind = {"reels": "reel"}.get(m.group(1).lower(), m.group(1).lower())
        return f"https://www.instagram.com/{kind}/{m.group(2)}/"
    return raw.split("?")[0]


def ydl_opts(extra=None):
    opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": False,
        "ffmpeg_location": FFMPEG,
        "socket_timeout": 30,
        "max_filesize": int(os.environ.get("MAX_FILESIZE_MB", "1024")) * 1024 * 1024,
    }
    if os.path.isfile(COOKIE_FILE):
        opts["cookiefile"] = COOKIE_FILE
    if extra:
        opts.update(extra)
    return opts


def quality_label(short_side):
    """Videonun kısa kenarına göre etiket (dikey 1080x1920 video = 1080p)."""
    if short_side >= 2160:
        return "4K"
    if short_side >= 1440:
        return "2K"
    return f"{short_side}p"


def build_qualities(entry):
    """Bir video için kalite listesini çıkarır: her çözünürlükten en iyi format."""
    best_per_res = {}
    for f in entry.get("formats") or []:
        w, h = f.get("width"), f.get("height")
        if not h or f.get("vcodec") == "none":
            continue
        note = f"{f.get('format_id', '')} {f.get('format_note') or ''}".lower()
        if "watermark" in note or f.get("format_id") == "download":
            continue  # TikTok filigranlı sürüm -> asla sunma
        short = min(w, h) if w else h
        vc = (f.get("vcodec") or "").lower()
        h264 = 1 if vc.startswith(("h264", "avc")) else 0
        score = (h264, f.get("tbr") or 0, f.get("filesize") or f.get("filesize_approx") or 0)
        best_per_res.setdefault(short, []).append({
                "format_id": f["format_id"],
                "has_audio": f.get("acodec") not in (None, "none"),
                "width": w,
                "height": h,
                "size": f.get("filesize") or f.get("filesize_approx"),
                "codec": "" if h264 else ("HEVC" if vc.startswith(("h265", "hev", "bytevc")) else ""),
                "_score": score,
            })

    # Tek formatlı (format listesi olmayan) videolar
    if not best_per_res and entry.get("url") and entry.get("height"):
        w, h = entry.get("width"), entry["height"]
        short = min(w, h) if w else h
        best_per_res[short] = [{"format_id": entry.get("format_id") or "best", "has_audio": True,
                                "width": w, "height": h, "size": entry.get("filesize"), "_score": 0}]

    has_audio_track = any(
        f.get("vcodec") == "none" and f.get("acodec") not in (None, "none")
        for f in entry.get("formats") or []
    )

    result = []
    for short in sorted(best_per_res, reverse=True):
        cands = sorted(best_per_res[short], key=lambda c: c["_score"], reverse=True)
        q = cands[0]

        def fmt_of(c):
            if c["has_audio"] or not has_audio_track:
                return c["format_id"]
            return f'{c["format_id"]}+bestaudio/{c["format_id"]}'
        # "|" ile ayrılmış yedekler: ilki bozuk/boş gelirse sıradaki denenir (TikTok CDN için)
        fmt = "|".join(fmt_of(c) for c in cands[:4])
        result.append({
            "label": quality_label(short),
            "resolution": f'{q["width"]}x{q["height"]}' if q["width"] else f'{q["height"]}p',
            "format": fmt,
            "size": q["size"],
            "codec": q.get("codec", ""),
        })
    return result, has_audio_track


def list_profile(url, start):
    """TikTok hesabındaki videoları sayfa sayfa listeler (hızlı, video indirmeden)."""
    opts = ydl_opts({
        "extract_flat": True,
        "playliststart": start,
        "playlistend": start + PROFILE_PAGE,  # 1 fazlası: devamı var mı anlamak için
    })
    with yt_dlp.YoutubeDL(opts) as ydl:
        data = ydl.extract_info(url, download=False)
    raw = [e for e in (data.get("entries") or []) if e]
    has_more = len(raw) > PROFILE_PAGE
    videos = []
    for e in raw[:PROFILE_PAGE]:
        link = e.get("url") or e.get("webpage_url") or ""
        if "/photo/" in link:  # fotoğraf slaytları video değil
            continue
        thumbs = e.get("thumbnails") or []
        cover = next((t["url"] for t in thumbs if t.get("id") == "cover"), None) \
            or (thumbs[0]["url"] if thumbs else e.get("thumbnail"))
        videos.append({
            "id": e.get("id"),
            "url": link,
            "title": (e.get("title") or e.get("description") or "").strip()[:100],
            "duration": e.get("duration"),
            "thumbnail": cover,
            "views": e.get("view_count"),
        })
    first = raw[0] if raw else {}
    return {
        "username": TIKTOK_PROFILE_RE.match(url).group(1),
        "name": first.get("channel") or data.get("title") or "",
        "videos": videos,
        "next": start + PROFILE_PAGE if has_more else None,
    }


@app.post("/api/profile")
def profile():
    body = request.json or {}
    url = normalize_url(body.get("url", ""))
    start = max(1, int(body.get("start") or 1))
    if not url or not TIKTOK_PROFILE_RE.match(url):
        return jsonify(error="Geçerli bir TikTok hesap linki girin (örn. tiktok.com/@kullaniciadi)."), 400
    try:
        return jsonify(list_profile(url, start))
    except yt_dlp.utils.DownloadError as e:
        app.logger.warning("profil hatası %s: %s", url, e)
        m = str(e).lower()
        if "private" in m:
            return jsonify(error="Bu hesap gizli. Sadece herkese açık hesaplar listelenebilir."), 400
        if "not found" in m or "404" in m or "unable to extract" in m and "user" in m:
            return jsonify(error="Hesap bulunamadı. Kullanıcı adını kontrol edin."), 400
        return jsonify(error="TikTok şu an hesap listesini vermedi. Birkaç saniye sonra tekrar deneyin."), 400


@app.get("/health")
def health():
    return "ok"


@app.route("/")
def index():
    return render_template("index.html")


@app.post("/api/info")
def info():
    url = normalize_url((request.json or {}).get("url", ""))
    if not url:
        return jsonify(error="Lütfen geçerli bir Instagram veya TikTok linki girin."), 400
    if TIKTOK_PROFILE_RE.match(url):
        return jsonify(profile=True, url=url)
    try:
        with yt_dlp.YoutubeDL(ydl_opts()) as ydl:
            data = ydl.extract_info(url, download=False)
    except yt_dlp.utils.DownloadError as e:
        msg = str(e).lower()
        tiktok = bool(TIKTOK_RE.match(url))
        if tiktok and ("private" in msg or "status code 10216" in msg):
            msg = "Bu TikTok videosu gizli. Sadece herkese açık videolar indirilebilir."
        elif tiktok and ("unable to find video" in msg or "404" in msg or "not available" in msg):
            msg = "TikTok videosu bulunamadı. Video silinmiş olabilir, linki kontrol edin."
        elif tiktok:
            msg = "TikTok şu an bu videoyu vermedi. Birkaç saniye sonra tekrar deneyin."
        elif "login" in msg or "cookie" in msg or "rate" in msg or "empty media" in msg:
            msg = ("Instagram bu video için giriş istiyor. Video gizli bir hesaba ait olabilir "
                   "ya da Instagram sunucuyu geçici olarak engelliyor olabilir. Biraz sonra tekrar deneyin.")
        else:
            msg = "Video bilgisi alınamadı. Linki kontrol edip tekrar deneyin."
        app.logger.warning("info hatası %s: %s", url, e)
        return jsonify(error=msg), 400

    # Carousel (çoklu gönderi) ise her videoyu ayrı listele
    entries = data.get("entries") or [data]
    items = []
    for i, e in enumerate(entries):
        if not e:
            continue
        qualities, has_audio = build_qualities(e)
        if not qualities:
            continue  # fotoğraf vs.
        items.append({
            "index": i + 1 if data.get("entries") else None,
            "title": e.get("title") or e.get("description", "")[:80] or "Video",
            "uploader": e.get("uploader") or e.get("channel") or "",
            "thumbnail": e.get("thumbnail"),
            "duration": e.get("duration"),
            "webpage_url": e.get("webpage_url") or url,
            "playlist_item": i + 1 if data.get("entries") else None,
            "qualities": qualities,
            "audio": has_audio,
            "platform": "tiktok" if TIKTOK_RE.match(url) else "instagram",
        })
    if not items:
        return jsonify(error="Bu gönderide indirilebilir video bulunamadı."), 404
    return jsonify(items=items)


def dl_error(msg, code=400):
    """İndirme linkine tıklayan kişiye ham JSON yerine okunur bir sayfa göster."""
    from html import escape
    html = f"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>İndirme hatası</title><body style="margin:0;font-family:system-ui,sans-serif;background:#0f0f14;color:#f2f2f5;
display:flex;min-height:100vh;align-items:center;justify-content:center;padding:16px;text-align:center">
<div><h2 style="margin:0 0 10px">İndirilemedi</h2><p style="color:#bbb;max-width:420px">{escape(msg)}</p>
<a href="/" style="display:inline-block;margin-top:12px;padding:12px 22px;border-radius:10px;color:#fff;text-decoration:none;
background:linear-gradient(45deg,#fa7e1e,#d62976,#962fbf)">Geri dön</a></div></body>"""
    return html, code, {"Content-Type": "text/html; charset=utf-8"}


@app.get("/api/download")
def download():
    url = request.args.get("url", "")
    fmt = request.args.get("format", "bv*+ba/b")
    item = request.args.get("item")
    audio_only = request.args.get("audio") == "1"
    if not is_supported(url):
        return dl_error("Geçersiz link", 400)
    if not re.fullmatch(r"[\w\-+/*\[\]=<>.|]+", fmt):
        return dl_error("Geçersiz format", 400)

    quality = request.args.get("quality")
    if quality in ("best", "compat") and not audio_only:
        try:
            with yt_dlp.YoutubeDL(ydl_opts({"noplaylist": True})) as ydl:
                vinfo = ydl.extract_info(url, download=False)
        except yt_dlp.utils.DownloadError as e:
            app.logger.warning("toplu indirme bilgi hatası %s: %s", url, e)
            return dl_error("Video bilgisi alınamadı.", 400)
        quals, _ = build_qualities(vinfo)
        if not quals:
            return dl_error("Bu gönderide video yok.", 404)
        pick = quals[0]
        if quality == "compat":  # her cihazda oynayan H.264 seç
            pick = next((q for q in quals if not q.get("codec")), quals[0])
        fmt = pick["format"]

    tmp = tempfile.mkdtemp(prefix="igdl_")
    extra = {
        "outtmpl": os.path.join(tmp, "%(uploader|video)s_%(id)s.%(ext)s"),
        "format": "bestaudio/best" if audio_only else fmt,
        "restrictfilenames": True,
    }
    if not audio_only:
        extra["merge_output_format"] = "mp4"
    if item:
        extra["playlist_items"] = str(int(item))
    else:
        extra["noplaylist"] = True

    alts = ["bestaudio/best"] if audio_only else [a for a in fmt.split("|") if a][:4]
    alts = alts + alts[:1]  # tek seçenek varsa bile bir kez daha dene
    min_size = 10_000 if audio_only else 50_000
    path, last_err = None, None
    for alt in alts:
        for f in os.listdir(tmp):
            os.remove(os.path.join(tmp, f))
        extra["format"] = alt
        try:
            with yt_dlp.YoutubeDL(ydl_opts(extra)) as ydl:
                ydl.download([url])
        except yt_dlp.utils.DownloadError as e:
            last_err = e
            continue
        files = [os.path.join(tmp, f) for f in os.listdir(tmp)]
        if files:
            biggest = max(files, key=os.path.getsize)
            if os.path.getsize(biggest) >= min_size:
                path = biggest
                break
        app.logger.warning("boş/bozuk dosya geldi (%s), yedek deneniyor", alt)

    if not path:
        shutil.rmtree(tmp, ignore_errors=True)
        app.logger.warning("indirme başarısız %s: %s", url, last_err)
        return dl_error("Video indirilemedi. Birkaç saniye sonra tekrar deneyin.", 400)

    @after_this_request
    def cleanup(response):
        response.call_on_close(lambda: shutil.rmtree(tmp, ignore_errors=True))
        return response

    return send_file(path, as_attachment=True, download_name=os.path.basename(path))


if __name__ == "__main__":
    # Yerelde: python app.py  |  Sunucuda: gunicorn (Dockerfile'a bakın)
    port = int(os.environ.get("PORT", "5000"))
    host = os.environ.get("HOST", "127.0.0.1")
    url = f"http://127.0.0.1:{port}"
    print(f"\n  Video İndirici çalışıyor ->  {url}")
    print("  Bu pencereyi KAPATMAYIN. Kapatırsanız site de kapanır.\n")
    if os.environ.get("NO_BROWSER") != "1":
        import webbrowser
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()  # sunucu hazır olunca aç
    try:
        app.run(host=host, port=port, debug=False)
    except OSError as e:
        print(f"\n  HATA: {port} portu kullanılamıyor ({e}).")
        print("  Program zaten açık olabilir -> tarayıcıda", url, "adresini deneyin.")
        input("\n  Kapatmak için Enter'a basın...")
