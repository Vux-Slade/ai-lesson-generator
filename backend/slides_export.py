from __future__ import annotations

import io
import re

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR
from pptx.util import Inches, Pt

from .validator import Lesson

_NAVY = RGBColor(17, 26, 47)
_BLUE = RGBColor(62, 115, 196)
_WHITE = RGBColor(255, 255, 255)
_MUTED = RGBColor(183, 197, 220)


def _add_text(slide, text: str, x: float, y: float, width: float, height: float,
              font_size: int, color: RGBColor, bold: bool = False) -> None:
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(width), Inches(height))
    frame = box.text_frame
    frame.word_wrap = True
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    paragraph = frame.paragraphs[0]
    paragraph.text = text
    paragraph.font.name = "Aptos"
    paragraph.font.size = Pt(font_size)
    paragraph.font.bold = bold
    paragraph.font.color.rgb = color


def _new_slide(presentation):
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = _NAVY
    return slide


def _add_footer(slide, page_number: int) -> None:
    _add_text(
        slide,
        f"LEARNAI STUDIO                                      {page_number:02}",
        0.65,
        7.05,
        12.0,
        0.25,
        10,
        _MUTED,
    )


def _slide_bullets(content: str) -> list[str]:
    lines = re.split(r"\r?\n|(?=•\s)", content)
    bullets = [re.sub(r"^[\s•*-]+", "", line).strip() for line in lines]
    return [bullet for bullet in bullets if bullet]


def build_slide_deck(lesson: Lesson) -> bytes:
    if not isinstance(lesson, Lesson):
        raise ValueError("A validated Lesson object is required.")

    presentation = Presentation()
    presentation.slide_width = Inches(13.333)
    presentation.slide_height = Inches(7.5)

    cover = _new_slide(presentation)
    _add_text(cover, "LEARN  •  UNDERSTAND  •  APPLY", 0.9, 0.85, 11.5, 0.45, 16, _BLUE, True)
    _add_text(cover, lesson.title, 0.9, 2.0, 11.4, 1.65, 34, _WHITE, True)
    _add_text(cover, lesson.topic, 0.9, 4.0, 11.0, 0.8, 24, _MUTED)
    _add_footer(cover, 1)

    designed_slides = lesson.slides
    slide_content = [
        (
            slide.section_index + 1,
            slide.title,
            slide.bullets,
            slide.visual_guidance,
        )
        for slide in designed_slides
    ] if designed_slides else [
        (
            index,
            section.heading,
            _slide_bullets(section.slide_content) or [section.narration],
            None,
        )
        for index, section in enumerate(lesson.sections, start=1)
    ]

    for scene_number, title, bullets, visual_guidance in slide_content:
        slide = _new_slide(presentation)
        _add_text(slide, f"SCENE {scene_number:02}", 0.8, 0.5, 11.5, 0.4, 14, _BLUE, True)
        _add_text(slide, title, 0.8, 1.0, 11.6, 0.95, 30, _WHITE, True)
        content_box = slide.shapes.add_textbox(
            Inches(1.0), Inches(2.2), Inches(11.25), Inches(4.35)
        )
        frame = content_box.text_frame
        frame.clear()
        frame.word_wrap = True
        for bullet_index, text in enumerate(bullets):
            paragraph = frame.paragraphs[0] if bullet_index == 0 else frame.add_paragraph()
            paragraph.text = f"• {text}"
            paragraph.font.name = "Aptos"
            paragraph.font.size = Pt(22 if len(bullets) <= 5 else 18)
            paragraph.font.color.rgb = _WHITE
            paragraph.space_after = Pt(18)
        if visual_guidance:
            _add_text(
                slide,
                f"Visual idea: {visual_guidance}",
                1.0,
                6.55,
                10.8,
                0.35,
                11,
                _MUTED,
            )
        _add_footer(slide, scene_number + 1)

    if lesson.sources:
        slide = _new_slide(presentation)
        _add_text(slide, "FURTHER READING", 0.8, 0.5, 11.5, 0.4, 14, _BLUE, True)
        _add_text(slide, "Sources", 0.8, 1.0, 11.6, 0.8, 30, _WHITE, True)
        box = slide.shapes.add_textbox(Inches(0.9), Inches(2.0), Inches(11.4), Inches(4.8))
        frame = box.text_frame
        frame.clear()
        frame.word_wrap = True
        for index, source in enumerate(lesson.sources):
            paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
            paragraph.text = f"{source.title}\n{source.url}"
            paragraph.font.name = "Aptos"
            paragraph.font.size = Pt(16)
            paragraph.font.color.rgb = _WHITE
            paragraph.space_after = Pt(14)
        _add_footer(slide, len(lesson.sections) + 2)

    output = io.BytesIO()
    presentation.save(output)
    return output.getvalue()
