# Product specification — confirmed behavior and proposed defaults

## Product intent
CNB Assistant is Lê Anh's private executive assistant across all authorized projects and personal work, including CNB NEXT, PEMA, DH, CClass, internal development and unclassified items. It is not an employee shared by all CNB staff yet. It must be useful without requiring the owner to change normal Zalo communication habits. Web is the control center; Zalo is a communication channel, not the canonical database.

## Confirmed behavior (normative)
| Scenario | Required behavior |
|---|---|
| Customer asks Agent directly in authorized group | Answer using only authorized, relevant knowledge for that audience; acknowledge uncertainty, no invented facts. If insufficient, record gap for owner. |
| Customer makes clear request without mentioning Agent | Passively record a Request and a linked assessment task, notify owner privately according to priority; do not promise delivery. |
| Owner explicitly delegates work | Create task, link assignee person and project, track internally; do not message assignee automatically. |
| Assignee claims completion | Record reported_done with evidence; owner verifies before completed. |
| Owner makes explicit promise | Record actual Commitment, with quote and due date if stated; unknown due date stays null. |
| Customer waiting for response | Notify owner privately, not automatically respond to customer. |
| Owner assigns long-term tracking | Agent creates a bounded AI Case, monitors allowed sources and reports until verified outcome, pause/cancel or expiry. |
| Approved material requested by customer | Send exact approved version only to approved recipient/audience if supported; otherwise record pending/unsupported and tell owner. |
| Memory intake | Ordinary low-risk observations automatically captured, important/conflicting facts reviewed; distinguish fact, claim, proposal and inference. |
| Unclear context | Put question into Action Inbox; do not contaminate project data. For a blocking external action, do not execute until clarified. |
| Reports | Private Zalo to verified owner plus Web copy; customer reports separately reviewed for publication. |
| Retention | Per project/source policy; owner can edit, archive, delete, inspect evidence and export. |

## Actors and scope
Owner: authenticated web user and manually verified Zalo identity, with explicit controls. External stakeholders and CNB staff may provide facts and reports, and ask permitted questions in approved groups, but cannot administer the assistant, grant rights, query arbitrary private data or issue privileged commands. An unknown identity is not an owner or staff. A person can be an assignee without a login. Future shared mode requires explicit memberships and migrations, not a mode switch that publishes personal data.

Workspace model: private owner workspace, company workspace, organization/customer, projects, areas, resources, archives and unclassified inbox. Project can exist without a group. Each group has one primary routing scope in MVP; multiple groups can map to one project; broader customer-level groups may be mapped to customer intake and require manual classification into a project. Do not silently route one message to multiple projects. In DMs/Web chat owner may select active project, explicit project overrides, ambiguity goes to inbox. No inference authorizes scope escalation.

## Minimum user journeys
1. Owner creates customer/project, configures Zalo account, maps known authorized group to project, sets listen and mention-only response. New group metadata shows pending mapping, not automatic content capture.
2. Owner uploads meeting TXT or pastes notes, previews inferred people, facts, requests and tasks; reviews important items. Owner links observed account to actual person, checks evidence and fixes errors.
3. Owner opens My Day, sees tasks, requests, waiting-for and commitments; asks questions naturally or edits via Web. No need to use slash commands. Unknown dates/assignees stay unset.
4. Agent observes allowed conversation, creates/updates work once, detects duplicates and conflicts, maintains traceability. A repeated customer request should update existing request only when confidently linked, otherwise propose merge.
5. Owner checks Action Inbox for unclear context, identity, conflicts, reported completion, publication approval. Review actions propagate to dependent records and invalidate stale summaries/indexes.
6. Customer mention triggers a constrained turn, without owner-only chat history. Agent can answer from approved facts or share approved version. Unsupported files or low confidence -> no false claim, owner notification.
7. Owner creates case and can pause/cancel/review; scheduled digest delivered privately only when destination confirmed. Web shows actual send state.

## Priorities and proposed defaults (configurable, not user-finalized)
- Quiet passive group observation; mention-only reply. Owner DM enabled only after mapping; explicit allowlist for all other DMs; new groups off by default. Do not auto-react or auto-message non-owners except configured direct response and approved document send.
- Batch observation analysis every 5 minutes or ~30 new events (bounded, configurable). Owner explicit instruction and permitted customer mentions processed promptly. Urgent alerts immediately, others bundled; quiet hours configurable; dedupe notifications. Timezone `Asia/Ho_Chi_Minh`.
- Morning briefing 08:00, daily digest 17:30, weekly Friday 16:30, consolidation 02:00, deadline scan 15 min. These are initial configurable settings, not guarantees; verify scheduler and use private delivery.
- Initial retention proposal: explicit project setting required before live collection; choose an owner-approved policy, not an arbitrary indefinite blanket retention. Synthetic demo can use test retention. No patient data, no unrelated private chats.
- Public research and generated artifacts: owner has not explicitly finalized scope; implement only optional, feature-flagged capability if existing tools support it. Default off for outbound browsing with private context. Basic HTML/Markdown report stored locally is sufficient; PDF/Excel/export and public research after core gates. No unrestricted shell/code execution.

## Exclusions
No DeepSeek Harness migration, new graph DB, multi-agent platform, full CRM/ERP, clinical advice/patient record processing, general company RBAC UI, mobile app, production email/calendar integration, covert monitoring, automatic sales promises, broad external publishing or secret harvesting. Keep runtime/model replaceable without changing business data.
