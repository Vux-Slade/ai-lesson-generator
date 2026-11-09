from __future__ import annotations

import json
import logging

from pydantic import BaseModel, Field, ValidationError, field_validator

from .lesson_gen import _build_prompt, _parse_json_response, _request_groq
from .providers import configured_providers_for_role
from .validator import (
    AssessmentQuestion,
    Lesson,
    PresenterNote,
    QuizQuestion,
    ResearchFinding,
    SlideSpec,
    Source,
)

GEMINI_CORE_WORKFLOW_MODEL = "gemini-3.5-flash-lite"
GEMINI_CORE_WORKFLOW_ROLES = {"research_analyst", "lesson_designer"}


class ResearchAnalysis(BaseModel):
    key_points: list[ResearchFinding] = Field(min_length=3, max_length=12)
    learning_objectives: list[str] = Field(min_length=3, max_length=8)
    uncertainties: list[str] = Field(default_factory=list)

    @field_validator("learning_objectives", "uncertainties")
    @classmethod
    def clean_strings(cls, values: list[str]) -> list[str]:
        return [value.strip() for value in values if value.strip()]

def _call_agent(role: str, prompt: str, max_tokens: int) -> dict:
    providers = configured_providers_for_role(role)
    if not providers:
        raise EnvironmentError(
            "No Groq, Mistral, or Cerebras API key is configured for AI agents."
        )

    failures: list[str] = []
    for provider, api_key in providers:
        try:
            raw = _request_groq(
                prompt,
                api_key,
                max_tokens=max_tokens,
                temperature=0.2,
                role=role.replace("_", " "),
                api_url=provider.api_url,
                model=(
                    GEMINI_CORE_WORKFLOW_MODEL
                    if provider.name == "Gemini" and role in GEMINI_CORE_WORKFLOW_ROLES
                    else provider.model
                ),
                provider=provider.name,
                max_token_field=provider.token_field,
            )
            result = _parse_json_response(raw, f"{provider.name} {role.replace('_', ' ')}")
            if not isinstance(result, dict):
                raise ValueError(f"{provider.name} returned a non-object JSON response.")
            return result
        except (ConnectionError, EnvironmentError, RuntimeError, ValueError) as exc:
            failures.append(f"{provider.name}: {exc}")
            logging.getLogger(__name__).warning(
                "%s agent failed on %s (%s); trying fallback provider.",
                role,
                provider.name,
                exc,
            )
    raise RuntimeError(f"All configured providers failed for {role}. " + " | ".join(failures))


def analyze_research(
    topic: str,
    educational_level: str,
    requested_objectives: list[str],
    user_script: str | None,
    sources: list[Source],
) -> ResearchAnalysis:
    source_data = [
        {
            "title": source.title,
            "url": source.url,
            "description": source.description or "",
            "retrieved_content": source.content_excerpt or "",
        }
        for source in sources
    ]
    prompt = f"""You are the research analyst and fact-checking agent. Use only the supplied
retrieved material. Organize relevant, non-repetitive ideas as source-backed knowledge
points. Do not claim independent verification that the evidence does not establish.
Flag contradictions, missing evidence, and uncertainty. Every cited URL must exactly match
one supplied source URL. Write 3 to 8 measurable learning objectives for the lesson.
Return JSON with key_points [{{
"statement": "source-supported claim", "source_urls": ["exact supplied URL"],
"confidence": "high|medium|low"
}}], learning_objectives ["measurable objective"], and uncertainties ["caveat"].

Topic: {topic}
Educational level: {educational_level}
Requested objectives: {json.dumps(requested_objectives, ensure_ascii=False)}
User outline: {(user_script or "")[:2500]}
Retrieved sources: {json.dumps(source_data, ensure_ascii=False)}"""
    data = _call_agent("research_analyst", prompt, 2200)
    try:
        result = ResearchAnalysis.model_validate(data)
    except ValidationError as exc:
        raise ValueError(f"Research analyst returned invalid structured data: {exc}") from exc

    source_urls = {source.url for source in sources}
    unknown_urls = {
        url
        for point in result.key_points
        for url in point.source_urls
        if url not in source_urls
    }
    if unknown_urls:
        raise ValueError(
            "Research analyst cited a source URL that was not returned by the researcher."
        )
    if requested_objectives:
        merged_objectives = list(
            dict.fromkeys([*requested_objectives, *result.learning_objectives])
        )[:8]
        result = result.model_copy(update={"learning_objectives": merged_objectives})
    return result


def design_lesson(
    topic: str,
    educational_level: str,
    requested_objectives: list[str],
    user_script: str | None,
    persona: str | None,
    analysis: ResearchAnalysis,
    sources: list[Source],
) -> Lesson:
    planning_notes = {
        "learning_objectives": analysis.learning_objectives,
        "key_points": [
            {
                "statement": point.statement,
                "source_urls": point.source_urls,
                "confidence": point.confidence,
            }
            for point in analysis.key_points
        ],
        "uncertainties": analysis.uncertainties,
    }
    research_notes = {
        "sources": [
            {
                "title": source.title,
                "url": source.url,
                "description": source.description,
                "content_excerpt": source.content_excerpt,
            }
            for source in sources
        ]
    }
    prompt = _build_prompt(
        topic,
        user_script,
        persona,
        planning_notes=planning_notes,
        research_notes=research_notes,
        educational_level=educational_level,
        learning_objectives=requested_objectives or analysis.learning_objectives,
        include_quiz=True,
    )
    data = _call_agent("lesson_designer", prompt, 8192)
    data["topic"] = topic
    data["sources"] = [source.model_dump() for source in sources]
    data["educational_level"] = educational_level
    data["learning_objectives"] = analysis.learning_objectives
    data["research_findings"] = [
        finding.model_dump() for finding in analysis.key_points
    ]
    data["slides"] = []
    data["presenter_notes"] = []
    data["assessments"] = []
    try:
        return Lesson.model_validate(data)
    except ValidationError as exc:
        raise ValueError(f"Lesson designer returned an invalid lesson: {exc}") from exc


def design_slides(lesson: Lesson) -> list[SlideSpec]:
    lesson_data = [
        {
            "section_index": index,
            "heading": section.heading,
            "slide_content": section.slide_content,
            "narration": section.narration[:800],
        }
        for index, section in enumerate(lesson.sections)
    ]
    prompt = f"""You are the slide-generation agent. Create exactly one concise, useful
slide per supplied lesson section. Use only lesson facts; do not introduce new claims.
Each slide has section_index, title, bullets (3 to 5 short items), and visual_guidance
(a suggested diagram/table/illustration or empty string). Return a JSON object with a
"slides" array, in section order.

Topic: {lesson.topic}
Learning objectives: {json.dumps(lesson.learning_objectives, ensure_ascii=False)}
Sections: {json.dumps(lesson_data, ensure_ascii=False)}"""
    data = _call_agent("slide_designer", prompt, 2400)
    raw_slides = data.get("slides")
    if not isinstance(raw_slides, list):
        raise ValueError("Slide designer did not return a slides list.")
    try:
        slides = [SlideSpec.model_validate(slide) for slide in raw_slides]
    except ValidationError as exc:
        raise ValueError(f"Slide designer returned invalid slides: {exc}") from exc
    expected_indexes = list(range(len(lesson.sections)))
    if [slide.section_index for slide in slides] != expected_indexes:
        raise ValueError("Slide designer must return exactly one slide per lesson section in order.")
    return slides


def write_presentation_notes(lesson: Lesson) -> list[PresenterNote]:
    section_data = [
        {
            "section_index": index,
            "heading": section.heading,
            "narration": section.narration,
            "slide_content": section.slide_content,
        }
        for index, section in enumerate(lesson.sections)
    ]
    prompt = f"""You are the presentation agent. Prepare lecturer-ready narration and
speaker notes aligned with each section. Preserve the existing narration's facts, make
the delivery clear and natural for {lesson.educational_level or "the stated learners"},
and do not add unsupported factual claims. Return JSON with "presenter_notes", one item
per section, each containing section_index, narration, and speaker_notes.

Topic: {lesson.topic}
Objectives: {json.dumps(lesson.learning_objectives, ensure_ascii=False)}
Sections: {json.dumps(section_data, ensure_ascii=False)}"""
    data = _call_agent("presentation_writer", prompt, 4800)
    raw_notes = data.get("presenter_notes")
    if not isinstance(raw_notes, list):
        raise ValueError("Presentation agent did not return presenter_notes.")
    try:
        notes = [PresenterNote.model_validate(note) for note in raw_notes]
    except ValidationError as exc:
        raise ValueError(f"Presentation agent returned invalid speaker notes: {exc}") from exc
    if [note.section_index for note in notes] != list(range(len(lesson.sections))):
        raise ValueError("Presentation agent must return notes for every section in order.")
    return notes


def generate_assessments(lesson: Lesson) -> list[AssessmentQuestion]:
    prompt = f"""You are the assessment agent. Write assessment items using only the supplied
lesson and objectives. Return 6 to 8 items in a JSON object with an "assessments" array.
Include at least 3 multiple_choice items (options, correct_index, explanation), at least
1 short_answer and at least 1 application item (expected_answer, explanation). Each item
has question_type, question, explanation, learning_objective, and the fields required by
its type. Do not test concepts absent from the lesson. Every learning_objective must exactly
match one supplied objective.

Objectives: {json.dumps(lesson.learning_objectives, ensure_ascii=False)}
Lesson: {json.dumps([
    {"heading": section.heading, "narration": section.narration, "slide_content": section.slide_content}
    for section in lesson.sections
], ensure_ascii=False)}"""
    data = _call_agent("assessment_writer", prompt, 3400)
    raw_items = data.get("assessments")
    if not isinstance(raw_items, list):
        raise ValueError("Assessment agent did not return an assessments list.")
    try:
        assessments = [AssessmentQuestion.model_validate(item) for item in raw_items]
    except ValidationError as exc:
        raise ValueError(f"Assessment agent returned invalid items: {exc}") from exc

    present_types = {item.question_type for item in assessments}
    required_types = {"multiple_choice", "short_answer", "application"}
    if not required_types.issubset(present_types):
        raise ValueError("Assessment agent must include multiple-choice, short-answer, and application items.")
    allowed_objectives = set(lesson.learning_objectives)
    if any(item.learning_objective not in allowed_objectives for item in assessments):
        raise ValueError("Assessment agent referenced an objective outside the lesson objectives.")
    return assessments


def assessment_quiz_items(
    assessments: list[AssessmentQuestion],
) -> list[QuizQuestion]:
    return [
        QuizQuestion(
            question=item.question,
            options=item.options,
            correct_index=item.correct_index,
            explanation=item.explanation,
        )
        for item in assessments
        if item.question_type == "multiple_choice"
        and item.correct_index is not None
    ]
