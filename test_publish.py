"""Offline test for the publishing prototype. No network, no channel, no credentials."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from publish_flow import (PublishingFlow, Publisher, FlowError,
                          DRAFT, PENDING, SCHEDULED, PUBLISHED, FAILED, CANCELLED)

now = [1_000_000]
flow = PublishingFlow(clock=lambda: now[0])
owner, helper = 501, 502
link = flow.connect("@hikaya_test", owner)
print('connect ->', link.link_id, link.state)

post = flow.draft(link.link_id, owner, 'ريل جديد عن إيفرست', now[0] + 600, 'reel.mp4')
print('draft state:', post.state)
assert post.state == DRAFT
preview = post.preview(flow.links)
assert '@hikaya_test' in preview and 'reel.mp4' in preview
print('preview card shown to owner (PASS)')

try:
    flow.approve(post.post_id, owner)
    raise AssertionError('approved before submit')
except FlowError as exc:
    print('cannot publish without approval (PASS):', exc)

try:
    flow.draft(link.link_id, helper, 'بوست من حد تاني', now[0] + 600)
    raise AssertionError('non-owner drafted')
except FlowError as exc:
    print('non-owner cannot draft on the channel link (PASS):', exc)

try:
    flow.draft(link.link_id, owner, 'وقت فات', now[0] - 10)
    raise AssertionError('past time accepted')
except FlowError as exc:
    print('past time refused (PASS):', exc)

flow.submit(post.post_id, owner)
assert flow.posts[post.post_id].state == PENDING
try:
    flow.approve(post.post_id, helper)
    raise AssertionError('non-owner approved')
except FlowError as exc:
    print('only the channel owner approves (PASS):', exc)

flow.approve(post.post_id, owner)
assert flow.posts[post.post_id].state == SCHEDULED
print('approved and scheduled (PASS)')

publisher = Publisher('ok')
assert flow.run_due(publisher) == []          # not due yet
now[0] += 601
sent = flow.run_due(publisher)
assert sent and sent[0].state == PUBLISHED and sent[0].provider_message_id == 'msg-1'
print('published with provider id (PASS):', flow.status(post.post_id))

# a retry must not double-post
assert flow.run_due(publisher) == []
print('second run sends nothing (PASS)')

# failure is reported as failure
fail_post = flow.draft(link.link_id, owner, 'بوست تاني', now[0] + 60)
flow.submit(fail_post.post_id, owner); flow.approve(fail_post.post_id, owner)
now[0] += 61
bad = flow.run_due(Publisher('fail'))
assert bad and bad[0].state == FAILED and bad[0].error
print('provider failure reported (PASS):', flow.status(fail_post.post_id))

# losing rights is checked at execution, not only at approval
rights_post = flow.draft(link.link_id, owner, 'بوست تالت', now[0] + 60)
flow.submit(rights_post.post_id, owner); flow.approve(rights_post.post_id, owner)
flow.links[link.link_id].bot_can_post = False
now[0] += 61
lost = flow.run_due(Publisher('ok'))
assert lost and lost[0].state == FAILED and 'revoked' in lost[0].error
print('rights re-checked at send time (PASS):', flow.status(rights_post.post_id))

# cancel before sending
flow.links[link.link_id].bot_can_post = True
queued = flow.draft(link.link_id, owner, 'بوست هيتلغي', now[0] + 600)
flow.submit(queued.post_id, owner); flow.approve(queued.post_id, owner)
flow.cancel(queued.post_id, owner)
assert flow.posts[queued.post_id].state == CANCELLED
assert flow.run_due(Publisher('ok')) == []
print('queued post cancelled and never sent (PASS)')

# disconnect revokes the link and drops queued work
pending = flow.draft(link.link_id, owner, 'هيتلغي مع الفصل', now[0] + 600)
flow.submit(pending.post_id, owner); flow.approve(pending.post_id, owner)
dropped = flow.disconnect(link.link_id, owner)
assert dropped >= 1 and flow.posts[pending.post_id].state == CANCELLED
try:
    flow.draft(link.link_id, owner, 'بعد الفصل', now[0] + 600)
    raise AssertionError('drafted after revoke')
except FlowError as exc:
    print('disconnect stops new work (PASS):', exc)

print('PASS: publishing flow enforces approval, idempotency, rights, cancel and revoke offline')
