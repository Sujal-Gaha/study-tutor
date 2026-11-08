"""Schemas shared by the LLM layer, the tutor graph and the API."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter, model_validator

Difficulty = Literal["intro", "core", "stretch"]
TopicReason = Literal["review_due", "new", "reinforce"]

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


class OutputModel(BaseModel):
    """Response models: fields with defaults are still marked required in the OpenAPI schema."""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)


# --- Syllabus -----------------------------------------------------------------------------------


class SyllabusTopic(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=80)]
    summary: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=300)]


class Syllabus(BaseModel):
    topics: list[SyllabusTopic] = Field(min_length=3, max_length=8)

    @model_validator(mode="after")
    def _unique_titles(self) -> "Syllabus":
        titles = [t.title.casefold() for t in self.topics]
        if len(set(titles)) != len(titles):
            raise ValueError("Syllabus topic titles must be unique")
        return self


# --- Questions ----------------------------------------------------------------------------------


class MCQuestion(BaseModel):
    kind: Literal["mcq"] = "mcq"
    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)]
    options: list[ShortText] = Field(min_length=4, max_length=4)
    correct_index: int = Field(ge=0, le=3)
    option_rationales: list[ShortText] = Field(min_length=4, max_length=4)
    explanation: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=600)]

    @model_validator(mode="after")
    def _unique_options(self) -> "MCQuestion":
        if len({o.casefold() for o in self.options}) != len(self.options):
            raise ValueError("Multiple-choice options must be unique")
        return self


class RubricCriterion(BaseModel):
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]


class ShortAnswerQuestion(BaseModel):
    kind: Literal["short"] = "short"
    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)]
    rubric: list[RubricCriterion] = Field(min_length=1, max_length=4)
    reference_answer: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=800)]


Question = Annotated[MCQuestion | ShortAnswerQuestion, Field(discriminator="kind")]
question_adapter: TypeAdapter[MCQuestion | ShortAnswerQuestion] = TypeAdapter(Question)


class QuizDraft(BaseModel):
    """What the model drafts per topic: two multiple-choice questions and one short answer."""

    mcq: list[MCQuestion] = Field(min_length=2, max_length=2)
    short_answer: ShortAnswerQuestion

    def questions(self) -> list[MCQuestion | ShortAnswerQuestion]:
        return [*self.mcq, self.short_answer]


class MCQuestionPublic(OutputModel):
    kind: Literal["mcq"] = "mcq"
    prompt: str
    options: list[str]


class ShortAnswerQuestionPublic(OutputModel):
    kind: Literal["short"] = "short"
    prompt: str
    criteria: list[str]


QuestionPublic = Annotated[MCQuestionPublic | ShortAnswerQuestionPublic, Field(discriminator="kind")]


def to_public(question: MCQuestion | ShortAnswerQuestion) -> MCQuestionPublic | ShortAnswerQuestionPublic:
    if isinstance(question, MCQuestion):
        return MCQuestionPublic(prompt=question.prompt, options=list(question.options))
    return ShortAnswerQuestionPublic(
        prompt=question.prompt, criteria=[c.description for c in question.rubric]
    )


# --- Learner input ------------------------------------------------------------------------------


class MCAnswer(BaseModel):
    kind: Literal["mcq"] = "mcq"
    selected_index: int = Field(ge=0, le=3)


class ShortAnswer(BaseModel):
    kind: Literal["short"] = "short"
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


Answer = Annotated[MCAnswer | ShortAnswer, Field(discriminator="kind")]
answer_adapter: TypeAdapter[MCAnswer | ShortAnswer] = TypeAdapter(Answer)


class Decision(BaseModel):
    action: Literal["continue", "finish"]


class StartCommand(BaseModel):
    kind: Literal["start"] = "start"


class AnswerCommand(BaseModel):
    kind: Literal["answer"] = "answer"
    question_index: int = Field(ge=0)  # index of the question being answered, so a stale submit is refused
    answer: Answer


class DecisionCommand(BaseModel):
    kind: Literal["decision"] = "decision"
    action: Literal["continue", "finish"]


AdvanceCommand = Annotated[StartCommand | AnswerCommand | DecisionCommand, Field(discriminator="kind")]


# --- Grading ------------------------------------------------------------------------------------


class CriterionResult(OutputModel):
    criterion: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    met: bool
    comment: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]


class RubricGrade(BaseModel):
    criteria: list[CriterionResult] = Field(min_length=1, max_length=4)
    explanation: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=800)]
    misconception: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None = None
    hint: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None = None


class AnswerFeedback(OutputModel):
    question_index: int
    kind: Literal["mcq", "short"]
    score: float = Field(ge=0.0, le=1.0)
    correct: bool
    explanation: str
    misconception: str | None = None
    hint: str | None = None
    criteria: list[CriterionResult] = Field(default_factory=list)
    correct_answer: str


# --- Topic context ------------------------------------------------------------------------------


class TopicContext(BaseModel):
    topic_id: str
    position: int
    title: str
    summary: str
    reason: TopicReason
    difficulty: Difficulty
    misconceptions: list[str] = Field(default_factory=list)
    is_review: bool


class SourceChunk(BaseModel):
    document_id: str
    filename: str
    chunk_index: int
    text: str


class LessonRequest(BaseModel):
    subject: str
    goals: str
    topic: TopicContext
    sources: list[SourceChunk] = Field(default_factory=list)


class QuizRequest(LessonRequest):
    lesson: str
