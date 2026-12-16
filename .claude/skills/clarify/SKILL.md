---
name: clarify
description: Before starting a Jewel Studio task, restate the request, find what is unclear or risky, and ask the owner short questions. Use when the user types /clarify, or when a request is vague, has several reasonable readings, or touches money, credits, live data, real image generation, deletion or launch decisions.
---

# Clarify before building

Make sure the task is understood before any code changes. Questions should be few, and each one should matter.

## Steps

1. **Read context.** Skim `CONTEXT.md` (latest handoff and Pending list) and the relevant section of `AGENTS.md`. Read the `jewel-catalog-mvp/docs/*.md` file for the feature involved. Look at the code the request touches. Do not ask anything the repo already answers.

2. **Restate the request.** In one or two plain sentences, say what will change for the seller, the customer or the owner.

3. **Find the open points.** Check these areas, and keep only the ones this request leaves unclear:
   - **Who and where:** the seller studio (`/studio`), the business suite (`/business/*`), the customer shop (`/shop/{slug}/`), the public pages, the admin pages or WhatsApp.
   - **Scope:** a single image or bulk, product-only or model shots, phone and desktop layouts.
   - **Money:** credits, wallet, plans, checkout (which stays disabled until the owner approves), or anything that could make a billed image call.
   - **Data:** SQLite versus Supabase, whether a new SQL migration is needed, and whether existing records are kept. Owner checks must still apply.
   - **Visible text:** exact wording, and whether it is in English or Indian context (for example rupee amounts, jewellery names).
   - **Done when:** what result the owner will check on their personal computer.
   - **Conflicts:** any clash with a rule in `AGENTS.md`. Name the rule.

4. **Ask the questions.** Use the AskUserQuestion tool with at most four questions.
   - Each question offers two to four concrete options.
   - Put the recommended option first, labelled "(Recommended)".
   - For layout choices, add a small ASCII preview.
   - Do not ask about anything that has a sensible default. Choose the default and state it.

5. **Confirm the plan.** After the answers, give a short plan: the files to change, the behaviour after the change, and what to test on the personal computer. Start the work only when nothing important is left open. If the user says "just do it", go ahead with the stated defaults.

## Two computers

On the work computer, the plan covers code and docs only, plus the offline build and unit tests. All running and manual testing happens on the personal computer. List those manual checks in the plan and in the `CONTEXT.md` handoff (see "Two computers" in `AGENTS.md`).
