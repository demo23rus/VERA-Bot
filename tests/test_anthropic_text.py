import os
from types import SimpleNamespace

import pytest
from anthropic.types import TextBlock, ThinkingBlock

os.environ.setdefault("TELEGRAM_OWNER_ID", "1")
os.environ.setdefault("MAX_TOKEN", "test-token")
os.environ.setdefault("OPENAI_KEY", "test-openai-key")
os.environ.setdefault("ANTHROPIC_KEY", "test-anthropic-key")

import vera_bot
import vera_max_bot


@pytest.mark.parametrize("module", [vera_bot, vera_max_bot])
def test_reads_only_text_in_original_order(module):
    thinking = ThinkingBlock(type="thinking", thinking="not for publication", signature="synthetic")
    message = SimpleNamespace(content=[
        thinking, TextBlock(type="text", text="Первая часть."),
        SimpleNamespace(type="tool_use", text="not for publication"),
        TextBlock(type="text", text=" "),
        TextBlock(type="text", text="Вторая часть."),
    ])
    assert module._anthropic_text(message) == "Первая часть.\nВторая часть."


@pytest.mark.parametrize("module", [vera_bot, vera_max_bot])
def test_preserves_a_single_text_block_verbatim(module):
    message = SimpleNamespace(content=[TextBlock(type="text", text=" Текст\n")])
    assert module._anthropic_text(message) == " Текст\n"


@pytest.mark.parametrize("module", [vera_bot, vera_max_bot])
@pytest.mark.parametrize("content", [[], [SimpleNamespace(type="thinking")], [TextBlock(type="text", text=" ")]])
def test_missing_text_fails_without_exposing_content(module, content):
    with pytest.raises(ValueError, match="no text blocks"):
        module._anthropic_text(SimpleNamespace(content=content))


@pytest.mark.parametrize("module", [vera_bot, vera_max_bot])
def test_morning_channel_generator_accepts_mixed_response(module, monkeypatch):
    import asyncio

    expected = "Это синтетическая проверка утренней публикации. " * 4
    message = SimpleNamespace(content=[
        ThinkingBlock(type="thinking", thinking="not for publication", signature="synthetic"),
        TextBlock(type="text", text=expected),
    ])
    calls = []

    def fake_create(**kwargs):
        calls.append((kwargs["model"], kwargs["max_tokens"], kwargs["extra_body"]))
        return message

    async def fake_create_async(**kwargs):
        return fake_create(**kwargs)

    if module is vera_bot:
        monkeypatch.setattr(module, "claude_messages_create", fake_create_async)
    else:
        monkeypatch.setattr(module.claude_client.messages, "create", fake_create)
        monkeypatch.setattr(module, "get_channel_cta", lambda *args: ("", None, None))

    captured = []
    def fake_polish(text, *args, **kwargs):
        captured.append(text)
        return text

    monkeypatch.setattr(module, "recent_channel_topics", lambda *_: "")
    monkeypatch.setattr(module, "recent_channel_history", lambda: [])
    monkeypatch.setattr(module, "polish_channel_text", fake_polish)
    monkeypatch.setattr(module, "_channel_post_is_valid", lambda *_: True)
    monkeypatch.setattr(module, "_is_channel_text_duplicate", lambda *_: (False, ""))
    monkeypatch.setattr(module, "_channel_opening_or_closing_repeats", lambda *_: False)

    result = asyncio.run(module.generate_channel_post("QA only", "morning", "утренняя молитва"))
    assert calls == [("claude-sonnet-5-5", 520, {"thinking": {"type": "between_tools"}})]
    assert captured == [expected.strip()]
    assert result[0] == expected.strip()
