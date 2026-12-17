"""
Posts routes -- client action #1: ask the agents to create a post now,
by writing a free-text prompt.
"""

from fastapi import APIRouter, BackgroundTasks, HTTPException

from api.schemas.post_schemas import (
    PostNowRequest,
    PostNowResponse,
    PostStatusResponse,
    PostValidationRequest,
    PostValidationResponse,
    PostListResponse,
    PostDeleteResponse,
)
from api.services.pipeline_trigger_service import (
    post_now,
    get_post_status,
    submit_validation,
    delete_post,
)
from posts_store import store as posts_store
from posts_store.store import DISPLAY_STATUSES

router = APIRouter(prefix="/posts", tags=["posts"])


@router.get("", response_model=PostListResponse)
def list_posts(client_id: str, status: str | None = None):
    """Backs the 'Publications' sidebar feature: every past post for this
    client, most recent first, optionally filtered to one display_status
    (en_cours | en_attente | rejete_en_revision | publie | erreur).
    Reads posts_store's fast index, not the checkpointer directly -- see
    posts_store/store.py for why."""
    if status is not None and status not in DISPLAY_STATUSES:
        raise HTTPException(status_code=422, detail=f"status must be one of {DISPLAY_STATUSES}")
    return PostListResponse(posts=posts_store.list_posts(client_id, status))


@router.post("/generate-now", response_model=PostNowResponse)
def generate_post_now(payload: PostNowRequest, background_tasks: BackgroundTasks):
    """Client writes a prompt in the desktop app and asks for a post
    immediately. The prompt kicks off the full pipeline (starting at
    Agent1) as a background task via pipeline_trigger_service.post_now;
    the request returns right away with a post_id to poll."""
    post_id = post_now(prompt=payload.prompt, client_id=payload.client_id, background_tasks=background_tasks)
    return PostNowResponse(post_id=post_id, status="started")


@router.get("/{post_id}/status", response_model=PostStatusResponse)
def get_status(post_id: str):
    """Desktop app polls this to show progress / the final result."""
    status = get_post_status(post_id)
    if status is None:
        raise HTTPException(status_code=404, detail="post_id not found")
    return PostStatusResponse(post_id=post_id, **status)


@router.post("/{post_id}/validate", response_model=PostValidationResponse)
def validate_post(post_id: str, payload: PostValidationRequest, background_tasks: BackgroundTasks):
    """Client action #2: approve or reject the draft Agent6 sent for review.

    Only meaningful once the post's status is "pending_client_validation"
    (the desktop app should only show the approve/reject controls then).
    A rejection requires feedback -- Agent6 needs it to eventually decide
    which agent to loop back to."""
    if payload.decision == "rejected" and not (payload.feedback and payload.feedback.strip()):
        raise HTTPException(status_code=422, detail="feedback is required when rejecting a post")

    try:
        submit_validation(
            post_id=post_id,
            decision=payload.decision,
            feedback=payload.feedback,
            background_tasks=background_tasks,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    return PostValidationResponse(post_id=post_id, status="validation_submitted")


@router.delete("/{post_id}", response_model=PostDeleteResponse)
def remove_post(post_id: str):
    """Client action: delete a post from the 'Publications' list. See
    pipeline_trigger_service.delete_post for what this does and doesn't
    guarantee about the underlying pipeline checkpoint."""
    delete_post(post_id)
    return PostDeleteResponse(post_id=post_id, deleted=True)