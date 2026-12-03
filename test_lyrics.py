import asyncio
from now_playing import get_now_playing
from providers import LrclibProvider

def fmt(t: float) -> str:
    m, s = divmod(int(t), 60)
    return f"{m}:{s:02d}"

async def main():
    np = await get_now_playing()
    if not np:
        print("Tidak ada lagu yang terdeteksi")
        return

    print(f"Lagu sekarang: {np['artist']} - {np['title']}")
    print(f"Durasi: {fmt(np['duration'])}\n")

    provider = LrclibProvider()
    lines = provider.find(np["artist"], np["title"], np["duration"])

    if lines:
        for t, text in lines[:10]:
            print(f"{fmt(t):>5}  {text}")
    else:
        print("Lirik tidak ditemukan")

asyncio.run(main())