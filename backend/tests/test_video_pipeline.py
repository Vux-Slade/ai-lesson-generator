from backend.validator import Lesson, Section, Source
from backend.video_pipeline import _estimate_scene_durations


def test_scene_duration_uses_narration_length_and_minimum():
    lesson = Lesson(
        title="Timing test",
        topic="Scene timing",
        sections=[
            Section(
                heading=f"Section {index}",
                narration=f"Narration for section {index}.",
                slide_content=f"Content for section {index}.",
            )
            for index in range(1, 5)
        ],
        sources=[Source(title="Test source", url="https://example.com")],
    )
    lesson.sections[0].narration = " ".join(["word"] * 300)

    durations = _estimate_scene_durations(lesson, minimum_duration=5.0)

    assert durations == [120.0, 5.0, 5.0, 5.0]
