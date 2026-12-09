"""
Anita: Gerador autónomo de vídeo-aulas, narração e apresentações multimédia em PT-PT.
"""

from anita.avatar import create_circular_avatar_badge, generate_avatar_clip
from anita.composer import compose_slide_segment, concat_video_segments
from anita.courses import find_course_lesson, scan_slidev_courses
from anita.dubbing import dub_video
from anita.parser import SlideNotes, parse_speaker_notes
from anita.pipeline import build_lecture_pipeline
from anita.subtitles import run_whisper_subtitles
from anita.tts import generate_tts, get_audio_duration

__version__ = "0.1.0"

__all__ = [
    "build_lecture_pipeline",
    "parse_speaker_notes",
    "SlideNotes",
    "generate_tts",
    "get_audio_duration",
    "generate_avatar_clip",
    "create_circular_avatar_badge",
    "compose_slide_segment",
    "concat_video_segments",
    "scan_slidev_courses",
    "find_course_lesson",
    "dub_video",
    "run_whisper_subtitles",
]
