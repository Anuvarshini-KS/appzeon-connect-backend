from fastapi import APIRouter, Depends

from app.database import get_db
from app.mentions import get_mention_suggestions
from app.utils.security import get_current_user

router = APIRouter()


@router.get("/suggestions", summary="Mention suggestions", operation_id="mention_suggestions")
def mention_suggestions(
    q: str = "",
    task_id: str = "",
    user=Depends(get_current_user),
    db=Depends(get_db),
):
    # q is the typed text after @, e.g. user types '@a' -> q='a'
    # Returns users whose first name starts with q (case-insensitive)
    result = get_mention_suggestions(db, user, q, task_id or None)
    return {"items": result, "count": len(result)}
