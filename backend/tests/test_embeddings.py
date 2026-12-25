import asyncio

from app.core.config import get_settings
from app.services import embeddings


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


class FakeAsyncClient:
    def __init__(self, timeout):
        self.calls = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return False

    async def post(self, url, headers, json):
        inputs = json["input"]
        self.calls.append(inputs)
        data = [
            {"index": index, "embedding": [float(value)]}
            for index, value in reversed(list(enumerate(inputs)))
        ]
        return FakeResponse({"data": data})


def test_embeddings_are_batched_and_restored_to_input_order(monkeypatch):
    monkeypatch.setattr(get_settings(), "openai_api_key", "test-key")
    client_instances = []

    def make_client(timeout):
        client = FakeAsyncClient(timeout)
        client_instances.append(client)
        return client

    monkeypatch.setattr(embeddings.httpx, "AsyncClient", make_client)
    texts = [str(index) for index in range(129)]

    result = asyncio.run(embeddings.embed_texts(texts))

    assert result is not None
    assert [len(call) for call in client_instances[0].calls] == [128, 1]
    assert result[0] == [0.0]
    assert result[-1] == [128.0]
