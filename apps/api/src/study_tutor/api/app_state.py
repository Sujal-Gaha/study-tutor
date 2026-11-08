from dataclasses import dataclass

from study_tutor.clock import Clock
from study_tutor.config import Settings
from study_tutor.db.documents import DocumentRepo
from study_tutor.db.learners import LearnerRepo
from study_tutor.db.profiles import ProfileRepo
from study_tutor.db.progress import ProgressRepo
from study_tutor.db.sessions import SessionRepo
from study_tutor.documents.store import MaterialStore
from study_tutor.llm.protocol import TutorModel
from study_tutor.tutor.service import TutorService


@dataclass(frozen=True)
class Services:
    settings: Settings
    clock: Clock
    learners: LearnerRepo
    profiles: ProfileRepo
    progress: ProgressRepo
    sessions: SessionRepo
    documents: DocumentRepo
    materials: MaterialStore
    model: TutorModel
    tutor: TutorService
