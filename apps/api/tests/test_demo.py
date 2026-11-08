import io
from pathlib import Path

import pytest
from pydantic import SecretStr

from study_tutor.config import Settings
from study_tutor.demo import SAMPLE_DATA, DemoScript, main, run_demo
from study_tutor.llm.fake import FakeCourse, FakeTutorModel


def demo_settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        jwt_secret=SecretStr("x" * 40),
        database_path=str(tmp_path / "tutor.db"),
        checkpoint_path=str(tmp_path / "checkpoints.db"),
        chroma_path=str(tmp_path / "chroma"),
    )


async def test_demo_survives_a_restart(tmp_path: Path) -> None:
    out = io.StringIO()
    model = FakeTutorModel(FakeCourse.from_json(SAMPLE_DATA / "demo_course.json"))

    await run_demo(
        demo_settings(tmp_path), model, DemoScript.from_json(SAMPLE_DATA / "demo_profile.json"), out
    )

    text = out.getvalue()
    assert "Syllabus: Variables, Conditionals, Loops, Functions" in text
    assert "Resumed at question 2 of 3 with 1 answer already graded." in text
    assert "Not quite (0%)" in text and "Watch out:" in text
    assert "Session finished: learner_finished" in text
    assert "- Variables: 1 attempt, last score 67%" in text


def test_main_reports_missing_sample_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("study_tutor.demo.SAMPLE_DATA", tmp_path / "missing")
    assert main(["--fake", "--data-dir", str(tmp_path)]) == 1
    assert "could not load the demo sample data" in capsys.readouterr().err


def test_main_runs_twice_on_the_same_data(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--fake", "--data-dir", str(tmp_path)]) == 0
    assert main(["--fake", "--data-dir", str(tmp_path)]) == 0
    second = capsys.readouterr().out.split("Demo data kept in")[1]
    assert "Conditionals" in second
