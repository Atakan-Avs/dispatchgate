from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.auth import require_management_key
from app.database import ConnectionContext, get_async_connection
from app.utils import metrics as util

router = APIRouter()


@router.get("/metrics", response_class=Response)
async def get_metrics(
    _key: Annotated[None, Depends(require_management_key)],
    conn: Annotated[ConnectionContext, Depends(get_async_connection)],
) -> Response:
    return Response(
        content=await util.get_metrics(conn=conn),
        media_type="text/plain; version=0.0.4",
    )
