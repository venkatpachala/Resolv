# Section 2 merchant onboarding and brand configuration

Section 2 connects Pritam’s existing V3 brand wizard, merchant home, and Brand & widget settings to the canonical FastAPI gateway. The merchant’s account session determines the tenant. The same profile service supports the browser forms and the settings API.

The branch `feat/product-onboarding` starts from published Section 1 merge `211076af8987524a85d7e7c414c08ff8b2927a0c`. PR #25 merged integration head `4261e7e1d868c3c5ba65690b8b4d83e32cec5a88`. The main release gate and free-host qualification succeeded on the merge commit. The fresh local baseline passed 482 Python tests. Pritam’s remote `PRITAM.EXE/local-dev` still resolves to `658f8bedc28ca79a9965f0dbb5ee516b90386e20`, the source already reviewed for Section 1. [Section 1 merge](https://github.com/venkatpachala/Resolv/pull/25) · [Release gate](https://github.com/venkatpachala/Resolv/actions/runs/52109472565) · [Free-host qualification](https://github.com/venkatpachala/Resolv/actions/runs/52109472561)

The V3 screen inventory includes `setup_brand.html`, `brand.html`, `_brand_fields.html`, `_wizard.html`, `_console.html`, and `home.html`. The collaborator’s original `resolv/web/app_routes.py`, `resolv/brand/profile.py`, and `resolv/brand/setup.py` are behavior references. The integration uses the established tenant profile, dashboard and setup projections. Canonical migrations 001–005 remain the schema baseline.

- [Requirements and boundaries](requirements.md)
- [High-level design and source audit](high-level-design.md)
- [Low-level design](low-level-design.md)
- [API contracts](api-contracts.md)
- [Profile persistence and concurrency](profile-persistence.md)
- [Setup states and resume behavior](onboarding-state-machine.md)
- [Frontend integration](frontend-integration.md)
- [Logo storage proposal](logo-storage-proposal.md)
- [Developer setup](developer-setup.md)
- [Manual acceptance](manual-acceptance-checklist.md)
- [Qualification evidence](qualification-report.md)

The local implementation is for owner review. The logo control is deferred. Policy import, full Test and widget launch experiences, installation verification, and provider activation keep their own qualification boundaries.

## Owner-review audit

[Functional inventory](section2-functional-inventory.md) · [High-level design](section2-hld.md) · [Low-level design](section2-lld.md) · [Reviewed API contracts](section2-api-contracts.md) · [State machine](section2-state-machine.md) · [Concurrency review](section2-concurrency-review.md) · [Security review](section2-security-review.md)
