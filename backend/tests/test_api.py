"""HTTP layer: validation, size caps, rate limiting, CORS, error shapes and log privacy."""
from __future__ import annotations

import json
import logging

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.llm.base import LLMMalformedOutputError, LLMTimeoutError, LLMUnavailableError
from app.llm.factory import get_llm_provider
from app.main import create_app
from app.schemas.response import AnalyzeResponse

from .conftest import SAMPLE_TEXT
from .fakes import FakeLLM, good_sample_answer

ORIGIN = "http://localhost:5173"
ERROR_CODES = {
    "INVALID_INPUT", "RATE_LIMIT_EXCEEDED", "PROVIDER_TIMEOUT",
    "PROVIDER_UNAVAILABLE", "INVALID_MODEL_OUTPUT", "INTERNAL_ERROR",
}


def make_client(llm=None, **settings_kw) -> tuple[TestClient, FakeLLM]:
    llm = llm or FakeLLM(good_sample_answer())
    settings = Settings(allowed_origins=[ORIGIN], llm_timeout_s=2.0, **settings_kw)
    app = create_app(settings)
    app.dependency_overrides[get_llm_provider] = lambda: (lambda: llm)
    return TestClient(app, raise_server_exceptions=False), llm


def post(client, text=SAMPLE_TEXT, **extra):
    return client.post("/analyze", json={"text": text, **extra})


def assert_error(resp, status, code):
    assert resp.status_code == status, resp.text
    body = resp.json()
    assert set(body) == {"error"} and set(body["error"]) == {"code", "message"}
    assert body["error"]["code"] == code and body["error"]["code"] in ERROR_CODES
    assert "Traceback" not in resp.text and "File \"" not in resp.text
    return body["error"]


# ---------------------------------------------------------------- basics


def test_health():
    client, _ = make_client()
    r = client.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_analyze_success_returns_a_valid_contract():
    client, llm = make_client()
    r = post(client)
    assert r.status_code == 200
    resp = AnalyzeResponse.model_validate(r.json())
    assert resp.schema_version == "1.1"
    assert resp.requirements[0].evidence[0].backend.unit == "utf16"
    assert len(llm.calls) == 1


def test_docs_and_openapi_are_not_exposed():
    client, _ = make_client()
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert_error(client.get(path), 404, "INVALID_INPUT")


def test_unknown_route_and_wrong_method_use_the_error_shape():
    client, _ = make_client()
    assert_error(client.get("/nope"), 404, "INVALID_INPUT")
    assert_error(client.get("/analyze"), 405, "INVALID_INPUT")


# ---------------------------------------------------------------- input validation (never reaches the LLM)


@pytest.mark.parametrize("text", ["", "   ", "\n\t\r\n  ", "short"])
def test_empty_whitespace_and_short_text_rejected(text):
    client, llm = make_client()
    assert_error(post(client, text), 422, "INVALID_INPUT")
    assert llm.calls == []


def test_over_limit_text_rejected(monkeypatch):
    monkeypatch.setenv("MAX_CHARS", "100")
    get_settings.cache_clear()
    client, llm = make_client()
    assert post(client, "x" * 100).status_code == 200
    err = assert_error(post(client, "x" * 101), 422, "INVALID_INPUT")
    assert "too long" in err["message"] and "100" in err["message"]
    assert len(llm.calls) == 1


@pytest.mark.parametrize("code", [0x00, 0x08, 0x0B, 0x0C, 0x0E, 0x1F, 0x7F])
def test_control_characters_rejected(code):
    client, llm = make_client()
    body = json.dumps({"text": f"Build a website{chr(code)} with login"})
    r = client.post("/analyze", content=body, headers={"content-type": "application/json"})
    err = assert_error(r, 422, "INVALID_INPUT")
    assert "control characters" in err["message"]
    assert llm.calls == []


def test_tabs_and_newlines_allowed():
    client, _ = make_client()
    assert post(client, "Build a website\twith login\r\nand an admin\n").status_code == 200


@pytest.mark.parametrize("escape", ["\\ud800", "\\udfff", "\\ud83d"])
def test_unpaired_surrogates_rejected_not_repaired(escape):
    client, llm = make_client()
    raw = ('{"text": "Build a website ' + escape + ' with login"}').encode()
    r = client.post("/analyze", content=raw, headers={"content-type": "application/json"})
    err = assert_error(r, 422, "INVALID_INPUT")
    assert "surrogate" in err["message"]
    assert llm.calls == []


def test_valid_surrogate_pair_escape_is_accepted():
    client, _ = make_client()
    raw = b'{"text": "Build a website \\ud83d\\ude00 with login"}'
    r = client.post("/analyze", content=raw, headers={"content-type": "application/json"})
    assert r.status_code == 200


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"text": 123},
        {"text": None},
        {"text": SAMPLE_TEXT, "project_type_override": "spaceship"},
        {"text": SAMPLE_TEXT, "isAdmin": True},
    ],
)
def test_bad_payloads_rejected(payload):
    client, llm = make_client()
    assert_error(client.post("/analyze", json=payload), 422, "INVALID_INPUT")
    assert llm.calls == []


def test_invalid_json_rejected():
    client, _ = make_client()
    r = client.post("/analyze", content=b"{not json", headers={"content-type": "application/json"})
    assert_error(r, 422, "INVALID_INPUT")


def test_error_message_never_echoes_submitted_text():
    client, _ = make_client()
    marker = "ZZ-UNIQUE-MARKER-9137"
    r = client.post("/analyze", json={"text": marker, "project_type_override": marker})
    assert marker not in r.text
    r = client.post("/analyze", json={"text": marker + "\x00" * 2})
    assert marker not in r.text


def test_project_type_override_accepted_and_null_allowed():
    client, llm = make_client()
    assert post(client, project_type_override=None).status_code == 200
    r = post(client, project_type_override="ecommerce")
    assert r.status_code == 200 and r.json()["project_type"] == "ecommerce"
    assert "ecommerce" in llm.calls[-1]["system"]


# ---------------------------------------------------------------- body size cap


def test_oversized_body_rejected_with_413_before_parsing():
    client, llm = make_client(max_body_bytes=1024)
    big = json.dumps({"text": "a" * 5000})
    r = client.post("/analyze", content=big, headers={"content-type": "application/json"})
    err = assert_error(r, 413, "INVALID_INPUT")
    assert "too large" in err["message"]
    assert llm.calls == []


def test_oversized_chunked_body_without_content_length_rejected():
    client, llm = make_client(max_body_bytes=1024)

    def chunks():
        yield b'{"text": "'
        for _ in range(10):
            yield b"a" * 500
        yield b'"}'

    r = client.post("/analyze", content=chunks(), headers={"content-type": "application/json"})
    assert_error(r, 413, "INVALID_INPUT")
    assert llm.calls == []


def test_malformed_content_length_rejected():
    client, _ = make_client()
    r = client.post("/analyze", content=b"{}", headers={"content-type": "application/json", "content-length": "abc"})
    assert r.status_code in (400, 413)


def test_body_just_under_limit_is_accepted():
    client, _ = make_client(max_body_bytes=2048)
    assert post(client, "Build a website " + "a" * 500).status_code == 200


# ---------------------------------------------------------------- rate limiting


def test_minute_limit_returns_429_with_retry_after():
    client, llm = make_client(rate_limit_per_minute=5, rate_limit_per_day=50)
    for _ in range(5):
        assert post(client).status_code == 200
    r = post(client)
    err = assert_error(r, 429, "RATE_LIMIT_EXCEEDED")
    assert int(r.headers["retry-after"]) >= 1 and err["message"]
    assert len(llm.calls) == 5  # the blocked request never reached the LLM


def test_daily_limit_enforced():
    client, llm = make_client(rate_limit_per_minute=100, rate_limit_per_day=7)
    codes = [post(client).status_code for _ in range(9)]
    assert codes == [200] * 7 + [429, 429]
    assert len(llm.calls) == 7


def test_rate_limit_runs_before_validation_so_invalid_spam_is_throttled():
    client, _ = make_client(rate_limit_per_minute=3)
    codes = [post(client, "").status_code for _ in range(5)]
    assert codes == [422, 422, 422, 429, 429]


def test_spoofed_x_forwarded_for_cannot_bypass_the_limit():
    client, llm = make_client(rate_limit_per_minute=2)
    for i in range(4):
        r = client.post(
            "/analyze", json={"text": SAMPLE_TEXT},
            headers={"X-Forwarded-For": f"10.0.0.{i}", "X-Real-IP": f"10.1.0.{i}", "Forwarded": f"for=10.2.0.{i}"},
        )
        assert r.status_code == (200 if i < 2 else 429)
    assert len(llm.calls) == 2


def test_each_app_instance_has_its_own_limiter_state():
    a, _ = make_client(rate_limit_per_minute=1)
    b, _ = make_client(rate_limit_per_minute=1)
    assert post(a).status_code == 200 and post(a).status_code == 429
    assert post(b).status_code == 200


def test_health_is_not_rate_limited():
    client, _ = make_client(rate_limit_per_minute=1)
    assert all(client.get("/health").status_code == 200 for _ in range(10))


# ---------------------------------------------------------------- CORS


def test_cors_allows_configured_origin_only():
    client, _ = make_client()
    ok = client.post("/analyze", json={"text": SAMPLE_TEXT}, headers={"Origin": ORIGIN})
    assert ok.headers["access-control-allow-origin"] == ORIGIN
    bad = client.post("/analyze", json={"text": SAMPLE_TEXT}, headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in bad.headers


def test_cors_preflight():
    client, _ = make_client()
    r = client.options(
        "/analyze",
        headers={"Origin": ORIGIN, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"},
    )
    assert r.status_code == 200 and r.headers["access-control-allow-origin"] == ORIGIN
    bad = client.options(
        "/analyze",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
    )
    assert bad.status_code == 400
    assert "access-control-allow-credentials" not in r.headers


def test_error_responses_still_carry_cors_headers_so_the_browser_can_read_them():
    client, _ = make_client(rate_limit_per_minute=1, max_body_bytes=1024)
    post(client)
    limited = client.post("/analyze", json={"text": SAMPLE_TEXT}, headers={"Origin": ORIGIN})
    assert limited.status_code == 429 and limited.headers["access-control-allow-origin"] == ORIGIN
    assert "retry-after" in limited.headers["access-control-expose-headers"].lower()
    big = client.post(
        "/analyze", content=b"x" * 5000, headers={"Origin": ORIGIN, "content-type": "application/json"}
    )
    assert big.status_code in (413, 429) and big.headers["access-control-allow-origin"] == ORIGIN


# ---------------------------------------------------------------- provider / pipeline failures


def test_provider_timeout_maps_to_504():
    client, _ = make_client(FakeLLM(LLMTimeoutError("t")))
    assert_error(post(client), 504, "PROVIDER_TIMEOUT")


def test_provider_unavailable_maps_to_503():
    client, _ = make_client(FakeLLM(LLMUnavailableError("Provider returned HTTP 500")))
    assert_error(post(client), 503, "PROVIDER_UNAVAILABLE")


def test_invalid_model_output_maps_to_502_after_one_retry():
    llm = FakeLLM(LLMMalformedOutputError("x"))
    client, _ = make_client(llm)
    assert_error(post(client), 502, "INVALID_MODEL_OUTPUT")
    assert len(llm.calls) == 2


def test_malformed_then_valid_output_recovers():
    llm = FakeLLM(LLMMalformedOutputError("x"), good_sample_answer())
    client, _ = make_client(llm)
    assert post(client).status_code == 200 and len(llm.calls) == 2


def test_unexpected_exception_returns_safe_500_without_traceback():
    class Exploding(FakeLLM):
        async def analyze(self, *a, **k):
            raise RuntimeError("db password is hunter2 and text SAMPLE")

    client, _ = make_client(Exploding())
    r = post(client)
    assert_error(r, 500, "INTERNAL_ERROR")
    assert "hunter2" not in r.text


def test_misconfigured_provider_is_a_safe_503_and_health_still_works(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "bogus")
    monkeypatch.setenv("LLM_API_KEY", "sk-must-not-leak")
    get_settings.cache_clear()
    app = create_app(Settings(allowed_origins=[ORIGIN]))  # real dependency, no override
    client = TestClient(app, raise_server_exceptions=False)
    r = post(client)
    assert_error(r, 503, "PROVIDER_UNAVAILABLE")
    assert "bogus" not in r.text and "sk-must-not-leak" not in r.text
    assert client.get("/health").status_code == 200
    # invalid input is still reported as invalid input, not as a provider problem
    assert_error(post(client, "hi"), 422, "INVALID_INPUT")


def test_no_partial_result_on_failure():
    client, _ = make_client(FakeLLM({"project_type": "website", "requirements": "nope"}))
    r = post(client)
    assert r.status_code == 502 and "requirements" not in r.json()


# ---------------------------------------------------------------- privacy: logs carry metadata only


def test_logs_never_contain_raw_request_text(caplog):
    caplog.set_level(logging.DEBUG)
    marker = "CONFIDENTIAL-CLIENT-TEXT-48151623"
    text = f"Build a website for {marker} with login"
    raw = {
        "project_type": "website",
        "requirements": [{"id": "R1", "title": "Site", "status": "CONFIRMED", "evidence": [{"quote": f"Build a website for {marker}"}]}],
    }
    scenarios = [
        FakeLLM(raw),  # success
        FakeLLM(LLMTimeoutError("t")),
        FakeLLM(LLMUnavailableError("u")),
        FakeLLM({"project_type": "website", "requirements": [{"id": "R1", "title": marker, "status": "BAD"}]}),  # schema failure
    ]
    for llm in scenarios:
        client, _ = make_client(llm)
        client.post("/analyze", json={"text": text})
    # validation failures and size-cap rejections as well
    client, _ = make_client(max_body_bytes=200)
    client.post("/analyze", json={"text": marker + "\x00"})
    client.post("/analyze", content=json.dumps({"text": marker * 50}), headers={"content-type": "application/json"})

    logged = "\n".join(r.getMessage() for r in caplog.records)
    assert logged, "expected access log lines"
    assert marker not in logged
    assert "SECRET" not in logged


def test_access_log_contains_only_metadata(caplog):
    caplog.set_level(logging.INFO, logger="briefready.access")
    client, _ = make_client()
    post(client)
    lines = [r.getMessage() for r in caplog.records if r.name == "briefready.access"]
    assert len(lines) == 1
    line = lines[0]
    assert "method=POST" in line and "path=/analyze" in line and "status=200" in line
    assert f"input_length={len(SAMPLE_TEXT)}" in line and "latency_ms=" in line
    assert SAMPLE_TEXT not in line and "Build" not in line
    assert caplog.records[0].created > 0  # timestamp comes from the log record itself


def test_access_log_for_rejected_request_has_no_input_length_and_correct_status(caplog):
    caplog.set_level(logging.INFO, logger="briefready.access")
    client, _ = make_client(rate_limit_per_minute=1)
    post(client)
    post(client)
    lines = [r.getMessage() for r in caplog.records if r.name == "briefready.access"]
    assert "status=200" in lines[0] and "status=429" in lines[1]
    assert "input_length=-" in lines[1]


def test_app_does_not_write_to_disk(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    client, _ = make_client()
    post(client)
    assert list(tmp_path.iterdir()) == []
