# Onboarding state and resume

The gateway derives the first unfinished step from the current tenant’s committed settings, active knowledge, current Test acceptance and installation state. There is no separate persisted wizard cursor.

| First unmet prerequisite | Entry target | Completion evidence |
| --- | --- | --- |
| Brand | `/app/brand?setup=1` | A newly saved profile has a nonblank name, valid HTTPS website and valid support email. Profiles with an earned legacy saved-name marker use the former eligibility rule. |
| Policies | `/app/setup/policies` | The canonical knowledge store contains an active version of a non-deleted document. The setup page provides a link to existing Knowledge functionality. |
| Test | `/app/setup/test` | Canonical explicit Test acceptance for the current active knowledge signature. Visiting merchant Test or opening a conversation is insufficient to set acceptance. An active knowledge revision change invalidates stale acceptance. |
| Install | `/app/setup/install` | The current supported completion path records an explicit skip through the canonical setup endpoint. Otherwise it stays `not_checked`. The model reserves `verified` for trusted evidence, which Section 2 does not supply. |
| None | `/app/home` | The canonical prerequisite model reports no blockers. Separate assistant activation state determines the enabled status. |

Each setup write independently requires the canonical operation-specific authorization. Opening a future wizard route before its prerequisite redirects back to the current step. The existing installation and Test actions remain protected by their operation-specific controls. In particular, verification and the one-time key reveal keep their existing explicit route, and setup completion cannot enable payments, order execution or a provider connection.

Submit **Save and exit** with a valid profile to commit it and return to V3 home. Submit **Continue** to commit and open the next unmet prerequisite, or home when none remains. A failed save shows validation or conflict feedback. The saved profile is available after refresh, logout/login and process restart. Unsaved edits can be discarded. No incomplete-draft persistence is provided.

An existing tenant with a historically accepted name-only profile retains its eligibility under the old rule. The two new required contact fields are collected through settings where appropriate, without silently deactivating an existing merchant. New tenants must meet the strengthened brand requirement, and all tenants still rely on canonical policy, Test and install-or-skip state. [Profile persistence](profile-persistence.md) · [Browser acceptance](manual-acceptance-checklist.md)
