from typing import Any
from Application.Services.AiService import AiService
from Application.Services.ResumeService import ResumeService
from Application.Services.TemplateService import TemplateService
from api.schemas.coverLetterSchema import CoverLetter
from api.schemas.generateCvResponseSchema import GeneratedResumeSchema


class GeneratePreviewUsecase:
    def __init__(self, aiService: AiService, templateService: TemplateService , resumeService: ResumeService):
        self._aiService = aiService
        self._templateService = templateService
        self._resumeService = resumeService


    async def cv_preview(self,template_id : int , candidate_data: dict[str, Any]) -> dict[str,Any]:

        cv_data = GeneratedResumeSchema(**await self._aiService.generate_cv(candidate_data))
        html = await self._templateService.render_html_template(template_id, response=cv_data.model_dump())
        filename = cv_data.header.fullName + " - " + cv_data.header.jobTitle or "document"
        return {
            "html" : html,
            "filename":filename,
        }



    async def cover_letter_preview(self,cvId: int, job_description: str) -> dict[str,Any]:
        cv = await self._resumeService.get_resume_by_id(cvId)
        if not cv:
            raise ValueError("CV not found")
        cover_letter = CoverLetter(**await self._aiService.generate_cover_letter(cv.extracted_text, job_description))
        filename = "Cover Letter - " + cover_letter.candidate_name or "document"
        html = await self._templateService.render_html_template_by_filename("cl_template1.html", cover_letter.model_dump())
        
        return {
            "html": html,
            "filename": filename
        }