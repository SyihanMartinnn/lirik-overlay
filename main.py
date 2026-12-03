import asyncio
import bisect
import threading
import time

from now_playing import get_now_playing
from providers import LrclibProvider
from overlay import Overlay, CONFIG

LYRIC_OFFSET = 0       # detik; negatif = lirik muncul lebih awal

provider = LrclibProvider()
cache = {}
lock = threading.Lock()

state = {
    "track": None,
    "label": "",
    "lines": None,
    "smtc_pos": None,
    "anchor_pos": 0.0,
    "anchor_t": 0.0,
    "playing": False,
}


def fetch_lyrics_worker(key, artist, title, duration):
    if key in cache:
        lines = cache[key]
    else:
        try:
            lines = provider.find(artist, title, duration) or []
        except Exception as e:
            print("Gagal mengambil lirik:", e)
            lines = []
        cache[key] = lines

    with lock:
        if state["track"] == key:
            state["lines"] = lines


async def poll():
    while True:
        try:
            np = await get_now_playing()
        except Exception as e:
            print("Gagal membaca Windows:", e)
            np = None
        read_time = time.monotonic()

        if np and np["title"]:
            key = (np["artist"], np["title"])
            with lock:
                changed = key != state["track"]
                if changed:
                    state.update(track=key,
                                 label=f"{np['artist']} - {np['title']}",
                                 lines=None, smtc_pos=None)
            if changed:
                threading.Thread(
                    target=fetch_lyrics_worker,
                    args=(key, np["artist"], np["title"], np["duration"]),
                    daemon=True,
                ).start()

            raw = np["position"]
            with lock:
                if raw != state["smtc_pos"] or np["playing"] != state["playing"]:
                    state.update(anchor_pos=raw, anchor_t=read_time)
                state.update(smtc_pos=raw, playing=np["playing"])
        else:
            with lock:
                state.update(track=None, label="", lines=None,
                             smtc_pos=None, playing=False)

        await asyncio.sleep(0.2)


def current_position():
    with lock:
        if not state["playing"]:
            base = state["anchor_pos"]
        else:
            base = state["anchor_pos"] + (time.monotonic() - state["anchor_t"])
    return base + LYRIC_OFFSET


def get_display():
    """Dipanggil overlay berkali-kali per detik. Mengembalikan judul, pesan, dan baris lirik."""
    with lock:
        track = state["track"]
        lines = state["lines"]
        label = state["label"]

    if track is None:
        return {"label": "", "message": "Tidak ada lagu yang diputar"}
    if lines is None:
        return {"label": label, "message": "Mencari lirik..."}
    if not lines:
        return {"label": label, "message": "Lirik tidak ditemukan"}

    pos = current_position()
    times = [t for t, _ in lines]
    i = max(bisect.bisect_right(times, pos) - 1, 0)

    rows = []
    for off in range(-CONFIG["rows_before"], CONFIG["rows_after"] + 1):
        j = i + off
        if 0 <= j < len(lines):
            start = lines[j][0]
            end = lines[j + 1][0] if j + 1 < len(lines) else start + 5.0
            rows.append({"text": lines[j][1], "start": start, "end": end})
        else:
            rows.append({"text": "", "start": 0.0, "end": 0.0})

    return {"label": label, "message": None, "rows": rows, "pos": pos}


if __name__ == "__main__":
    threading.Thread(target=lambda: asyncio.run(poll()), daemon=True).start()
    Overlay(get_display).run()