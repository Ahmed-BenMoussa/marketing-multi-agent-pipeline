"""Request/response models for the 'Galerie' (image library) feature --
list every labeled/pending image for a client, and upload a new one."""

from pydantic import BaseModel


class ImageSummary(BaseModel):
    """One image in the library. Mirrors integrations/label_store.py's
    row shape, plus a `url` the desktop app can load directly (served by
    the static mount in api/main.py)."""

    image_name: str
    url: str
    tags: list[str] = []
    category: str | None = None
    dominant_colors: list[str] = []
    has_people: bool | None = None
    # False for an image that's on disk but hasn't been through Agent1
    # yet (e.g. just uploaded, pipeline hasn't run) -- the desktop app
    # uses this to show a "en attente d'etiquetage" badge instead of tags.
    is_labeled: bool = True


class ImageListResponse(BaseModel):
    images: list[ImageSummary]


class ImageUploadResponse(BaseModel):
    image_name: str
    url: str