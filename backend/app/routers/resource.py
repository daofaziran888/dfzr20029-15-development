"""统一资源接口：查询、导出、登记和动作按模块 key 分派到领域服务。"""
from __future__ import annotations

import csv
import io
from threading import Lock
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.schemas import ActionPayload, ActionResult, EntryPayload, PageResult
from app.services import service_for
from app.services.retired import RETIRED_MODULE

router = APIRouter(prefix="/api", tags=["业务资源"])

# 已撤下模块的历史 key：地址永久失效，与「服务暂时离线（503）」区分开。
RETIRED_MODULES = {RETIRED_MODULE}


class _FaultState:
    """演练用故障开关：让真实业务接口短暂中断，恢复后重试同一模块仍达原目标。"""

    def __init__(self):
        self._offline_modules: set[str] = set()
        self._lock = Lock()

    def set_offline(self, module: str, offline: bool) -> dict[str, Any]:
        with self._lock:
            if offline:
                self._offline_modules.add(module)
            else:
                self._offline_modules.discard(module)
            return {"module": module, "offline": offline}

    def is_offline(self, module: str) -> bool:
        with self._lock:
            return module in self._offline_modules

    def snapshot(self) -> list[str]:
        with self._lock:
            return sorted(self._offline_modules)


fault_state = _FaultState()


class FaultPayload(BaseModel):
    offline: bool


@router.get("/_fault/offline")
def list_offline_modules() -> dict[str, Any]:
    return {"offline_modules": fault_state.snapshot()}


@router.post("/_fault/{module}/offline")
def switch_module_fault(module: str, payload: FaultPayload) -> dict[str, Any]:
    """让一个真实业务接口短暂中断/恢复；不改变模块登记状态，只影响可用性。"""
    if module in RETIRED_MODULES:
        raise HTTPException(status_code=410, detail=f"模块 {module} 已撤下，不参与离线演练")
    if service_for(module) is None:
        raise HTTPException(status_code=404, detail=f"未知业务模块：{module}")
    return fault_state.set_offline(module, payload.offline)


def require_service(module: str):
    if module in RETIRED_MODULES:
        # 停用模块不再走通用资源路由，不允许借通用登记接口新建原业务。
        raise HTTPException(
            status_code=410,
            detail=(
                f"业务模块 {module} 已撤下，该地址永久失效；"
                f"请打开 /{module} 恢复页办理交接，或返回研判台"
            ),
        )
    service = service_for(module)
    if service is None:
        raise HTTPException(status_code=404, detail=f"未知业务模块：{module}")
    if fault_state.is_offline(module):
        # 模块仍然登记在册，只是业务接口暂时离线：地址有效，稍后可重试。
        raise HTTPException(
            status_code=503,
            detail=f"模块 {module} 业务接口暂时离线，模块登记未变更，请稍后重试",
            headers={"Retry-After": "5"},
        )
    return service


@router.get("/{module}", response_model=PageResult[dict])
def list_entries(
    module: str,
    request: Request,
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=200),
) -> PageResult[dict]:
    service = require_service(module)
    filters = {
        key: value.strip()
        for key, value in request.query_params.items()
        if key in service.LIST_FIELDS and value.strip()
    }
    items, total = service.list_entries(
        filters=filters, keyword=keyword, status=status, page=page, size=size)
    return PageResult(items=items, total=total, page=page, size=size)


@router.get("/{module}/export")
def export_entries(
    module: str,
    request: Request,
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
) -> StreamingResponse:
    service = require_service(module)
    filters = {
        key: value.strip()
        for key, value in request.query_params.items()
        if key in service.LIST_FIELDS and value.strip()
    }
    items, _ = service.list_entries(
        filters=filters, keyword=keyword, status=status, page=1, size=1_000_000)
    output = io.StringIO()
    output.write("\ufeff")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["id", *service.LIST_FIELDS, "status"])
    for item in items:
        values = [item.get("id"), *(item.get(field, "") for field in service.LIST_FIELDS),
                  item.get("status", "")]
        writer.writerow([
            "'" + str(value) if str(value or "").startswith(("=", "+", "-", "@")) else value
            for value in values
        ])
    return StreamingResponse(
        iter([output.getvalue()]), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{module}.csv"'},
    )


@router.get("/{module}/{entry_id}", response_model=dict)
def get_entry(module: str, entry_id: int) -> dict[str, Any]:
    service = require_service(module)
    entry = service.get_entry(entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"{service.ENTITY} {entry_id} 不存在或已归档")
    return entry


@router.post("/{module}", response_model=ActionResult)
def create_entry(module: str, payload: EntryPayload) -> ActionResult:
    service = require_service(module)
    entry, missing = service.create_entry(payload.values)
    if missing:
        return ActionResult(ok=False, message=f"缺少必填字段：{'、'.join(missing)}")
    return ActionResult(ok=True, message=f"{service.ENTITY}已登记", entry=entry)


@router.post("/{module}/{entry_id}/actions", response_model=ActionResult)
def run_action(module: str, entry_id: int, payload: ActionPayload) -> ActionResult:
    service = require_service(module)
    entry, message = service.run_action(entry_id, payload.action.strip())
    return ActionResult(ok=entry is not None, message=message, entry=entry)
