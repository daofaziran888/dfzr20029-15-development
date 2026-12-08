"""停用模块（/retired-feed）受控入口路由。

与通用资源路由完全分开：停用模块不再支持登记/列表导出等业务写接口，
只保留收据只读回查、来源状态查询和两条受控交接动作。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Header, HTTPException, Query
from pydantic import BaseModel, Field

from app.services.retired import (
    ACTION_RETURN,
    ACTION_TAKEOVER,
    RETIRED_MODULE,
    RetiredError,
    retired_service,
)

router = APIRouter(prefix="/api/retired", tags=["停用模块交接"])


class TransferPayload(BaseModel):
    action: str = Field(
        description=f"{ACTION_TAKEOVER}=来源岗接手；{ACTION_RETURN}=原岗回查后交回"
    )
    note: str = ""
    operator_name: str | None = None


class OfflinePayload(BaseModel):
    offline: bool


def _role(x_role: str | None, role: str | None) -> str:
    return (role or x_role or "").strip()


def _reject(error: RetiredError) -> HTTPException:
    return HTTPException(status_code=error.status, detail=str(error))


@router.get("/status")
def retired_status() -> dict[str, Any]:
    """停用模块与接收岗状态：地址有效（已撤下），但接口可能暂时离线。"""
    return {
        "module": RETIRED_MODULE,
        "route": f"/{RETIRED_MODULE}",
        "status": "retired",
        "message": "该业务模块已撤下，本地址为恢复页，原业务不再新建。",
        "source_post": retired_service.source_status(),
        "allowed_actions": [ACTION_TAKEOVER, ACTION_RETURN],
    }


@router.get("/receipts")
def list_receipts(
    x_role: str | None = Header(default=None, alias="X-Operator-Role"),
    role: str | None = Query(default=None),
) -> dict[str, Any]:
    try:
        return retired_service.view(_role(x_role, role))
    except RetiredError as error:
        raise _reject(error) from error


@router.get("/receipts/{receipt_id}")
def get_receipt(
    receipt_id: int,
    x_role: str | None = Header(default=None, alias="X-Operator-Role"),
    role: str | None = Query(default=None),
) -> dict[str, Any]:
    try:
        retired_service.view(_role(x_role, role))  # 先校验身份
        receipt = retired_service._find_receipt(receipt_id)
    except RetiredError as error:
        raise _reject(error) from error
    return receipt


@router.get("/audits")
def list_audits(
    x_role: str | None = Header(default=None, alias="X-Operator-Role"),
    role: str | None = Query(default=None),
) -> dict[str, Any]:
    """交接回执清单：权限变更后的每次归属变化都可在此核查。"""
    try:
        retired_service.view(_role(x_role, role))
    except RetiredError as error:
        raise _reject(error) from error
    return {"items": retired_service.audits(), "total": len(retired_service.audits())}


@router.post("/receipts/{receipt_id}/transfer")
def transfer_receipt(
    receipt_id: int,
    payload: TransferPayload,
    x_role: str | None = Header(default=None, alias="X-Operator-Role"),
    role: str | None = Query(default=None),
) -> dict[str, Any]:
    try:
        return retired_service.transfer(
            receipt_id=receipt_id,
            action=payload.action.strip(),
            role=_role(x_role, role),
            operator_name=payload.operator_name or "",
            note=payload.note,
        )
    except RetiredError as error:
        raise _reject(error) from error


@router.get("/source-post")
def source_post_status() -> dict[str, Any]:
    return retired_service.source_status()


@router.post("/source-post/offline")
def switch_source_post(payload: OfflinePayload) -> dict[str, Any]:
    """演练用：让接收岗离线/恢复，用来区分地址失效与接口暂时离线。"""
    return retired_service.set_source_offline(payload.offline)
