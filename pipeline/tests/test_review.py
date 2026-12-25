"""Tests for review state transitions and the publish gate (pure logic)."""

from __future__ import annotations

import pytest

from boosternews.review import (
    PublishGateError,
    assert_audio_present,
    assert_publishable,
    decision_to_status,
    episode_audio_ready,
    should_narrate_on_approval,
    should_narrate_on_generation,
)


def test_decision_maps_to_status():
    assert decision_to_status("approve") == "approved"
    assert decision_to_status("reject") == "rejected"
    assert decision_to_status("request_edit") == "needs_edit"


def test_unknown_decision_rejected():
    with pytest.raises(KeyError):
        decision_to_status("yolo")


@pytest.mark.parametrize("status", ["pending_review", "rejected", "needs_edit", "published"])
def test_publish_gate_blocks_unapproved(status):
    with pytest.raises(PublishGateError):
        assert_publishable(status)


def test_publish_gate_allows_approved():
    # Should not raise.
    assert_publishable("approved")


# ── Narration-on-approval policy ────────────────────────────────────────────
def _narrate(**kw):
    base = {
        "channel": "podcast",
        "decision": "approve",
        "language": "pt-BR",
        "primary_language": "pt-BR",
        "secondary_enabled": False,
    }
    return should_narrate_on_approval(**{**base, **kw})


def test_approving_primary_podcast_narrates():
    assert _narrate() is True


@pytest.mark.parametrize("decision", ["reject", "request_edit"])
def test_only_approval_narrates(decision):
    assert _narrate(decision=decision) is False


@pytest.mark.parametrize("channel", ["blog", "newsletter"])
def test_only_podcast_narrates(channel):
    assert _narrate(channel=channel) is False


def test_secondary_language_needs_the_flag():
    assert _narrate(language="en") is False
    assert _narrate(language="en", secondary_enabled=True) is True


# ── Narration-on-generation policy ──────────────────────────────────────────
@pytest.mark.parametrize(
    ("provider", "language", "secondary", "expected"),
    [
        ("local", "pt-BR", False, True),
        ("local", "en", True, True),
        ("local", "en", False, False),
        ("custom", "pt-BR", True, False),  # may bill per character: wait for approval
        ("custom", "en", True, False),
    ],
)
def test_narrates_on_generation_only_with_home_worker(provider, language, secondary, expected):
    assert (
        should_narrate_on_generation(
            provider=provider,
            language=language,
            primary_language="pt-BR",
            secondary_enabled=secondary,
        )
        is expected
    )


@pytest.mark.parametrize(("provider", "queued"), [("local", ["ep-1"]), ("custom", [])])
def test_persisting_a_generated_draft_queues_narration(monkeypatch, provider, queued):
    from types import SimpleNamespace

    from boosternews import generate

    calls = []
    settings = SimpleNamespace(
        narration_provider=provider,
        primary_language_code="pt-BR",
        narration_secondary_enabled=True,
    )
    monkeypatch.setattr(generate, "get_settings", lambda: settings)
    monkeypatch.setattr(generate.repo, "upsert_draft", lambda *a: "draft-1")
    monkeypatch.setattr(generate.repo, "upsert_episode", lambda *a: "ep-1")
    monkeypatch.setattr(
        generate.repo, "update_script_and_renarrate", lambda conn, ep, script: calls.append(ep)
    )
    generate._persist_language(
        None,
        topic_id="t",
        language="pt-BR",
        title="T",
        blog_md="b",
        blurb="n",
        script="s",
        show_notes="sn",
        meta={},
        voice_id="tiago",
    )
    assert calls == queued


# ── Audio gate ──────────────────────────────────────────────────────────────
@pytest.mark.parametrize("url", [None, "", "   "])
def test_audio_gate_blocks_silent_episode(url):
    assert episode_audio_ready(url) is False
    with pytest.raises(PublishGateError):
        assert_audio_present(url)


def test_audio_gate_allows_narrated_episode():
    assert episode_audio_ready("https://example.com/a.mp3") is True
    assert_audio_present("https://example.com/a.mp3")  # should not raise
