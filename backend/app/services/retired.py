"""停用模块（/retired-feed）领域服务。

模块停用后从通用模块注册表撤下，通用资源路由（/api/{module}）不再登记它，
业务数据无法通过通用登记接口被新建。凭据交接只走这里的受控入口：

- readonly（历史只读身份）：只能查看停用前的收据，没有任何恢复/交接入口；
- origin（原岗）：可只读回查，并把在原岗保管的未结案凭据「交回原岗」封存；
- source（来源岗/获准接手人）：来源岗在线时可「接手兼容凭据」继续办理。

每次归属变更都追加一条不可变交接回执，且同一凭据同一时刻只可能出现在
一个岗位的可签列表中。
"""
from __future__ import annotations

from datetime import datetime
from threading import Lock
from typing import Any

from app.store import store

RETIRED_MODULE = "retired-feed"
ROLE_READONLY = "readonly"
ROLE_ORIGIN = "origin"
ROLE_SOURCE = "source"
ROLES = (ROLE_READONLY, ROLE_ORIGIN, ROLE_SOURCE)

# 凭据保管岗位 → 该岗位在界面上的中文名
CUSTODY_LABELS = {ROLE_ORIGIN: "原岗", ROLE_SOURCE: "来源岗"}

ACTION_RETURN = "return_origin"      # 原办件只读回查后交回原岗
ACTION_TAKEOVER = "source_takeover"  # 来源岗接手兼容凭据后继续
ACTION_LABELS = {
    ACTION_RETURN: "回查后交回原岗",
    ACTION_TAKEOVER: "来源岗接手继续",
    "module_retired": "模块停用封存",
}


class RetiredError(Exception):
    """受控入口的业务拒绝，status 决定路由层返回 403/409/503。"""

    def __init__(self, message: str, status: int = 403):
        super().__init__(message)
        self.status = status


class RetiredModuleService:
    def __init__(self):
        # 切换期间让接收岗（来源岗）离线的故障开关，仅作用于「接手」链路。
        self._source_offline = False
        self._lock = Lock()

    # ----- 故障开关：区分「地址失效」与「业务接口暂时离线」 -----
    def source_status(self) -> dict[str, Any]:
        return {
            "post": ROLE_SOURCE,
            "online": not self._source_offline,
            "message": "来源岗在线，可接手兼容凭据"
            if not self._source_offline
            else "来源岗切换期间暂时离线，接手接口稍后重试",
        }

    def set_source_offline(self, offline: bool) -> dict[str, Any]:
        with self._lock:
            self._source_offline = bool(offline)
        return self.source_status()

    def require_source_online(self) -> None:
        if self._source_offline:
            raise RetiredError(
                "来源岗暂时离线，接手接口不可用，请稍后重试（地址本身仍然有效）",
                status=503,
            )

    # ----- 查询 -----
    def receipts(self) -> list[dict[str, Any]]:
        return store.retired_rows("retired_receipts")

    def audits(self) -> list[dict[str, Any]]:
        return store.retired_rows("retired_audits")

    def _find_receipt(self, receipt_id: int) -> dict[str, Any]:
        receipt = store.retired_find("retired_receipts", receipt_id)
        if receipt is None:
            raise RetiredError(f"受理凭据 {receipt_id} 不存在或已销毁", status=404)
        return receipt

    def _signable(self, receipt: dict[str, Any]) -> bool:
        return receipt["case_status"] == "未结案"

    def view(self, role: str) -> dict[str, Any]:
        """按接班权限返回视图。

        - 可签列表（signable_receipts）：仅含当前在本岗保管的未结案凭据，
          由 custody 唯一决定，天然互斥，同一凭据不可能同时出现在两个岗位的可签列表；
        - 待接手区（takeover_candidates）：仅来源岗可见，列出仍在原岗、可被接手的
          未结案凭据；接手成功前它不属于来源岗可签列表。
        历史只读身份两者都为空，只能查看停用前全部收据。
        """
        role = self._normalize_role(role)
        receipts = self.receipts()
        signable = [
            dict(row)
            for row in receipts
            if self._signable(row) and row["custody"] == role
        ]
        takeover_candidates = (
            [
                dict(row)
                for row in receipts
                if self._signable(row) and row["custody"] == ROLE_ORIGIN
            ]
            if role == ROLE_SOURCE
            else []
        )
        return {
            "module": RETIRED_MODULE,
            "status": "retired",
            "role": role,
            "role_label": {
                ROLE_READONLY: "历史只读",
                ROLE_ORIGIN: "原岗值班员",
                ROLE_SOURCE: "来源岗接手人",
            }[role],
            "can_transfer": role in (ROLE_ORIGIN, ROLE_SOURCE),
            "source_post": self.source_status(),
            "receipts": receipts,
            "signable_receipts": signable,
            "takeover_candidates": takeover_candidates,
            "audits": self.audits(),
        }

    # ----- 受控交接 -----
    def transfer(
        self, receipt_id: int, action: str, role: str, operator_name: str, note: str
    ) -> dict[str, Any]:
        role = self._normalize_role(role)
        if role == ROLE_READONLY:
            raise RetiredError("历史只读身份只能查看停用前收据，不能办理交接", status=403)
        if action not in ACTION_LABELS:
            raise RetiredError(f"未知交接动作：{action}", status=403)

        with self._lock:
            receipts = self.receipts()
            receipt = next((row for row in receipts if row["id"] == receipt_id), None)
            if receipt is None:
                raise RetiredError(f"受理凭据 {receipt_id} 不存在或已销毁", status=404)
            if not self._signable(receipt):
                raise RetiredError(
                    f"凭据 {receipt['receipt_no']} 已结案，只保留只读留档，不能再交接",
                    status=409,
                )

            if action == ACTION_TAKEOVER:
                if role != ROLE_SOURCE:
                    raise RetiredError("仅获准接手的来源岗可以接手兼容凭据", status=403)
                self.require_source_online()
                if receipt["custody"] != ROLE_ORIGIN:
                    raise RetiredError(
                        "该凭据不在原岗保管，无法接手（同一凭据不能同时在两处可签）",
                        status=409,
                    )
                from_custody, to_custody = ROLE_ORIGIN, ROLE_SOURCE
            else:  # ACTION_RETURN
                if role != ROLE_ORIGIN:
                    raise RetiredError("仅原岗可以把凭据回查后交回原岗封存", status=403)
                if receipt["custody"] != ROLE_ORIGIN:
                    raise RetiredError(
                        "该凭据已由来源岗接手，原岗不能重复交回",
                        status=409,
                    )
                from_custody, to_custody = ROLE_ORIGIN, ROLE_ORIGIN

            note = (note or "").strip()
            if not note:
                raise RetiredError("交接必须填写办理说明，留作可核查回执", status=422)

            transfer_no = self._next_transfer_no()
            audit = {
                "transfer_no": transfer_no,
                "receipt_id": receipt["id"],
                "receipt_no": receipt["receipt_no"],
                "action": action,
                "action_label": ACTION_LABELS[action],
                "from_custody": from_custody,
                "to_custody": to_custody,
                "operator_role": role,
                "operator_name": (operator_name or role).strip() or role,
                "note": note,
                "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            }
            receipt["custody"] = to_custody
            receipt["last_transfer_no"] = transfer_no
            # 整表事务写回 + 追加不可变回执，保证归属唯一且全程可核查。
            store.retired_replace_receipts(receipts)
            store.retired_append_audit(audit)
            return {"ok": True, "receipt": receipt, "audit": audit}

    # ----- 内部工具 -----
    @staticmethod
    def _normalize_role(role: str) -> str:
        role = (role or ROLE_READONLY).strip().lower()
        if role not in ROLES:
            raise RetiredError(f"未知接班身份：{role}", status=403)
        return role

    def _next_transfer_no(self) -> str:
        count = len(self.audits()) + 1
        return f"HANDOVER-{datetime.now().strftime('%Y%m%d')}-{count:03d}"


retired_service = RetiredModuleService()
