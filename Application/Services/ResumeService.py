"""Resume CRUD service (async): get by id, list by user, add, delete, update file name."""
from pathlib import Path
from Entites.Resume import Resume
from Infrastructure.Repositories.resume_repository import ResumeRepository
from Application.Services.FileParserService import  CVTextExtractionError
from Application.Services.fileStorageService import FileStorageService, InvalidCVFileError
from Utils.pdf_convertor import generate_pdf_from_html , PdfGenerationError


class ResumeNotFoundError(Exception):
    """Raised when a resume is not found by id."""

    def __init__(self, resume_id: int) -> None:
        self.resume_id = resume_id
        super().__init__(f"Resume not found: id={resume_id}")


class ResumeFileNotFoundError(Exception):
    """Raised when the resume file is missing on disk."""

    def __init__(self, file_path: str) -> None:
        self.file_path = file_path
        super().__init__(f"Resume file not found: path={file_path}")



class ResumeService:
    """Handles resume CRUD: get by id, get user resumes, add, delete, update file name."""

    def __init__(
        self,
        resume_repository: ResumeRepository,
        file_storage_service: FileStorageService,
    ) -> None:
        self._repo = resume_repository
        self._file_storage_service = file_storage_service
        

    async def get_resume_by_id(self, resume_id: int) -> Resume:
        """Return resume by id. Raises ResumeNotFoundError if not found."""
        resume = await self._repo.get_by_id(resume_id)
        if not resume:
            raise ResumeNotFoundError(resume_id)
        return resume

    async def get_user_resumes(self, user_id: int) -> list[Resume]:
        """Return all resumes that belong to the user."""
        return await self._repo.get_resumes_by_user(user_id)

    async def add_cv(
        self,
        user_id: int,
        file_path: str,
        file_name: str | None = None,
        extracted_text: str | None = None,
        keyword: str | None = None,
        CvJson: dict | None = None,
        location: str | None = None,
    ) -> Resume:
        """Create a new resume and store it. file_name (no extension) defaults to stem of file_path."""
        name = file_name or Path(file_path).stem
        return await self._repo.create_resume(
            user_id=user_id,
            file_path=file_path,
            file_name=name,
            extracted_text=extracted_text,
            keyword=keyword,
            CvJson=CvJson,
            location=location,
        )

    async def delete_cv(self, resume_id: int) -> None:
        """Delete the resume and the local file. Raises ResumeNotFoundError if not found."""
        resume = await self.get_resume_by_id(resume_id)
        if not resume:
            raise ResumeNotFoundError(resume_id)
        file_path = Path(resume.file_path)
        await self._file_storage_service.delete_file(file_path)
        deleted = await self._repo.delete_resume(resume_id)
        if not deleted:
            raise ResumeNotFoundError(resume_id)

    async def update_cv_json(self, resume_id: int, cv_json: dict) -> None:
        """Persist parsed CV JSON back to the resume record."""
        await self._repo.update_cv_json(resume_id, cv_json)

    async def update_file_name(self, resume_id: int, new_file_name: str) -> Resume:
        """Update file name (no extension). Raises ResumeNotFoundError if not found."""
        resume = await self._repo.get_by_id(resume_id)
        if not resume:
            raise ResumeNotFoundError(resume_id)
        new_file_name_stripped = Path(new_file_name).stem
        updated = await self._repo.update_file_name(resume_id, new_file_name_stripped)
        if not updated:
            raise ResumeNotFoundError(resume_id)
        return updated

    async def prepare_resume_download(self, resume_id: int, user_id: int) -> tuple[Path, str]:
        """Return absolute file path and download filename for a user's resume."""
        resume = await self.get_resume_by_id(resume_id)
        if resume.user_id != user_id:
            raise ResumeNotFoundError(resume_id)

        file_path = Path(resume.file_path)
        if not file_path.is_absolute():
            file_path = Path.cwd() / file_path

        if not file_path.exists() or not file_path.is_file():
            raise ResumeFileNotFoundError(str(file_path))

        extension = file_path.suffix
        download_name = f"{resume.file_name}{extension}" if extension else resume.file_name
        return file_path, download_name

    

    