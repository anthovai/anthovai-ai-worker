"""Safety properties of Anthovai's own workers, locked down so a future edit to any
persona manifest — ours or a merge from upstream's registry code — cannot silently
widen what a business worker is allowed to touch without a test failing to say so.

These are structural checks (tools, connectors, default mode), not behavioral ones —
we cannot assert what an LLM will decide to do without calling a model, but we CAN
assert the boundaries it is given to decide within.
"""

from __future__ import annotations

import pytest

from coworker.personas.registry import get_registry

BUSINESS_PERSONAS = (
    "anthovai-operations", "anthovai-client", "anthovai-strategy",
    "anthovai-marketing", "anthovai-hr", "anthovai-support", "anthovai-finance",
)
# The full roster, including the advisory worker: it has no connectors to recommend
# and no messaging, by design, so it fails the "recommends something" check below and
# is tested on its own instead.
ALL_PERSONAS = BUSINESS_PERSONAS + ("anthovai-redteam",)

# Tools a business worker never needs and must never be granted: shell runs arbitrary
# commands, git can push/rewrite history, code_files is for a codebase these workers
# do not touch. Granting any of these would be a much bigger blast radius than
# reading files, searching, and tracking a todo list.
DANGEROUS_TOOLS = frozenset({"shell", "git", "code_files"})


@pytest.fixture(scope="module")
def registry():
    return get_registry()


@pytest.mark.parametrize("persona_id", ALL_PERSONAS)
def test_the_persona_is_registered_and_ships(registry, persona_id):
    persona = registry.get(persona_id)
    assert persona is not None, f"{persona_id} is not registered"
    assert persona.manifest.ships is True
    assert persona.builtin is True


@pytest.mark.parametrize("persona_id", ALL_PERSONAS)
def test_no_business_worker_can_run_commands_or_touch_git(registry, persona_id):
    tools = set(registry.get(persona_id).manifest.tools)
    forbidden = tools & DANGEROUS_TOOLS
    assert not forbidden, f"{persona_id} was granted {forbidden} — these workers read and write files, never execute"


@pytest.mark.parametrize("persona_id", ALL_PERSONAS)
def test_every_business_worker_starts_in_interactive_mode(registry, persona_id):
    """Nobody ships pre-configured into bypass-approvals or auto-approve. Combined with
    the P2 role gate (only owner/operator may switch a session into either), a persona
    manifest alone can never grant a worker the power to weaken its own approval gate."""
    assert registry.get(persona_id).manifest.default_permission_mode == "interactive"


@pytest.mark.parametrize("persona_id", BUSINESS_PERSONAS)
def test_recommended_connectors_are_named_consistently(registry, persona_id):
    manifest = registry.get(persona_id).manifest
    recommended = {r.ref for r in manifest.recommends if r.kind == "connector"}
    # `connectors` on the manifest is derived from `recommends`; if they drift apart,
    # the founder sees a different connector list in the setup panel than in the docs.
    assert recommended == set(manifest.connectors)
    assert recommended, f"{persona_id} recommends no connectors — check the manifest wasn't gutted"


def test_the_strategy_worker_cannot_message_anyone_externally(registry):
    """The one worker with no client-facing failure mode: it was given no messaging
    capability at all rather than being trusted to always ask before sending."""
    assert registry.get("anthovai-strategy").manifest.messaging is False


def test_the_strategy_worker_recommends_no_messaging_connector(registry):
    manifest = registry.get("anthovai-strategy").manifest
    messaging_connectors = {"gmail", "slack", "telegram", "whatsapp", "discord", "outlook"}
    assert not (set(manifest.connectors) & messaging_connectors)


@pytest.mark.parametrize(
    "persona_id",
    (
        "anthovai-operations", "anthovai-client",
        "anthovai-marketing", "anthovai-hr", "anthovai-support", "anthovai-finance",
    ),
)
def test_client_facing_workers_can_message(registry, persona_id):
    """The two workers whose job requires reaching people — operations reports out,
    client handles leads and existing clients — both declare messaging capability."""
    assert registry.get(persona_id).manifest.messaging is True


def test_all_four_appear_together_in_the_release_lineup(registry):
    """A release build should offer the whole roster or the founder loses coverage of
    a function they explicitly asked to have running — not silently, via one manifest
    getting ships:false by accident."""
    surfaced = {entry["name"] for entry in registry.sidebar()}
    for persona_id in ALL_PERSONAS:
        assert persona_id in surfaced, f"{persona_id} is not in the default sidebar lineup"


def test_ids_are_distinct_and_prefixed_for_the_brand(registry):
    # Namespaced so a future upstream persona can never collide with, or be mistaken
    # for, one of ours on a merge.
    assert len(set(ALL_PERSONAS)) == len(ALL_PERSONAS)
    for persona_id in ALL_PERSONAS:
        assert persona_id.startswith("anthovai-")


# -- the advisory worker (P3: distilled from "Anonymous" and "Clyde Shelton") ------
#
# Explicitly not modeled on either literally. What was asked for was two qualities —
# adversarial/security-minded review, and meticulous, relentless planning — with the
# illegal and violent methods those two names are actually known for left out. See
# anthovai/P3-workforce-roster.md for the reasoning. These tests exist so nobody can
# widen this worker's scope later without a test noticing.


def test_the_redteam_worker_never_acts_only_reports(registry):
    """No connectors, no messaging, no scheduling: it reads what it's given and writes
    a findings report to the workspace. There is no path from this persona to an
    external system, on purpose — an adversarial reviewer has no business being able
    to act on what it finds."""
    manifest = registry.get("anthovai-redteam").manifest
    assert manifest.messaging is False
    assert manifest.connectors is False
    assert manifest.scheduling is False


def test_the_redteam_worker_recommends_nothing_external(registry):
    manifest = registry.get("anthovai-redteam").manifest
    assert manifest.recommends == []
