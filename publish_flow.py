"""Offline prototype of Sanad's permissions-based publishing flow.

Nothing here talks to Telegram, Meta or TikTok. It is a state machine plus the
guards the real integration must keep, so the flow can be reviewed before any
account is connected.

Rules encoded:
- the owner of the channel link is the only approver;
- the exact text, channel and time are frozen into the preview before approval;
- approval is required before scheduling, and scheduling before sending;
- every send carries an idempotency key so a retry cannot double-post;
- a queued post can be cancelled before it is sent;
- rights are re-checked at execution time, not only at approval;
- disconnect revokes the link and drops queued posts;
- failures are reported as failures, never as "done".
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable

DRAFT, PENDING, SCHEDULED, SENDING, PUBLISHED, FAILED, CANCELLED = (
    "draft", "pending_approval", "scheduled", "sending", "published", "failed", "cancelled")

LINK_ACTIVE, LINK_REVOKED = "active", "revoked"


class FlowError(RuntimeError):
    pass


@dataclass
class ChannelLink:
    link_id: str
    channel: str
    owner_id: int
    bot_can_post: bool = True
    state: str = LINK_ACTIVE

    def active_for(self, user_id: int) -> bool:
        return self.state == LINK_ACTIVE and self.owner_id == user_id and self.bot_can_post


@dataclass
class Post:
    post_id: str
    link_id: str
    author_id: int
    text: str
    when: int
    media_name: str | None = None
    state: str = DRAFT
    approved_by: int | None = None
    idempotency_key: str = ""
    attempts: int = 0
    provider_message_id: str | None = None
    error: str | None = None
    history: list = field(default_factory=list)

    def preview(self, links: dict) -> str:
        link = links[self.link_id]
        stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(self.when))
        media = f"\nمرفق: {self.media_name}" if self.media_name else ""
        return (f"مسودة بوست\nالقناة: {link.channel}\nالميعاد: {stamp}\n"
                f"النص:\n{self.text}{media}\nالحالة: {self.state}")


class Publisher:
    """Stands in for the provider. Returns a provider message id or raises."""

    def __init__(self, outcome: str = "ok"):
        self.outcome = outcome
        self.sent: list[tuple[str, str]] = []

    def send(self, channel: str, text: str, key: str) -> str:
        if any(existing == key for _, existing in self.sent):
            raise FlowError("duplicate idempotency key")
        if self.outcome == "fail":
            raise FlowError("provider rejected the post")
        if self.outcome == "lost_rights":
            raise FlowError("bot is no longer an admin in this channel")
        self.sent.append((channel, key))
        return f"msg-{len(self.sent)}"


class PublishingFlow:
    def __init__(self, clock: Callable[[], float] = time.time):
        self.links: dict[str, ChannelLink] = {}
        self.posts: dict[str, Post] = {}
        self.clock = clock
        self._seq = 0

    # -- links -------------------------------------------------------
    def connect(self, channel: str, owner_id: int) -> ChannelLink:
        self._seq += 1
        link = ChannelLink(link_id=f"L{self._seq}", channel=channel, owner_id=owner_id)
        self.links[link.link_id] = link
        return link

    def disconnect(self, link_id: str, by_user: int) -> int:
        link = self.links[link_id]
        if link.owner_id != by_user:
            raise FlowError("only the owner can disconnect")
        link.state = LINK_REVOKED
        dropped = 0
        for post in self.posts.values():
            if post.link_id == link_id and post.state in {SCHEDULED, PENDING, DRAFT}:
                post.state = CANCELLED
                dropped += 1
        return dropped

    # -- posts -------------------------------------------------------
    def draft(self, link_id: str, author_id: int, text: str, when: int,
              media_name: str | None = None) -> Post:
        link = self.links[link_id]
        if not link.active_for(author_id):
            raise FlowError("channel link is not active for this user")
        if not text.strip():
            raise FlowError("empty post")
        if when <= int(self.clock()):
            raise FlowError("the scheduled time is in the past")
        self._seq += 1
        post = Post(post_id=f"P{self._seq}", link_id=link_id, author_id=author_id,
                    text=text.strip(), when=when, media_name=media_name)
        self.posts[post.post_id] = post
        return post

    def submit(self, post_id: str, by_user: int) -> Post:
        post = self.posts[post_id]
        if post.state != DRAFT:
            raise FlowError("only a draft can be submitted")
        if post.author_id != by_user:
            raise FlowError("only the author can submit")
        post.state = PENDING
        return post

    def approve(self, post_id: str, by_user: int) -> Post:
        post = self.posts[post_id]
        link = self.links[post.link_id]
        if post.state != PENDING:
            raise FlowError("nothing waiting for approval")
        if not link.active_for(by_user):
            raise FlowError("only the channel owner can approve")
        post.state = SCHEDULED
        post.approved_by = by_user
        post.idempotency_key = f"{post.post_id}:{post.when}:{post.text[:40]}"
        return post

    def cancel(self, post_id: str, by_user: int) -> Post:
        post = self.posts[post_id]
        if post.state in {PUBLISHED, FAILED, CANCELLED}:
            raise FlowError("this post is already closed")
        link = self.links[post.link_id]
        if by_user not in {post.author_id, link.owner_id}:
            raise FlowError("not allowed to cancel")
        post.state = CANCELLED
        return post

    def run_due(self, publisher: Publisher) -> list[Post]:
        """Send what is due. Re-checks rights, records the provider answer."""
        results = []
        for post in self.posts.values():
            if post.state != SCHEDULED or post.when > int(self.clock()):
                continue
            link = self.links[post.link_id]
            if not link.active_for(link.owner_id):
                post.state = FAILED
                post.error = "channel link revoked or bot lost posting rights"
                results.append(post)
                continue
            post.state = SENDING
            post.attempts += 1
            try:
                post.provider_message_id = publisher.send(link.channel, post.text, post.idempotency_key)
                post.state = PUBLISHED
                post.error = None
            except FlowError as exc:
                post.state = FAILED
                post.error = str(exc)
            results.append(post)
        return results

    def status(self, post_id: str) -> dict:
        post = self.posts[post_id]
        return {"state": post.state, "attempts": post.attempts,
                "provider_message_id": post.provider_message_id, "error": post.error}
