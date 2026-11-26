"""Offline, synthetic human-review gate for proposed brand replies. Python 3.10+."""
from dataclasses import dataclass, replace
from datetime import datetime, timezone, timedelta
import hashlib
import json
import unittest


@dataclass(frozen=True)
class Draft:
    tenant: str
    draft_id: str
    source_tenant: str
    source_url: str
    reply: str
    evidence_urls: tuple[str, ...]
    risk_flags: tuple[str, ...] = ()


def fingerprint(draft):
    payload = json.dumps(draft.__dict__, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode()).hexdigest()


def checks(draft):
    issues = []
    if not draft.tenant.strip() or not draft.draft_id.strip():
        issues.append('missing_identity')
    if draft.tenant != draft.source_tenant:
        issues.append('tenant_mismatch')
    if not draft.source_url.startswith('https://'):
        issues.append('missing_https_source')
    if not draft.reply.strip():
        issues.append('empty_reply')
    if not draft.evidence_urls or any(not u.startswith('https://') for u in draft.evidence_urls):
        issues.append('missing_https_evidence')
    if draft.risk_flags:
        issues.append('risk_review_required')
    return tuple(issues)


class ReviewQueue:
    """In-memory demo only. No network, posting, credentials, or durable storage."""
    def __init__(self, reviewers, ttl=timedelta(hours=2)):
        if ttl.total_seconds() <= 0:
            raise ValueError('ttl must be positive')
        self.reviewers = {k: frozenset(v) for k, v in reviewers.items()}
        self.ttl = ttl
        self.approvals = {}
        self.consumed = set()
        self.audit = []

    def approve(self, draft, reviewer, now):
        self._time(now)
        if reviewer not in self.reviewers.get(draft.tenant, ()):
            raise PermissionError('reviewer not authorized for tenant')
        if checks(draft):
            raise ValueError('draft fails review checks')
        key = (draft.tenant, draft.draft_id)
        if key in self.consumed:
            raise ValueError('already exported')
        self.approvals[key] = (fingerprint(draft), reviewer, now)
        self.audit.append(('approved', *key, reviewer, fingerprint(draft)))

    def export_for_manual_publish(self, draft, now):
        self._time(now)
        key = (draft.tenant, draft.draft_id)
        approval = self.approvals.get(key)
        if key in self.consumed:
            raise ValueError('already exported')
        if checks(draft) or approval is None:
            raise ValueError('not approved')
        digest, reviewer, approved_at = approval
        if digest != fingerprint(draft):
            raise ValueError('draft changed; obtain fresh approval')
        if now < approved_at or now - approved_at >= self.ttl:
            raise ValueError('approval not current')
        self.consumed.add(key)
        self.audit.append(('manual_export', *key, reviewer, digest))
        return {'tenant': draft.tenant, 'reply': draft.reply, 'source': draft.source_url,
                'reviewer': reviewer, 'fingerprint': digest, 'action': 'manual_publish_only'}

    @staticmethod
    def _time(now):
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError('timezone-aware time required')


def example():
    return Draft('demo-brand', 'draft-1', 'demo-brand',
                 'https://example.org/synthetic-post',
                 'Thanks for the feedback. Our team is reviewing it.',
                 ('https://example.org/synthetic-evidence',))


class GateTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.draft = example()
        self.q = ReviewQueue({'demo-brand': ['reviewer-1'], 'other-brand': ['reviewer-2']})

    def test_happy_path(self):
        self.q.approve(self.draft, 'reviewer-1', self.now)
        out = self.q.export_for_manual_publish(self.draft, self.now)
        self.assertEqual(out['action'], 'manual_publish_only')
        self.assertEqual(len(self.q.audit), 2)

    def test_no_approval(self):
        with self.assertRaises(ValueError):
            self.q.export_for_manual_publish(self.draft, self.now)

    def test_wrong_reviewer(self):
        with self.assertRaises(PermissionError):
            self.q.approve(self.draft, 'reviewer-2', self.now)

    def test_tenant_mismatch(self):
        self.assertIn('tenant_mismatch', checks(replace(self.draft, source_tenant='other-brand')))

    def test_empty_reply(self):
        self.assertIn('empty_reply', checks(replace(self.draft, reply=' ')))

    def test_missing_evidence(self):
        with self.assertRaises(ValueError):
            self.q.approve(replace(self.draft, evidence_urls=()), 'reviewer-1', self.now)

    def test_bad_source(self):
        self.assertIn('missing_https_source', checks(replace(self.draft, source_url='http://example.org')))

    def test_risk_flag(self):
        with self.assertRaises(ValueError):
            self.q.approve(replace(self.draft, risk_flags=('unverified_claim',)), 'reviewer-1', self.now)

    def test_edit_invalidates_approval(self):
        self.q.approve(self.draft, 'reviewer-1', self.now)
        with self.assertRaises(ValueError):
            self.q.export_for_manual_publish(replace(self.draft, reply='Changed'), self.now)

    def test_expiry_boundary(self):
        self.q.approve(self.draft, 'reviewer-1', self.now)
        with self.assertRaises(ValueError):
            self.q.export_for_manual_publish(self.draft, self.now + timedelta(hours=2))

    def test_future_approval(self):
        self.q.approve(self.draft, 'reviewer-1', self.now)
        with self.assertRaises(ValueError):
            self.q.export_for_manual_publish(self.draft, self.now - timedelta(seconds=1))

    def test_duplicate_export(self):
        self.q.approve(self.draft, 'reviewer-1', self.now)
        self.q.export_for_manual_publish(self.draft, self.now)
        with self.assertRaises(ValueError):
            self.q.export_for_manual_publish(self.draft, self.now)

    def test_naive_time(self):
        with self.assertRaises(ValueError):
            self.q.approve(self.draft, 'reviewer-1', datetime(2026, 1, 1))

    def test_empty_identity(self):
        self.assertIn('missing_identity', checks(replace(self.draft, draft_id='')))

    def test_tenant_key_separation(self):
        self.q.approve(self.draft, 'reviewer-1', self.now)
        other = replace(self.draft, tenant='other-brand', source_tenant='other-brand')
        with self.assertRaises(ValueError):
            self.q.export_for_manual_publish(other, self.now)

    def test_ttl_validation(self):
        with self.assertRaises(ValueError):
            ReviewQueue({}, timedelta(0))


if __name__ == '__main__':
    import sys
    if '--test' in sys.argv:
        unittest.main(argv=[sys.argv[0]])
    else:
        clock = datetime.now(timezone.utc)
        queue = ReviewQueue({'demo-brand': ['reviewer-1']})
        proposal = example()
        queue.approve(proposal, 'reviewer-1', clock)
        print(json.dumps(queue.export_for_manual_publish(proposal, clock), indent=2))
