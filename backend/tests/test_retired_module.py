"""停用模块（retired-feed）路由恢复、权限交接与故障区分的后端测试。"""
import copy
import json
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.seed import RETIRED_SEED
from app.services.retired import retired_service
from app.store import store

client = TestClient(app)

RETIRED = "retired-feed"
H_READONLY = {"X-Operator-Role": "readonly"}
H_ORIGIN = {"X-Operator-Role": "origin"}
H_SOURCE = {"X-Operator-Role": "source"}


@pytest.fixture(autouse=True)
def reset_retired_state():
    """每个用例前把停用模块凭据/回执恢复到种子状态，并复位故障开关。"""
    store.retired_replace_receipts(copy.deepcopy(RETIRED_SEED["receipts"]))
    with closing(store.connect()) as db, db:
        db.execute("DELETE FROM retired_audits")
        db.executemany(
            "INSERT INTO retired_audits(data) VALUES (?)",
            [(json.dumps(row, ensure_ascii=False),) for row in RETIRED_SEED["audits"]],
        )
    retired_service.set_source_offline(False)
    client.post("/api/_fault/inbox/offline", json={"offline": False})
    yield


def reset_faults():
    """每个用例后把故障开关复位，保证相互独立。"""
    retired_service.set_source_offline(False)
    client.post("/api/_fault/inbox/offline", json={"offline": False})


class TestRetiredRouting:
    """地址失效与接口离线必须分得清，原业务不能被新建。"""

    def test_generic_resource_route_returns_410(self):
        resp = client.get(f"/api/{RETIRED}")
        assert resp.status_code == 410
        assert "已撤下" in resp.json()["detail"]

    def test_generic_create_route_blocked_with_410(self):
        # 停用模块不允许借通用登记接口悄悄新建原业务。
        resp = client.post(f"/api/{RETIRED}", json={"values": {"标题": "不应被创建"}})
        assert resp.status_code == 410

    def test_unknown_module_still_404(self):
        resp = client.get("/api/no-such-module")
        assert resp.status_code == 404

    def test_active_module_fault_is_503_distinct_from_410(self):
        client.post("/api/_fault/inbox/offline", json={"offline": True})
        try:
            offline = client.get("/api/inbox?size=1")
            assert offline.status_code == 503
            # 模块登记未变更，恢复后仍可达。
            client.post("/api/_fault/inbox/offline", json={"offline": False})
            recovered = client.get("/api/inbox?size=1")
            assert recovered.status_code == 200
        finally:
            reset_faults()

    def test_retired_module_cannot_join_fault_drill(self):
        resp = client.post(f"/api/_fault/{RETIRED}/offline", json={"offline": True})
        assert resp.status_code == 410


class TestRetiredAccessControl:
    """办理归属由接班权限决定。"""

    def test_readonly_sees_receipts_but_no_signable(self):
        data = client.get("/api/retired/receipts", headers=H_READONLY).json()
        assert data["role"] == "readonly"
        assert data["can_transfer"] is False
        assert len(data["receipts"]) >= 1
        assert data["signable_receipts"] == []
        assert data["takeover_candidates"] == []

    def test_readonly_cannot_transfer(self):
        resp = client.post(
            "/api/retired/receipts/1/transfer",
            headers=H_READONLY,
            json={"action": "source_takeover", "note": "越权"},
        )
        assert resp.status_code == 403

    def test_origin_has_open_receipt_in_signable_list(self):
        data = client.get("/api/retired/receipts", headers=H_ORIGIN).json()
        assert [r["id"] for r in data["signable_receipts"]] == [1]
        # 原岗看不到来源岗的待接手区。
        assert data["takeover_candidates"] == []

    def test_unknown_role_rejected(self):
        resp = client.get("/api/retired/receipts", headers={"X-Operator-Role": "ghost"})
        assert resp.status_code == 403


class TestRetiredHandover:
    """两条合法去向、互斥归属与可核查回执。"""

    def test_return_requires_note(self):
        resp = client.post(
            "/api/retired/receipts/1/transfer",
            headers=H_ORIGIN,
            json={"action": "return_origin", "note": "  "},
        )
        assert resp.status_code == 422

    def test_source_takeover_blocked_when_post_offline(self):
        client.post("/api/retired/source-post/offline", json={"offline": True})
        try:
            resp = client.post(
                "/api/retired/receipts/1/transfer",
                headers=H_SOURCE,
                json={"action": "source_takeover", "note": "离线期间接手"},
            )
            assert resp.status_code == 503
            # 离线只影响接手链路，只读回查仍可用。
            assert client.get("/api/retired/receipts", headers=H_READONLY).status_code == 200
        finally:
            reset_faults()

    def test_full_handover_flow_and_single_custody(self):
        # 来源岗待接手区先看到原岗凭据，但它还不在来源岗可签列表。
        source_before = client.get("/api/retired/receipts", headers=H_SOURCE).json()
        assert [r["id"] for r in source_before["takeover_candidates"]] == [1]
        assert source_before["signable_receipts"] == []

        # 合法去向一：原岗只读回查后交回原岗封存。
        returned = client.post(
            "/api/retired/receipts/1/transfer",
            headers=H_ORIGIN,
            json={"action": "return_origin", "note": "回查后交回原岗", "operator_name": "张明"},
        )
        assert returned.status_code == 200
        assert returned.json()["receipt"]["custody"] == "origin"

        # 合法去向二：来源岗接手兼容凭据后继续。
        taken = client.post(
            "/api/retired/receipts/1/transfer",
            headers=H_SOURCE,
            json={"action": "source_takeover", "note": "来源岗接手继续", "operator_name": "李华"},
        )
        assert taken.status_code == 200
        assert taken.json()["receipt"]["custody"] == "source"

        # 同一凭据不能同时出现在两处可签列表。
        origin = client.get("/api/retired/receipts", headers=H_ORIGIN).json()
        source = client.get("/api/retired/receipts", headers=H_SOURCE).json()
        assert origin["signable_receipts"] == []
        assert [r["id"] for r in source["signable_receipts"]] == [1]
        assert source["takeover_candidates"] == []

        # 接手后原岗不能重复交回，来源岗不能重复接手。
        again_return = client.post(
            "/api/retired/receipts/1/transfer",
            headers=H_ORIGIN,
            json={"action": "return_origin", "note": "重复交回"},
        )
        again_take = client.post(
            "/api/retired/receipts/1/transfer",
            headers=H_SOURCE,
            json={"action": "source_takeover", "note": "重复接手"},
        )
        assert again_return.status_code == 409
        assert again_take.status_code == 409

    def test_closed_receipt_is_readonly_and_not_transferable(self):
        # 凭据 2 已结案：任何岗位都不能再交接，只能只读留档。
        resp = client.post(
            "/api/retired/receipts/2/transfer",
            headers=H_ORIGIN,
            json={"action": "return_origin", "note": "试图再办"},
        )
        assert resp.status_code == 409
        detail = client.get("/api/retired/receipts/2", headers=H_READONLY)
        assert detail.status_code == 200
        assert detail.json()["case_status"] == "已结案"

    def test_audits_record_every_custody_change(self):
        before = client.get("/api/retired/audits").json()["total"]
        client.post(
            "/api/retired/receipts/1/transfer",
            headers=H_ORIGIN,
            json={"action": "return_origin", "note": "审计用途交回", "operator_name": "王芳"},
        )
        after = client.get("/api/retired/audits").json()
        assert after["total"] == before + 1
        latest = after["items"][-1]
        assert latest["action"] == "return_origin"
        assert latest["operator_name"] == "王芳"
        assert latest["transfer_no"].startswith("HANDOVER-")

    def test_no_new_business_rows_created_by_handover(self):
        before = len(client.get("/api/retired/receipts", headers=H_READONLY).json()["receipts"])
        client.post(
            "/api/retired/receipts/1/transfer",
            headers=H_ORIGIN,
            json={"action": "return_origin", "note": "只改归属不新建"},
        )
        after = len(client.get("/api/retired/receipts", headers=H_READONLY).json()["receipts"])
        assert before == after
