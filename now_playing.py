from winsdk.windows.media.control import (
    GlobalSystemMediaTransportControlsSessionManager as MediaManager,
    GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status,
)

async def get_now_playing():
    manager = await MediaManager.request_async()
    session = manager.get_current_session()
    if session is None:
        return None

    props = await session.try_get_media_properties_async()
    timeline = session.get_timeline_properties()
    playback = session.get_playback_info()

    return {
        "app": session.source_app_user_model_id,
        "title": props.title or "",
        "artist": (props.artist or "").replace(" - Topic", ""),
        "position": timeline.position.total_seconds(),
        "duration": timeline.end_time.total_seconds(),
        "playing": playback.playback_status == Status.PLAYING,
    }