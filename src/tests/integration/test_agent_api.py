from __future__ import annotations

from pathlib import Path

import psycopg
from fastapi.testclient import TestClient

from erp.application.agent.dto import AssistantTurn, ToolCall
from erp.infrastructure.db.knowledge import PostgresKnowledgeRepository
from erp.infrastructure.knowledge.ingest import ingest_knowledge
from erp.presentation.api.dependencies import get_chat_model
from tests.support import ISFAHAN, TEHRAN, TestHashEmbedder

KNOWLEDGE_DIR = Path(__file__).resolve().parents[3] / "knowledge"


def _login(client: TestClient, username: str, password: str) -> None:
    response = client.post(
        "/api/auth/login", json={"username": username, "password": password}
    )
    assert response.status_code == 200


def test_agent_endpoint_runs_knowledge_and_invoice_tools_end_to_end(
    api_app,
    api_client: TestClient,
    db_conn: psycopg.Connection,
) -> None:
    ingest_knowledge(db_conn, KNOWLEDGE_DIR, embedder=TestHashEmbedder())

    class ScriptedModel:
        def __init__(self) -> None:
            self.turns = [
                AssistantTurn(
                    tool_calls=(
                        ToolCall(
                            id="k1",
                            name="search_knowledge_base",
                            arguments={"question": "سقف تخفیف مشتری طلایی"},
                        ),
                        ToolCall(
                            id="i1",
                            name="create_invoice",
                            arguments={
                                "customer_name": "آریا گستر",
                                "service_name": "اشتراک مالی",
                                "quantity": 10,
                                "discount_pct": 10,
                            },
                        ),
                    )
                ),
                AssistantTurn(
                    content="فاکتور با موفقیت ثبت شد. سقف تخفیف [SAL-02] است."
                ),
            ]

        def complete(self, messages, tools):
            return self.turns.pop(0)

    api_app.dependency_overrides[get_chat_model] = lambda: ScriptedModel()
    _login(api_client, "user1", "demo1-erp")

    response = api_client.post(
        "/api/assistant/agent",
        json={
            "message": "برای آریا گستر اشتراک مالی ۱۰ واحد با تخفیف ۱۰ درصد ثبت کن",
            "history": [{"role": "user", "content": "سلام"}],
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["reply"].startswith("فاکتور با موفقیت")
    assert body["sources"][0]["document_id"] == "SAL-02"
    assert [trace["name"] for trace in body["tool_calls"]] == [
        "search_knowledge_base",
        "create_invoice",
    ]
    assert body["tool_calls"][1]["result"]["total_rial"] == 28_800_000
    row = db_conn.execute(
        """
        SELECT count(*)::int AS count
        FROM source.lines l
        JOIN source.invoices i ON i.id = l.invoice_id
        WHERE i.id = %s AND l.qty = 10 AND l.discount_pct = 10
        """,
        (body["tool_calls"][1]["result"]["id"],),
    ).fetchone()
    assert row == {"count": 1}
    assert db_conn.execute("SELECT count(*) AS n FROM source.invoices").fetchone()[
        "n"
    ] == 6001

    anonymous = TestClient(api_app)
    anonymous_response = anonymous.post(
        "/api/assistant/agent", json={"message": "سلام"}
    )
    anonymous.close()
    assert anonymous_response.status_code == 401


def test_agent_endpoint_runs_customer_crud_and_reporting_tools(
    api_app,
    api_client: TestClient,
    db_conn: psycopg.Connection,
) -> None:
    class CrudAndReportingModel:
        def __init__(self) -> None:
            self.turns = [
                AssistantTurn(
                    tool_calls=(
                        ToolCall(
                            id="c1",
                            name="create_customer",
                            arguments={"name": "مشتری هوشمند", "tier": "gold"},
                        ),
                        ToolCall(
                            id="r1",
                            name="get_net_sales",
                            arguments={
                                "start_date": "2026-12-01",
                                "end_date": "2026-12-31",
                            },
                        ),
                        ToolCall(
                            id="r2",
                            name="get_active_customers",
                            arguments={"reference_date": "2026-12-31"},
                        ),
                        ToolCall(
                            id="r3",
                            name="get_top_services",
                            arguments={
                                "start_date": "2026-12-01",
                                "end_date": "2026-12-31",
                                "limit": 3,
                            },
                        ),
                    )
                ),
                AssistantTurn(content="مشتری ساخته شد و گزارش‌ها آماده است."),
            ]

        def complete(self, messages, tools):
            return self.turns.pop(0)

    api_app.dependency_overrides[get_chat_model] = lambda: CrudAndReportingModel()
    _login(api_client, "user1", "demo1-erp")

    response = api_client.post(
        "/api/assistant/agent",
        json={"message": "مشتری بساز و فروش آذر را گزارش کن"},
    )

    assert response.status_code == 200
    traces = response.json()["tool_calls"]
    assert [trace["name"] for trace in traces] == [
        "create_customer",
        "get_net_sales",
        "get_active_customers",
        "get_top_services",
    ]
    assert all(trace["ok"] for trace in traces)
    customer = traces[0]["result"]
    assert customer["branch"] == TEHRAN
    assert customer["tier"] == "gold"
    assert traces[1]["result"]["branch"] == TEHRAN
    assert traces[2]["result"]["period_start"] == "2026-10-03"
    assert traces[3]["result"]["branch"] == TEHRAN
    assert len(traces[3]["result"]["services"]) == 3
    stored = db_conn.execute(
        "SELECT name, branch, tier FROM source.customers WHERE id = %s",
        (customer["id"],),
    ).fetchone()
    assert stored == {
        "name": "مشتری هوشمند",
        "branch": TEHRAN,
        "tier": "gold",
    }


def test_agent_enforces_branch_isolation_for_crud_tools(
    api_app,
    api_client: TestClient,
) -> None:
    class IsolationModel:
        def __init__(self) -> None:
            self.turns = [
                AssistantTurn(
                    tool_calls=(
                        ToolCall(
                            id="g1",
                            name="get_customer",
                            arguments={"customer_id": 1},
                        ),
                        ToolCall(
                            id="c1",
                            name="create_customer",
                            arguments={"name": "مشتری اصفهان"},
                        ),
                    )
                ),
                AssistantTurn(content="انجام شد."),
            ]

        def complete(self, messages, tools):
            return self.turns.pop(0)

    api_app.dependency_overrides[get_chat_model] = lambda: IsolationModel()
    _login(api_client, "user3", "demo3-erp")

    response = api_client.post(
        "/api/assistant/agent",
        json={"message": "مشتری تهران را بخوان و مشتری جدید بساز"},
    )

    assert response.status_code == 200
    traces = response.json()["tool_calls"]
    assert traces[0]["ok"] is False
    assert "not found" in traces[0]["result"]["error"].lower()
    assert traces[1]["ok"] is True
    assert traces[1]["result"]["branch"] == ISFAHAN
