from study_tutor.api.app import create_app

__all__ = ["create_app", "run"]


def run() -> None:
    import uvicorn

    uvicorn.run("study_tutor.main:create_app", factory=True, host="127.0.0.1", port=8000, reload=True)
