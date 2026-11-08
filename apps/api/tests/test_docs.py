from pathlib import Path

from study_tutor.config import Settings
from study_tutor.openapi import build_schema
from study_tutor.tutor.graph import build_tutor_graph

ROOT = Path(__file__).parents[3]


def test_architecture_doc_lists_every_graph_node() -> None:
    doc = (ROOT / "docs" / "architecture.md").read_text()
    for node in build_tutor_graph().nodes:
        assert node in doc, node


def test_readme_documents_every_setting_and_endpoint() -> None:
    readme = (ROOT / "README.md").read_text()
    for field in Settings.model_fields:
        assert f"TUTOR_{field.upper()}" in readme, field
    for path in build_schema()["paths"]:
        assert path in readme, path
