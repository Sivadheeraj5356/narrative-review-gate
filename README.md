# Narrative review gate

I'm Siva Dheeraj, a generalist working across AI engineering and GTM. My work includes agent evaluation, Docker-based test environments, full-stack products, and GTM workflows.

This independent proof of work is for The Narrative Company's engineer role. The company's public workflow describes finding conversations, preparing replies, and letting the customer's team approve and publish. This demo explores one narrow engineering problem in that workflow: making sure a manual publishing handoff still matches the exact draft a tenant's reviewer approved.

## Run

Python 3.10 or later, standard library only:

```sh
python review_gate.py --test
python review_gate.py
```

16 regression tests cover reviewer authorization, tenant separation, required source/evidence links, explicit risk flags, edited drafts, expiry, timezone-aware timestamps, and duplicate exports.

## What it does

- Requires a source and supporting evidence URL for each synthetic proposal.
- Blocks proposals with explicit risk flags. A human must resolve them before a new clean proposal can be approved.
- Binds approval to a SHA-256 fingerprint of the complete draft, including tenant and evidence links.
- Exports a manual-publishing packet only once, while the approval is current.
- Records in-memory approval and export events.

There is deliberately no posting API, autonomous reply generation, account access, or connection to The Narrative Company, X, Slack, or Teams. All examples use invented brands and example.org links.

## Limits

This is a small, single-process prototype, not production software or a claim-verification engine. URL presence does not prove a claim is correct. Risk flags are provided by a caller, not detected automatically. Reviewer names are test fixtures, not authenticated identities. The audit list is mutable and disappears on exit. Duplicate prevention is in-memory only, and there is no concurrency protection.

A real service would need authenticated tenant membership, immutable audit storage, durable idempotency, atomic state transitions, explicit approval revocation, secure URL fetching, evidence validation, and review of privacy and platform requirements. A web review interface is outside this prototype's scope.

## Why this sample

AgentForge focuses on evaluating agents with hidden verifiers and isolated runs. SignalDesk combines ICP scoring, research and human-reviewed outreach drafts. This sample applies that evaluation and workflow mindset to a company whose public-facing replies need a clear human decision before publication.

Independent applicant project. Not affiliated with or endorsed by The Narrative Company.
