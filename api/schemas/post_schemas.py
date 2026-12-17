"""Request/response models for the 'create a post now' action.

This is the second of the two client-facing actions (the first is
calendar/event management): the client writes a free-text prompt,
which is sent to Agent2 to kick off content generation immediately.
"""

from typing import Literal

from pydantic import BaseModel


class PostNowRequest(BaseModel):
    client_id: str
    prompt: str


class PostNowResponse(BaseModel):
    post_id: str
    status: str  # "started"


class PostStatusResponse(BaseModel):
    post_id: str
    status: str
    generated_text: str | None = None
    final_visual_url: str | None = None


class PostValidationRequest(BaseModel):
    """Body for the client's approve/reject action (Agent6's human-in-the-
    loop step). feedback is required by the route when decision is
    "rejected" -- Agent6 needs it to eventually decide which agent to loop
    back to (see agents.agent6_client_validator.determine_retry_target)."""

    decision: Literal["approved", "rejected"]
    feedback: str | None = None


class PostValidationResponse(BaseModel):
    post_id: str
    status: str


class PostSummary(BaseModel):
    """One row in the 'Publications' list -- see posts_store/store.py.
    display_status is one of posts_store.DISPLAY_STATUSES:
    en_cours | en_attente | rejete_en_revision | publie | erreur"""

    post_id: str
    client_id: str
    prompt: str | None = None
    display_status: str
    generated_text: str | None = None
    final_visual_url: str | None = None
    created_at: str
    updated_at: str
    # Set only for posts the scheduler started automatically (a new
    # calendar event or trend, no explicit client prompt) -- see
    # api/services/auto_trigger_service.py. None for a manually
    # requested post.
    trigger_reason: str | None = None


class PostListResponse(BaseModel):
    posts: list[PostSummary]


class PostDeleteResponse(BaseModel):
    post_id: str
    deleted: bool