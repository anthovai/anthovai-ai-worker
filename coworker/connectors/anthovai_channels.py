"""Anthovai channel connectors — LINE, Facebook Pages, Instagram, TikTok, YouTube, X.

The channels a Thai business actually lives on. Upstream ships Slack/Telegram/
WhatsApp; a studio here gets its leads over LINE OA and Facebook Messenger, posts
on Instagram and TikTok, and the Client Worker is blind to all four until they
exist as connectors.

Declared support, deliberately short of live wiring: each descriptor gives the
connector a card in the Integrations catalog, credential fields with real
validation (the validator calls the platform's whoami endpoint, so a pasted token
is confirmed working before it is stored), and setup instructions. Message
send/receive tools come later, when a channel is wired for real — a card that
stores a verified credential today is exactly the "support it first, connect it
later" state the rest of the roster was built in.

Kept out of upstream's descriptors.py on purpose (same reason as tests_anthovai/):
this file is ours entirely, and descriptors.py only gains the three-line import
hook, so an upstream fetch never merges against our catalog.
"""

from __future__ import annotations

from .descriptors import (
    ConnectorDescriptor,
    Field,
    ValidationResult,
    _validate_whoami,
    register_descriptor,
)


def _validate_line(creds: dict) -> ValidationResult:
    # A channel access token can always read its own bot info; cheapest true check.
    return _validate_whoami(
        "GET",
        "https://api.line.me/v2/bot/info",
        headers={"Authorization": f"Bearer {creds.get('channel_access_token', '')}"},
        identity=lambda d: f"@{d.get('basicId', '').lstrip('@')} ({d.get('displayName', '')})",
    )


def _validate_facebook_page(creds: dict) -> ValidationResult:
    # A Page access token identifies as the Page itself.
    return _validate_whoami(
        "GET",
        "https://graph.facebook.com/v21.0/me?fields=name,id",
        headers={"Authorization": f"Bearer {creds.get('page_access_token', '')}"},
        identity=lambda d: f"{d['name']} (page {d['id']})",
    )


def _validate_instagram(creds: dict) -> ValidationResult:
    # Instagram Business rides on the Facebook Graph: the IG user id plus a Page-linked
    # token. Reading the username proves both the token and the id at once.
    ig_id = creds.get("ig_user_id", "")
    return _validate_whoami(
        "GET",
        f"https://graph.facebook.com/v21.0/{ig_id}?fields=username",
        headers={"Authorization": f"Bearer {creds.get('access_token', '')}"},
        identity=lambda d: f"@{d['username']}",
    )


def _validate_tiktok(creds: dict) -> ValidationResult:
    # TikTok Business API: user/info echoes the account the token belongs to.
    return _validate_whoami(
        "GET",
        "https://business-api.tiktok.com/open_api/v1.3/user/info/",
        headers={"Access-Token": creds.get("access_token", "")},
        identity=lambda d: d["data"]["display_name"],
    )


def _validate_youtube(creds: dict) -> ValidationResult:
    # A Google OAuth token with youtube.readonly can always read its own channel;
    # mine=true proves the token AND names the channel in one call.
    return _validate_whoami(
        "GET",
        "https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true",
        headers={"Authorization": f"Bearer {creds.get('access_token', '')}"},
        identity=lambda d: d["items"][0]["snippet"]["title"],
    )


def _validate_x(creds: dict) -> ValidationResult:
    # OAuth 2.0 user-context token; users/me echoes the account it belongs to.
    return _validate_whoami(
        "GET",
        "https://api.x.com/2/users/me",
        headers={"Authorization": f"Bearer {creds.get('access_token', '')}"},
        identity=lambda d: "@" + d["data"]["username"],
    )


ANTHOVAI_CHANNEL_DESCRIPTORS: list[ConnectorDescriptor] = [
    ConnectorDescriptor(
        name="line",
        title="LINE",
        icon="◇",
        blurb="LINE Official Account — where Thai clients actually message a business.",
        auth="token",
        two_way=False,  # flips to True when the webhook listener is wired
        brand_color="#06c755",
        logo="line",
        aliases=("line oa", "official account", "ไลน์"),
        fields=[
            Field(
                "channel_access_token",
                "Channel access token",
                secret=True,
                help="Long-lived token from the Messaging API tab of your LINE Developers channel.",
            ),
            Field(
                "channel_secret",
                "Channel secret",
                secret=True,
                required=False,
                help="Needed later for inbound webhooks; optional while outbound-only.",
            ),
        ],
        instructions=[
            "Create a Messaging API channel at developers.line.biz (it attaches to your LINE OA).",
            "On the Messaging API tab, issue a channel access token (long-lived) and paste it below.",
            "Copy the channel secret too if you plan to receive messages — it verifies webhook signatures.",
            "Inbound messages need a public webhook URL; until that is deployed this connector is outbound-only.",
        ],
        validate=_validate_line,
    ),
    ConnectorDescriptor(
        name="facebook",
        title="Facebook Page",
        icon="◈",
        blurb="Your Facebook Page — Messenger inbox and page posts via the Graph API.",
        auth="token",
        two_way=False,
        brand_color="#1877f2",
        logo="facebook",
        aliases=("messenger", "fb", "page", "เฟส", "เฟซบุ๊ก"),
        fields=[
            Field(
                "page_access_token",
                "Page access token",
                secret=True,
                help="A long-lived Page token from your Meta app (pages_messaging + pages_manage_posts).",
            ),
            Field(
                "page_id",
                "Page ID",
                required=False,
                help="Found in the Page's About section; optional — the token identifies the Page.",
            ),
        ],
        instructions=[
            "Create a Meta app at developers.facebook.com and add the Messenger product.",
            "Link your Page and generate a Page access token; exchange it for a long-lived one.",
            "Paste the token below — validation confirms which Page it belongs to.",
            "Replying to Messenger conversations needs app review for pages_messaging before going live to the public.",
        ],
        validate=_validate_facebook_page,
    ),
    ConnectorDescriptor(
        name="instagram",
        title="Instagram",
        icon="◉",
        blurb="Instagram Business account — DMs, comments, and media via the Graph API.",
        auth="token",
        two_way=False,
        brand_color="#e4405f",
        logo="instagram",
        aliases=("ig", "insta", "ไอจี"),
        fields=[
            Field(
                "access_token",
                "Access token",
                secret=True,
                help="The same long-lived token as your linked Facebook Page (Instagram rides on the FB Graph).",
            ),
            Field(
                "ig_user_id",
                "Instagram user ID",
                help="The numeric IG Business account id (from GET /me/accounts?fields=instagram_business_account).",
            ),
        ],
        instructions=[
            "Convert the Instagram account to a Business account and link it to your Facebook Page.",
            "In your Meta app, add Instagram Graph API and grant instagram_basic (+ instagram_manage_messages for DMs).",
            "Find the IG user id via the Page's instagram_business_account field, then paste both values below.",
        ],
        validate=_validate_instagram,
    ),
    ConnectorDescriptor(
        name="tiktok",
        title="TikTok",
        icon="◆",
        blurb="TikTok Business account — comments and post insights via the Business API.",
        auth="token",
        two_way=False,
        brand_color="#010101",
        logo="tiktok",
        aliases=("ติ๊กต๊อก", "tik tok"),
        fields=[
            Field(
                "access_token",
                "Access token",
                secret=True,
                help="OAuth access token from your TikTok for Business developer app.",
            ),
        ],
        instructions=[
            "Register a developer app at business-api.tiktok.com and request the user.info.basic scope.",
            "Complete the OAuth flow for the business account and paste the access token below.",
            "TikTok tokens expire — expect to refresh them until the managed OAuth flow is built.",
        ],
        validate=_validate_tiktok,
    ),
    ConnectorDescriptor(
        name="youtube",
        title="YouTube",
        icon="▷",
        blurb="Your YouTube channel — video performance and comments via the Data API.",
        auth="token",
        two_way=False,
        brand_color="#ff0000",
        logo="youtube",
        aliases=("yt", "ยูทูป", "ยูทู้ป"),
        fields=[
            Field(
                "access_token",
                "Access token",
                secret=True,
                help="A Google OAuth access token with the youtube.readonly scope "
                "(the same self-owned OAuth client as Gmail can grant it).",
            ),
        ],
        instructions=[
            "Enable the YouTube Data API v3 on the same Google Cloud project as your Gmail OAuth client.",
            "Add the youtube.readonly scope to the consent screen and re-run the OAuth flow.",
            "Paste the access token below — validation confirms which channel it belongs to.",
            "Google access tokens expire hourly; the managed refresh (like Gmail's) arrives when the channel is wired live.",
        ],
        validate=_validate_youtube,
    ),
    ConnectorDescriptor(
        name="x",
        title="X (Twitter)",
        icon="✕",
        blurb="Your X account — posts, replies, and mentions via the v2 API.",
        auth="token",
        two_way=False,
        brand_color="#000000",
        logo="x",
        aliases=("twitter", "ทวิตเตอร์", "เอ็กซ์"),
        fields=[
            Field(
                "access_token",
                "Access token",
                secret=True,
                help="OAuth 2.0 user-context access token from your X developer app "
                "(users.read + tweet.read scopes).",
            ),
        ],
        instructions=[
            "Create an app at developer.x.com and enable OAuth 2.0 with the users.read and tweet.read scopes.",
            "Complete the authorization flow for the account and paste the access token below.",
            "X tokens expire after ~2 hours unless issued with offline.access — expect to refresh them until the managed flow is built.",
        ],
        validate=_validate_x,
    ),
]


def register_all() -> None:
    for descriptor in ANTHOVAI_CHANNEL_DESCRIPTORS:
        register_descriptor(descriptor)
    register_catalog_copy()


def register_catalog_copy() -> None:
    """Pre-connect About / Access copy for our channels, injected into the shared
    catalog-copy dicts the same way the descriptors are injected — no edit to
    upstream's catalog_copy.py. Access bullets state what the connector can do
    TODAY (store and verify a credential; no message tools yet), because
    overclaiming on this page is a product bug."""
    from . import catalog_copy

    catalog_copy.ABOUT.update(
        {
            "line": "Connect your LINE Official Account — the channel Thai "
            "clients actually message a business on. Verifies the channel "
            "token, then unlocks OUTBOUND tools: push to one recipient, "
            "broadcast to followers, and quota checks. Receiving messages "
            "arrives when the inbound webhook is wired.",
            "facebook": "Connect your Facebook Page over the Graph API. "
            "Verifies the Page token now; Messenger and post tools arrive "
            "when the channel is wired live.",
            "instagram": "Connect your Instagram Business account (via its "
            "linked Facebook Page). Verifies the token and account id now; "
            "DM and media tools arrive when the channel is wired live.",
            "tiktok": "Connect your TikTok Business account. Verifies the "
            "access token now; comment and insight tools arrive when the "
            "channel is wired live.",
            "youtube": "Connect your YouTube channel over the Data API. "
            "Verifies the token and names the channel now; performance and "
            "comment tools arrive when the channel is wired live.",
            "x": "Connect your X (Twitter) account over the v2 API. Verifies "
            "the token now; post and mention tools arrive when the channel "
            "is wired live.",
        }
    )
    catalog_copy.ACCESS.update(
        {
            "line": [
                "Verifies the channel access token against your LINE OA.",
                "Stores the credential on this computer only.",
                "Can SEND: push to one id, broadcast to followers — every send waits "
                "for approval unless a standing rule pins that exact recipient; "
                "broadcast always asks.",
                "Cannot receive messages yet — inbound needs the webhook, not wired.",
            ],
            "facebook": [
                "Verifies the Page access token and shows which Page it belongs to.",
                "Stores the credential on this computer only.",
                "No message or post tools yet — it cannot read or write anything on the Page.",
            ],
            "instagram": [
                "Verifies the token against your Instagram Business account.",
                "Stores the credential on this computer only.",
                "No DM or media tools yet — it cannot read or post anything.",
            ],
            "tiktok": [
                "Verifies the access token against your TikTok Business account.",
                "Stores the credential on this computer only.",
                "No comment or insight tools yet — it cannot read or post anything.",
            ],
            "youtube": [
                "Verifies the access token against your YouTube channel.",
                "Stores the credential on this computer only.",
                "No video or comment tools yet — it cannot read or post anything.",
            ],
            "x": [
                "Verifies the access token against your X account.",
                "Stores the credential on this computer only.",
                "No post or mention tools yet — it cannot read or post anything.",
            ],
        }
    )
