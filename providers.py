import re
import requests

Lines = list[tuple[float, str]]

def parse_lrc(text: str) -> Lines:
    lines = []
    for m in re.finditer(r"\[(\d+):(\d+(?:\.\d+)?)\](.*)", text):
        t = int(m.group(1)) * 60 + float(m.group(2))
        lines.append((t, m.group(3).strip()))
    return sorted(lines)

class LyricsProvider:
    name = "base"
    def find(self, artist: str, title: str, duration: float) -> Lines | None:
        raise NotImplementedError

class LrclibProvider(LyricsProvider):
    name = "lrclib"
    BASE = "https://lrclib.net/api"

    def find(self, artist, title, duration):
        # 1) Pencocokan langsung
        r = requests.get(f"{self.BASE}/get", params={
            "artist_name": artist, "track_name": title,
            "duration": int(duration) if duration else None,
        }, timeout=10)
        if r.status_code == 200:
            data = r.json()
            if data.get("syncedLyrics"):
                return parse_lrc(data["syncedLyrics"])

        # 2) Pencarian, pilih hasil dengan durasi paling dekat
        r = requests.get(f"{self.BASE}/search",
                         params={"q": f"{artist} {title}"}, timeout=10)
        if r.status_code != 200:
            return None
        best = None
        for item in r.json():
            if not item.get("syncedLyrics"):
                continue
            diff = abs((item.get("duration") or 0) - duration)
            if diff < 3 and (best is None or diff < best[0]):
                best = (diff, item["syncedLyrics"])
        return parse_lrc(best[1]) if best else None