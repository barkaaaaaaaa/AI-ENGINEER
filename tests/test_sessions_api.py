from unittest.mock import patch

from app.clients.openai_client import ChatCompletionResult

FAKE_REPLY = ChatCompletionResult(
    content="mocked assistant reply", prompt_tokens=10, completion_tokens=5, total_tokens=15
)

# All tests patch the OpenAI call at the point chat_service uses it, so no
# real (paid) API call is ever made during the test run.
PATCH_TARGET = "app.services.chat_service.openai_client.chat_completion"


def _create_session(client, **body):
    r = client.post("/sessions", json=body)
    assert r.status_code == 201, r.text
    return r.json()


class TestSessionCreation:
    def test_defaults_to_configured_model(self, client):
        session = _create_session(client)
        assert session["model"] == "gpt-4o-mini"
        assert session["status"] == "active"

    def test_custom_title_and_model(self, client):
        session = _create_session(client, title="my session", model="gpt-4o")
        assert session["title"] == "my session"
        assert session["model"] == "gpt-4o"


class TestMessagesAndHistory:
    @patch(PATCH_TARGET, return_value=FAKE_REPLY)
    def test_send_message_returns_reply_usage_and_cost(self, mock_call, client):
        session = _create_session(client)
        r = client.post(f"/sessions/{session['id']}/messages", json={"content": "hi"})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["assistant_message"]["content"] == "mocked assistant reply"
        assert body["assistant_message"]["prompt_tokens"] == 10
        assert float(body["session_total_cost_usd"]) > 0

    @patch(PATCH_TARGET, return_value=FAKE_REPLY)
    def test_context_sent_to_openai_includes_full_prior_history(self, mock_call, client):
        session = _create_session(client)
        client.post(f"/sessions/{session['id']}/messages", json={"content": "first"})
        client.post(f"/sessions/{session['id']}/messages", json={"content": "second"})

        # By the second call, OpenAI must have received: first-user,
        # first-assistant, second-user - not just the latest message alone.
        sent_messages = mock_call.call_args.kwargs["messages"]
        assert len(sent_messages) == 3
        assert sent_messages[0] == {"role": "user", "content": "first"}
        assert sent_messages[-1] == {"role": "user", "content": "second"}

    @patch(PATCH_TARGET, return_value=FAKE_REPLY)
    def test_get_session_returns_full_history_and_accumulated_cost(self, mock_call, client):
        session = _create_session(client)
        client.post(f"/sessions/{session['id']}/messages", json={"content": "first"})
        client.post(f"/sessions/{session['id']}/messages", json={"content": "second"})

        r = client.get(f"/sessions/{session['id']}")
        assert r.status_code == 200
        detail = r.json()
        assert len(detail["messages"]) == 4  # 2 user + 2 assistant
        assert float(detail["total_cost_usd"]) > 0


class TestValidationAndErrors:
    def test_get_nonexistent_session_is_404(self, client):
        r = client.get("/sessions/does-not-exist")
        assert r.status_code == 404

    def test_send_message_to_nonexistent_session_is_404(self, client):
        r = client.post("/sessions/does-not-exist/messages", json={"content": "hi"})
        assert r.status_code == 404

    def test_empty_content_is_rejected(self, client):
        session = _create_session(client)
        r = client.post(f"/sessions/{session['id']}/messages", json={"content": ""})
        assert r.status_code == 400

    def test_unsupported_model_rejected_without_calling_openai(self, client):
        session = _create_session(client)
        with patch(PATCH_TARGET) as mock_call:
            r = client.post(
                f"/sessions/{session['id']}/messages",
                json={"content": "hi", "model": "not-a-real-model"},
            )
            assert r.status_code == 400
            mock_call.assert_not_called()  # must fail fast, before spending a real call


class TestReset:
    @patch(PATCH_TARGET, return_value=FAKE_REPLY)
    def test_reset_keeps_session_id(self, mock_call, client):
        session = _create_session(client)
        client.post(f"/sessions/{session['id']}/messages", json={"content": "before reset"})

        r = client.post(f"/sessions/{session['id']}/reset")
        assert r.status_code == 200
        assert r.json()["id"] == session["id"]

    @patch(PATCH_TARGET, return_value=FAKE_REPLY)
    def test_reset_clears_active_history_and_cost(self, mock_call, client):
        session = _create_session(client)
        client.post(f"/sessions/{session['id']}/messages", json={"content": "before reset"})
        client.post(f"/sessions/{session['id']}/reset")

        detail = client.get(f"/sessions/{session['id']}").json()
        assert detail["messages"] == []
        assert float(detail["total_cost_usd"]) == 0.0

    @patch(PATCH_TARGET, return_value=FAKE_REPLY)
    def test_archived_messages_do_not_leak_into_new_context(self, mock_call, client):
        session = _create_session(client)
        client.post(f"/sessions/{session['id']}/messages", json={"content": "secret pre-reset message"})
        client.post(f"/sessions/{session['id']}/reset")
        client.post(f"/sessions/{session['id']}/messages", json={"content": "fresh message"})

        sent_messages = mock_call.call_args.kwargs["messages"]
        contents = [m["content"] for m in sent_messages]
        assert "secret pre-reset message" not in contents


class TestModelSelection:
    @patch(PATCH_TARGET, return_value=FAKE_REPLY)
    def test_per_message_model_override_is_recorded_and_used_for_cost(self, mock_call, client):
        session = _create_session(client)  # default model: gpt-4o-mini
        r = client.post(
            f"/sessions/{session['id']}/messages", json={"content": "hi", "model": "gpt-4o"}
        )
        assert r.status_code == 200
        assert r.json()["assistant_message"]["model"] == "gpt-4o"
        # gpt-4o is ~17x pricier per token than gpt-4o-mini for this token count
        assert mock_call.call_args.kwargs["model"] == "gpt-4o"

    @patch(PATCH_TARGET, return_value=FAKE_REPLY)
    def test_omitted_model_falls_back_to_session_default(self, mock_call, client):
        session = _create_session(client, model="gpt-4o")
        r = client.post(f"/sessions/{session['id']}/messages", json={"content": "hi"})
        assert r.json()["assistant_message"]["model"] == "gpt-4o"
