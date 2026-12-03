import asyncio, time
from now_playing import get_now_playing

async def main():
    for _ in range(10):
        np = await get_now_playing()
        if np:
            print(f"{time.strftime('%H:%M:%S')}  pos={np['position']:8.2f}  playing={np['playing']}")
        await asyncio.sleep(2)

asyncio.run(main())