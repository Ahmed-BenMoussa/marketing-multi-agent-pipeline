"""
Images routes -- client action: browse the image library ("Galerie"),
and add a new image to it.
"""

from fastapi import APIRouter, HTTPException, UploadFile, File

from api.schemas.image_schemas import ImageListResponse, ImageUploadResponse
from api.services.images_service import list_images, upload_image, ImageUploadError

router = APIRouter(prefix="/images", tags=["images"])


@router.get("", response_model=ImageListResponse)
def get_images(client_id: str):
    """Every image currently in this client's library, labeled or not --
    see api/services/images_service.py for how the two are combined."""
    return ImageListResponse(images=list_images(client_id))


@router.post("/upload", response_model=ImageUploadResponse)
async def upload(client_id: str, file: UploadFile = File(...)):
    """Client adds a new image via the desktop app. The image is saved
    immediately; Agent1 labels it on the next pipeline run (this route
    does not label synchronously -- see images_service.upload_image)."""
    content = await file.read()
    try:
        result = upload_image(client_id, file.filename, content)
    except ImageUploadError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return ImageUploadResponse(**result)