import anthropic
import httpx2
import pytest
from conftest import response, text_block, tool_block

from g2c_bridge.actions import ACTIONS
from g2c_bridge.brain import FALLBACK_BETA, MAX_PLAYER_TEXT, MAX_REPLY_TEXT, ClaudeBrain, EchoBrain
from g2c_bridge.config import Settings

REQUEST = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


def status_error(cls, status):
    return cls("boom", response=httpx2.Response(status, request=REQUEST), body=None)


def test_reply_text_and_orders_come_from_the_response(client):
    client.queue(
        response(
            text_block("  On my way! "),
            tool_block("follow", companion="Scout"),
            tool_block("gather", companion="all", resource="sap", amount=3),
        )
    )

    reply = ClaudeBrain(client, Settings()).respond("come and bring sap", {"v": 1})

    assert reply.text == "On my way!"
    assert [(o.action, o.companion, dict(o.params)) for o in reply.orders] == [
        ("follow", "Scout", {}),
        ("gather", "all", {"resource": "sap", "amount": 3}),
    ]


def test_request_shape(client):
    client.queue(response(text_block("ok")))

    ClaudeBrain(client, Settings(model="claude-opus-5-5", effort="low", max_tokens=2048)).respond(
        "hello", {"player": {"location": {"x": 1}}, "companions": []}
    )

    request = client.messages.requests[0]
    assert request["model"] == "claude-opus-5-5"
    assert request["max_tokens"] == 2048
    assert request["output_config"] == {"effort": "low"}
    assert request["betas"] == [FALLBACK_BETA] and request["fallbacks"] == "default"
    assert {tool["name"] for tool in request["tools"]} == set(ACTIONS)
    assert "thinking" not in request and "tool_choice" not in request
    content = request["messages"][-1]["content"]
    assert '"companions": []' in content and "<player_message>\nhello\n</player_message>" in content


def test_fallbacks_can_be_turned_off(client):
    client.queue(response(text_block("ok")))

    ClaudeBrain(client, Settings(fallbacks=False)).respond("hello", None)

    request = client.messages.requests[0]
    assert "betas" not in request and "fallbacks" not in request
    assert "<game_state>\nunavailable\n</game_state>" in request["messages"][-1]["content"]


def test_history_is_replayed_as_plain_text_and_capped(client):
    client.queue(response(text_block("one")), response(text_block("two")), response(text_block("three")))
    brain = ClaudeBrain(client, Settings(history_turns=1))

    brain.respond("first", {"v": 1})
    brain.respond("second", {"v": 1})
    brain.respond("third", {"v": 1})

    assert client.messages.requests[1]["messages"][:2] == [
        {"role": "user", "content": "first"},
        {"role": "assistant", "content": "one"},
    ]
    last = client.messages.requests[2]["messages"]
    assert len(last) == 3 and last[0] == {"role": "user", "content": "second"}


def test_long_player_text_and_reply_are_truncated(client):
    client.queue(response(text_block("y" * 1000)))

    reply = ClaudeBrain(client, Settings()).respond("x" * 2000, None)

    sent = client.messages.requests[0]["messages"][-1]["content"]
    assert "x" * MAX_PLAYER_TEXT in sent and "x" * (MAX_PLAYER_TEXT + 1) not in sent
    assert len(reply.text) == MAX_REPLY_TEXT


def test_invalid_order_from_the_model_is_dropped(client, caplog):
    client.queue(
        response(
            tool_block("gather", companion="all", resource="sap", amount=5000),
            tool_block("teleport", companion="all"),
            tool_block("stay", companion="Scout"),
        )
    )

    reply = ClaudeBrain(client, Settings()).respond("do things", None)

    assert [order.action for order in reply.orders] == ["stay"]
    assert reply.text == "On it."
    assert caplog.text.count("dropped an invalid order") == 2


def test_empty_response_still_says_something(client):
    client.queue(response(text_block("   ")))

    assert ClaudeBrain(client, Settings()).respond("hm", None).text == "..."


def test_refusal_gives_no_orders_and_is_not_remembered(client):
    client.queue(
        response(tool_block("attack", companion="all"), stop_reason="refusal"),
        response(text_block("ok")),
    )
    brain = ClaudeBrain(client, Settings())

    reply = brain.respond("something odd", None)
    brain.respond("hello", None)

    assert reply.orders == [] and "can't help" in reply.text
    assert len(client.messages.requests[1]["messages"]) == 1


def test_cut_off_reply_is_used_and_logged(client, caplog):
    client.queue(response(text_block("Going to"), stop_reason="max_tokens"))

    reply = ClaudeBrain(client, Settings()).respond("go", None)

    assert reply.text == "Going to"
    assert "cut off at max_tokens" in caplog.text


@pytest.mark.parametrize(
    ("error", "said", "logged"),
    [
        (status_error(anthropic.AuthenticationError, 401), "no valid Claude credentials", "ant auth login"),
        (status_error(anthropic.RateLimitError, 429), "Too many requests", "rate limited"),
        (status_error(anthropic.InternalServerError, 500), "Something went wrong", "Claude API error 500"),
        (status_error(anthropic.BadRequestError, 400), "Something went wrong", "Claude API error 400"),
        (anthropic.APIConnectionError(request=REQUEST), "can't reach my brain", "could not reach"),
        (anthropic.APITimeoutError(request=REQUEST), "can't reach my brain", "could not reach"),
    ],
)
def test_api_failures_become_a_spoken_reply(client, caplog, error, said, logged):
    client.queue(error, response(text_block("back")))
    brain = ClaudeBrain(client, Settings())

    reply = brain.respond("hello", None)

    assert said in reply.text and reply.orders == []
    assert logged in caplog.text
    # The failed turn is not remembered, and the next one works.
    assert brain.respond("again", None).text == "back"
    assert len(client.messages.requests[1]["messages"]) == 1


def test_echo_brain_needs_no_client():
    brain = EchoBrain()

    follow = brain.respond("Follow me please", None)
    chat = brain.respond("how are you?", None)
    needs_params = brain.respond("gather sap", None)
    empty = brain.respond("   ", None)

    assert [(o.action, o.companion) for o in follow.orders] == [("follow", "all")]
    assert follow.text == "(dry run) heard: Follow me please"
    assert chat.orders == [] and needs_params.orders == [] and empty.orders == []
