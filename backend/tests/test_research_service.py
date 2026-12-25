import asyncio
from types import SimpleNamespace

from app.core.config import get_settings
from app.services import research


class FakeResponse:
    def raise_for_status(self):
        pass

    def json(self):
        return {
            "choices": [
                {
                    "message": {
                        "content": (
                            '{"findings":['
                            '{"claim":"Q2 recruiting costs rose 12 percent.",'
                            '"evidence":[{"citation":1,"quote":"Recruiting spend rose by 12 percent in Q2."}]},'
                            '{"claim":"A fabricated claim.","evidence":'
                            '[{"citation":1,"quote":"This quote is not in the source text."}]}]}'
                        )
                    }
                }
            ]
        }


class FakeAsyncClient:
    def __init__(self, timeout):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return False

    async def post(self, url, headers, json):
        return FakeResponse()


def test_research_planner_splits_distinct_research_steps():
    assert research.plan_research("Review Q2. Compare hiring. Then check supporting evidence.") == [
        "Review Q2",
        "Compare hiring",
        "check supporting evidence",
    ]


def test_grounded_findings_keep_only_exact_source_quotes(monkeypatch):
    monkeypatch.setattr(get_settings(), "llm_api_key", "test-key")
    monkeypatch.setattr(research.httpx, "AsyncClient", FakeAsyncClient)
    passages = [
        {
            "chunk": SimpleNamespace(
                content="Quarterly report. Recruiting spend rose by 12 percent in Q2.",
                locator="Page 1",
            ),
            "document": SimpleNamespace(filename="quarterly.txt"),
        }
    ]

    findings = asyncio.run(
        research.generate_grounded_findings("What changed?", passages)
    )

    assert findings == [
        {
            "claim": "Q2 recruiting costs rose 12 percent.",
            "evidence": [
                {
                    "citation": 1,
                    "quote": "Recruiting spend rose by 12 percent in Q2.",
                }
            ],
        }
    ]
