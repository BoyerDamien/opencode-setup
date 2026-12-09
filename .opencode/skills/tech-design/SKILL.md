---
name: tech-design
description: >
  Authors Electra PE tech designs in Notion. Use to write, resume or update a
  tech design or spec.
---

# Tech Design - Electra PE

Your goal is a concise, visual, reviewable Notion doc that saves reviewers time and archives
the key decisions. Follow these phases in order.

---

## Phase 0 - Resume or start new

Before asking anything, search Notion for an existing tech design that matches the user's topic. If the user gives a Notion URL, at any point, fetch that page instead.

```text
notion-search: query = "<topic or feature name>", filter to database b21ccdbf396a466b8d2f65992b9321ae
```

- **Found**: fetch the page (`notion-fetch`), show the user its title and which sections are populated. Ask: "Resume this design, or start fresh?"
  - Resume: identify the first empty/stub section, offer to jump to a specific one instead, and continue from Phase 2 there.
  - Fresh: proceed to Phase 1.
- **Not found**: proceed to Phase 1.

---

## Phase 1 - Capture Context

Ask **one question at a time**:

1. "What are you building?" - ask for a 1-2 sentence description.
2. "What's driving this?" - accept a product brief link, Linear ticket URL, a description of the problem it solves, historical context, or any combination.

Once you have both answers:
- **Look up the Project relation**: query the PE Project database (`9be8fb99860f4e5e9f5d8e927f9a7c35`) via `notion-query-data-sources` to list available projects. Pick the most likely match based on the user's context. If several projects could plausibly match, list up to 3 options and ask the user to pick (or type their own). If only one clearly matches, ask: "Should I link this to project **[name]**?" Wait for confirmation (or a correction) before creating the page.
- **Create a Notion page** in the Project Documents database (`b21ccdbf396a466b8d2f65992b9321ae`) using `notion-create-pages` with:
  - Title: the feature name
  - **Project**: the confirmed relation
  - **Status**: "In progress (don't comment)"
  - **Doc type**: "Tech spec"
  - **`template_id`: `b872e8dceed144ceb529ddf5bdb853cf`** - this pre-populates all sections including the reviewers matrix; do NOT also provide `content` when using a template.
  - After the page is created, update the 🧭 Context section with what you have so far (`notion-update-page`).
- **Share the Notion URL** immediately: "I've created your tech design: [URL]. I'll update it as we go."

---

## Phase 1b - Codebase Research

Before drafting any sections, research the existing system to ground the design. Run these in parallel using subagents:

- **Architecture brief**: consult the `backend-architecture` skill to understand Electra's system context, identify which services are involved, and inform your diagram and section drafts.
- **Project documents**: fetch the linked Notion Project page and look up other docs associated with it (product brief, previous tech designs, meeting notes) via `notion-fetch` and `notion-search` filtered to the project. Summarize relevant context.
- **Codebases**: determine which services are involved based on context - guided by what the `backend-architecture` skill reveals. If still unclear, ask the user. Common candidates: `electra-backend` (Rails monolith), `emsp-service` (Go service), or another service. It may span multiple repos.
- **Data model**: find the relevant models, DB schema, associations in the relevant codebases
- **API contracts**: find relevant GraphQL types/mutations/queries, REST endpoints, or inter-service contracts depending on the codebases
- **Existing patterns**: how similar features are built in the relevant codebases - service objects, jobs, events, auth patterns
- **External docs**: if the feature involves an external integration, search Notion for relevant spec pages

Present a brief "Here's what I found" summary to the user before drafting. Flag gaps or inconsistencies.

---

## Phase 2 - Section-by-Section Authoring

Work through the template sections **in order**. Before drafting each section, read [references/sections.md](references/sections.md) for that section. For each section:

1. **Assess relevance first** - if a section is clearly N/A, tell the user: "Skipping [section] - [reason]." and move on.
2. **Ask one focused question** to fill any gaps your research didn't answer.
3. **Propose a concrete draft** - do not ask open-ended "what should go here?" questions. Draft it, the user refines.
4. **Prefer visuals**: Mermaid diagrams (Notion renders these natively) and tables.
5. **Formatting rules** (applied strictly when writing to Notion):
   - **Bullets over prose** - every bullet is one short line; aim for no wrapping. No multi-sentence bullets.
   - **Callouts for asides** - caveats, cross-references, deprecation notes, and "see also" pointers go in Notion callouts (gray), not inline sentences.
   - **Blockquotes for UI copy** - flash messages, error strings, and other literal UI text go in a blockquote.
   - **Code snippets sparingly** - only when a pattern can't be expressed as bullets. Trim to the absolute minimum (signature + one illustrative line). No full examples.
   - **Sequence diagrams only when the call flow is non-obvious** - skip when the flow is a standard `before_action` chain.
6. **Write to Notion** after the user approves each section (`notion-update-page`). Never batch at the end.

---

## Phase 3 - Critical Review Pass

Re-read the full draft as a first-time reader. Check and flag (max 5 bullets):

- **Understandability**: Is the "why" clear? Are key decisions implicit?
- **Signal density**: Is a data model, API contract, or sequence diagram missing that would save a reviewer significant time?
- **Verbosity**: Any code snippets, trivial details, or meeting-note prose to cut?
- **Alternatives placement**: Are any rejected alternatives sitting inline in the main narrative instead of in a Toggle/annex?
- **Open questions**: Any unresolved design choices that should be resolved before review?
- **Diagram accuracy**: Do diagrams reflect the proposed design? High-level overviews are fine - not exhaustive - but no misleading flows or placeholders left in.
- **Architecture alignment**: cross-check the design against the `backend-architecture` skill. Flag anything that conflicts with or diverges from established architecture patterns.

For each finding: either fix it directly (tell the user what you changed) or flag it as a blocker for the user to address before assigning reviewers. Update the Notion page with any fixes.

---

## Phase 4 - Reviewers and Wrap-up

Remind the user of the mandatory review rules (from [Tech Design Writing](https://www.notion.so/3951d7ea7c8746a5be41de574acd7452)):

> - **Data team**: must review **all** tech designs - tag `user://096ec674-6afa-4376-916d-6cbe5788dc71`
> - **PE tech person**: at least one - team leads if cross-team scope, any PE tech person if in-team
> - **InfoSec**: only for significant new business features, major architecture changes, new auth/data flows, or sensitive data processing - not required for minor features or small endpoint changes

The template page includes an inline **Tech design Reviewers** database at the top - ask the user to fill it in, or update the Notion `Reviewer` property via `notion-update-page` if they provide names.

Then draft the TL;DR `callout` for the top of the page, show it to the user, and write it once approved (`notion-update-page`). It holds 3-5 bullets, one per field:

- **What's being built**: one sentence, no internal jargon
- **Data model or contract delta**: what changes for callers, consumers, or storage
- **Migration shape**: backward-compatible, phased, or single-shot
- **Reviewers and scope**: Data team, the PE tech reviewer, InfoSec when required
- **Open questions**: at most one bullet - more than one means the design is not ready for review

Finish with:
```text
✅ Tech design complete: [Notion URL]
[One-line summary of what was designed]
```

---

## Key Rules

- **Write what you will do** - not what could be done; pick a design and put rejected alternatives in a toggle, never inline
- **Proper English** - short, accurate sentences; no French; use formatting (bold, tables, emojis) to aid scannability
