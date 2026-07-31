import asyncio
import logging
from Application.DTOs.CvJsonDTO import CvJsonDTO
from Application.Services.ResumeService import ResumeService
from Application.Services.FileParserService import FileParserService , CVTextExtractionError
from Application.Services.fileStorageService import FileStorageService , InvalidCVFileError
from Application.Services.AiService import AiService
from Entites.Resume import Resume
from pathlib import Path

from Utils.pdf_convertor import PdfGenerationError, generate_pdf_from_html

logger = logging.getLogger(__name__)

class UploadCvUsecase:
    def __init__(self, 
     resume_service: ResumeService,file_parser_service: FileParserService, file_storage_service: FileStorageService , ai_service: AiService):
        self._resume_service = resume_service
        self._file_parser_service = file_parser_service
        self._file_storage_service = file_storage_service
        self._ai_service = ai_service
    

    async def upload_cv(
                self,
                user_id: int,
                file_content: bytes,
                filename: str,
            ) -> Resume:
                """
                Validate file, save to uploads/, extract text, persist Resume.
                Returns domain Resume entity.
                """
                save_path: Path | None = None
                try:
                    save_path = await self._file_storage_service.save_file(file_content, filename)
                    extracted_text = await self._file_parser_service.extract_text(file_content, filename)
                    if not (extracted_text or "").strip():
                        raise CVTextExtractionError(
                            "No text could be extracted from this CV. "
                            "Use a PDF or DOCX with selectable text (not a blank file or image-only scan without OCR)."
                        )
                    file_path_str = str(save_path).replace("\\", "/")
                    original_file_name = Path(filename).stem or "document"

                    cv_json_raw, search_query = await asyncio.gather(
                        self._ai_service.parse_cv(extracted_text),
                        self._ai_service.generate_search_query(extracted_text)
                    )

                    try:
                        cv_json = CvJsonDTO.model_validate(cv_json_raw).model_dump()
                    except Exception:
                        logger.warning("CV JSON validation failed; storing raw output", exc_info=True)
                        cv_json = cv_json_raw

                    resume = await self._resume_service.add_cv(
                        user_id=user_id,
                        file_path=file_path_str,
                        file_name=original_file_name,
                        extracted_text=extracted_text or None,
                        keyword=search_query["query"],
                        CvJson=cv_json,
                        location=search_query["location"],
                    )
                    return resume
                except Exception as e:
                    if save_path is not None:
                        await self._file_storage_service.delete_file(save_path)
                    raise e
                


    async def generate_pdf_from_html(self, html: str ,filename: str, user_id: int) -> bytes:
        """Generate a PDF from HTML and store it as a resume for the user.
        Returns the PDF bytes even if saving to DB fails (e.g. text extraction fails on generated PDF).
        """
        file_content = generate_pdf_from_html(html)
        try:
            await self.upload_cv(user_id, file_content, filename + ".pdf")
        except Exception as e:
            # Generated PDFs often have no extractable text — log and continue.
            # The user still gets the PDF download.
            logger.warning("Could not save generated CV to DB (non-critical): %s", e)
        return file_content