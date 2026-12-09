# Section guidance

## 🧭 Context

Goals, drivers, constraints. Link to product brief or Linear ticket. 3-5 sentences max.
Already partially populated from Phase 1 - flesh it out.

## 🏛️ High-level design

Start with the **affected data model** (Mermaid `erDiagram`, new/changed fields only) and/or a **sequence or activity diagram**. Then add key architectural decisions.

**Good:** domain vocabulary, ERDs, sequence/activity/state diagrams, reasons for choosing a design and alternatives discarded.
**Bad:** code and pseudo-code; trivial implementation details (service names, non-crucial method signatures); unanswered questions; meeting notes.

Diagrams must be updatable by someone else - use Mermaid (preferred for simple diagrams), or provide source as code in a toggle. No screenshots without a source link.

## 📑 API contracts

*Skip if no API changes.*
For GraphQL: show the schema diff (new types, mutations, queries). For REST: show the endpoint, method, request/response shape. For inter-service: show the message/event schema.

## 💼 External integration documentation

*Skip if no third-party integrations.*
Where are the docs? How do you access the admin panel? Who has access? Key design considerations and any undocumented quirks.

## 💡 Technical opportunities

*Optional - prompt the user: "Any tech debt this touches that's worth addressing, or new tooling that could help?"*
Keep to 2-3 bullets if present.

## ↯ Phasing

*Recommended - even for simple features.*
Prompt the user: "Is there a way to split this into safer deployment batches? Think about: feature flags, progressive rollout (% of users or % of chargers), dark launch, backward-compat migration steps, rollback strategy."
If the feature can ship atomically with no risk, it's fine to write "Single-batch release, no phasing required."

## 🧪 Testing plan

Main risks and edge cases to validate. What will be automated vs manual? Where will manual tests run (local / staging / production)? What monitoring covers the rest?

## 🔔 Monitoring and alerting

*Skip for minor changes; recommended for anything user-facing or involving data writes.*
Instrumentation (log tags, metrics, traces), alerts (what should page on-call?), business KPIs, technical SLOs.

## 🔐 Security and Privacy

Personal data involved? Auth/authz changes? Secrets management? Input validation risks? Keep to what's relevant - don't copy-paste the full security checklist if nothing applies.

## 🪤 Gotchas

*Optional - prompt the user: "Anything non-obvious a reviewer or future developer might misunderstand or try to 'fix'?"*

## ⏰ Estimates

*Optional - skip if the design is still exploratory.*
Ask the user: "Do you have a rough estimate, or is it too early?" If yes, use a table:

| Task | Dev-days |
|------|----------|
| `<task>` | `<days>` |
| **Total** | `<sum>` |

## 📜 Versions

*Add after the first post-approval revision.* Summarize what changed and when, so returning readers don't have to diff the whole doc.
