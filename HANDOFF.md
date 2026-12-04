# PackCheck: handoff / context file

Upload this file when you continue in a new chat. It says what the project is, what has been decided, how it is
run and deployed, and what is still open, so nothing has to be re-explained.
Last updated: 4 Dec 2026, version 2.13 (deployed).

## Ready-to-paste opening prompt

> I'm continuing work on **PackCheck**, my team's project: a web app
> that checks product-label photos against India's Legal Metrology (Packaged Commodities) Rules, 2011. It is live on
> Azure. I'm attaching `HANDOFF.md` and a zip of my `repo` folder (without `.env`). Read HANDOFF.md first, unzip the
> project, and work from that zip, not from memory. Rules for this chat: (1) when you change code, give me ONE
> complete new zip with a new name, or tell me exactly which files changed; (2) run the tests and tell me the result;
> (3) say plainly what you could not test; (4) keep answers short and in plain words; (5) after code changes, remind
> me of the update steps in `to update.md`. Today I want to: <WHAT YOU WANT>.

(The code is also on GitHub at github.com/abdullaansari-dotcom/PackCheck, but the assistant usually cannot read a
private repo, so attach the zip.)

## What it is

- FastAPI backend (`app/`), single-page UI (`static/index.html`, green editorial style, light + dark theme toggle,
  theme-specific logos `static/logo-light.png` / `logo-dark.png` + icon-only `logo-mark-*.png` for phones),
  tests (`tests/`), scripts (`scripts/`), Supabase schema (`supabase/schema.sql`).
- A label photo (back of pack = main, front optional) is read by an **AI vision model** (Gemini or Claude) and by
  **OCR** at the same time: **PaddleOCR** (`OCR_ENGINE=paddleocr`, falls back to EasyOCR if it fails) or **EasyOCR**.
  The AI text is placed on the OCR boxes (fusion). A **rules engine** (plain code, no model) then decides every
  PASS / FAIL / NEEDS REVIEW and cites the clause. The AI never judges.
- The site says just "OCR" everywhere (not "EasyOCR"); the OCR card on a result shows the real engine on hover.
- 13 checks: legibility, contrast, language, manufacturer, generic name, net quantity, month/year of manufacture, MRP,
  dimensions, consumer care, standard pack size, numeral height (Rule 7, skipped by team decision: a photo has no
  real-world scale), clear space around net quantity (Rule 8, estimated from the photo, never an automatic pass).
- **Accounts:** phone number + password (no SMS code; numbers are not verified). Logged-in users keep their last 10
  scans as history; using the checker without logging in still works (just not saved). Optional **recovery email** at
  sign-up (placeholder "Email (optional) · if you forget your password"); **Forgot password?** emails a single-use
  reset link (30 min). Login is by phone only.

## Key design decisions (do not undo without asking)

1. **The AI reads, the rules decide.** AI output is a transcription plus quoted fields (product name, net quantity,
   MRP, manufacture date, manufacturer). A quote is used only if it is really printed in the transcription, and only
   when the pattern finders found nothing better. Never let a model decide compliance.
2. **Not found in a photo = NEEDS REVIEW, not FAIL.** FAIL stays for pasted text and for wrong formats (e.g. MRP
   without "inclusive of all taxes").
3. **Exemption categories are never guessed** (fast food, scheduled drugs, LPG, bidi, incense, agri produce): only
   when the user picks them.
4. **Categories are the commodities the rulebook has specific rules for** (tea, biscuits, salt, cement, toilet soap,
   aerated drinks, stationery, textiles). Everything else is "Packaged food / snacks", "Personal care / household" or
   "Other": they behave the same and show NOT_CONFIGURED for pack size. Do not invent rules.
5. **Two photos**: each is read on its own; geometry checks run on the photo the declaration is printed on; text
   checks see both. API: `file_back`, `file_front` (old `file` = front). Max two photos.
6. Classifier ignores the ingredients list ("Iodised Salt" in a snack's ingredients must not make it a salt pack).
7. **Password reset**: stateless token signed with `AUTH_SECRET` + the current password hash (so it works once), no
   extra table. Same answer whether or not the account exists; at most one email per account per minute.
   Email via **Brevo** HTTP API (free), SMTP as fallback. Without mail settings the "Forgot password?" link is hidden.
8. **Secrets never go to GitHub.** `.env` is in `.gitignore` and `.dockerignore`; on Azure the keys are stored as
   Container Apps secrets by `deploy-azure.ps1`.

## Where everything lives

| What | Where |
|---|---|
| Working copy of the code | `C:\Users\spide\OneDrive\Desktop\abd\repo` (only this folder; older p15/p16 folders are obsolete) |
| Code on GitHub | github.com/abdullaansari-dotcom/PackCheck (branch `main`) |
| Docker image | `ghcr.io/abdullaansari-dotcom/packcheck:latest`, built by GitHub Actions on every push |
| Running app | Azure Container Apps (Azure for Students), resource group `packcheck-rg`, app `packcheck`, region Central India, **Express** environment |
| Azure address | https://packcheck.ambitiousocean-6e83b5cb.centralindia.azurecontainerapps.io |
| Short address | Cloudflare Worker `packcheck` (`cloudflare/worker.js`) → `https://packcheck.<subdomain>.workers.dev` (set up by the user; confirm the exact address) |
| Database + history | Supabase (PostgreSQL via REST, service_role key), tables `users`, `scans` |
| Emails | Brevo (verified Gmail sender, API key with Transactional email only) |
| Secrets | `repo\.env` on the user's PC and Azure Container Apps secrets |

## How it is run locally (Windows, VS Code)

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env        # then fill in .env (keys, Supabase, AUTH_SECRET, Brevo, OCR_ENGINE)
python -m uvicorn app.main:app          # or run.bat
```
Open http://127.0.0.1:8000 and press Ctrl+Shift+R. **Do not use `--reload`** with the venv inside the project folder.
Tests: `python -m pytest -q` (expected: all pass, 3 skipped when EasyOCR/FastAPI are not installed).
Other tools: **Test AI reader** link (`/api/vision-test`), `/api/db-test`, `python -m scripts.batch_check <folder>`.

## How updates go live (full commands in `to update.md`)

1. Change code in `repo`, optionally test locally.
2. `git add .` → `git commit -m "..."` → `git push`.
3. Wait for the green tick: GitHub → Actions → "Build Docker image" (about 5 min last time).
4. `.\deploy-azure.ps1 -Image ghcr.io/abdullaansari-dotcom/packcheck:latest -GhcrUser abdullaansari-dotcom -GhcrToken ghp_...`
Only `.env` changed → step 4 only.

## Deployment facts learned the hard way

- **Azure for Students sign-up**: bmsce.ac.in is not recognised by Microsoft; verification needed a document. The
  subscription is in tenant `2b8ac30c-9acc-42e7-9b9c-20928ed9c143` (on a personal Gmail-based Microsoft account), which
  needs MFA: sign in with `az login --tenant 2b8ac30c-9acc-42e7-9b9c-20928ed9c143`.
- **ACR Tasks are not allowed** on Azure for Students ("TasksOperationsNotAllowed"), so images cannot be built in
  Azure. GitHub Actions builds them (`.github/workflows/docker-image.yml`), Azure only runs them. GHCR storage is free
  for private images. Azure pulls with a **classic GitHub token, read:packages only**; when it expires the app cannot
  start: make a new one and re-run the deploy line.
- The app landed in an **Express** environment: it rejects `--revision-suffix` (the script forces a fresh image pull
  with a changing `DEPLOYED_AT` setting instead), and **custom domains are not supported yet** on Express, hence the
  Cloudflare Worker for a short address.
- `deploy-azure.ps1` quirks fixed: helper named `RunAz` (a function named `Az` called itself, PowerShell ignores
  case); `$ErrorActionPreference = "Continue"` (Windows PowerShell 5.1 treated az warnings as fatal); downloaded
  scripts need `Unblock-File`.
- The script keeps a public `APP_URL` from `.env` (the Worker address) for reset links; if `.env` has none or a
  localhost one, it uses the Azure address.
- Size: 2 CPU / 4 GiB, min 0 / max 1 replicas (scales to zero, ~1 min cold start). Demo day:
  `az containerapp update -n packcheck -g packcheck-rg --min-replicas 1`, and back to 0 afterwards.
- **Brevo** blocks API keys from new IPs: if reset emails stop on Azure, turn off Security → Authorised IPs in Brevo.
- The old Azure Container Registry created by the failed first attempt was deleted (no registry cost now).
- The assistant's sandbox has no internet, Azure, GitHub, FastAPI, EasyOCR, Paddle or httpx: the live AI, real OCR,
  the real server and the cloud were **never run by the assistant**. Tests use stand-ins plus a Playwright check of
  the page against a mocked API. Ask the user to try things and send screenshots.

## Environment facts (app)

- First scan is slow (OCR models load); `OCR_WARMUP=true` preloads them (set automatically on Azure).
  `HYBRID_OCR_MAX_SIDE=1400` makes OCR lean when the AI is on.
- Gemini models come and go and are sometimes overloaded (503). The app tries the configured/default model, then
  asks Google which flash models the key can use and falls back. `VISION_MODEL=` pins one.
- PaddleOCR on Windows needs oneDNN off (`PADDLE_MKLDNN=false`, default). Code default for `OCR_ENGINE` is still
  `easyocr`; the user wants PaddleOCR, so `.env` should say `OCR_ENGINE=paddleocr` (the deploy script also defaults
  to paddleocr on Azure when `.env` does not set it).
- Anthropic API keys cost money (pay-as-you-go); the user uses Gemini's free key.

## Status

- **Done and confirmed by the user:** PaddleOCR, Supabase history, phone login/signup, theme toggle, green theme +
  logos, reset email sent locally, GitHub build, Azure deployment ("Deployed").
- **Not yet confirmed on the live site:** `/api/db-test` ok, a real photo scan on Azure (PaddleOCR in the cloud),
  reset email + link from a phone via the live address, the Cloudflare short address, `APP_URL` set to it.

## Version history (see CHANGELOG.md)

2.1 AI reader + new UI · 2.2 Veris-style UI + logo · 2.4 snacks category, ingredients fix, lean OCR ·
2.5-2.7 Gemini timeouts, model fallback · 2.8 front+back photos · 2.9 back-first upload, AI-quoted fields,
review-not-fail, batch script · 2.10 AI fields for MRP/date/manufacturer · 2.11 PaddleOCR engine, phone accounts +
history, theme toggle · 2.12 recovery email + reset link, green theme, theme-switching logos, nav fix ·
2.13 deployment (Dockerfile, GitHub Actions → GHCR, Azure Container Apps script, Cloudflare Worker), "OCR" wording.

## Ideas not started (user has not picked any)

- "Add/change recovery email" for logged-in users who skipped it at sign-up.
- SMS OTP to verify phone numbers (paid SMS; Supabase test numbers for demos).
- Download a report as PDF/CSV; batch upload in the UI; Hindi/English UI toggle.
- Run `batch_check` on 15-20 real labels and fix patterns that show up; extend AI quoted fields to consumer care and
  dimensions; Origami tissue-box open points (Rule 8 anchor, merged addresses, "Mfd. & Pkd." role).
- A short demo script for the hackathon presentation.
- Open legal questions are in `docs/LEGAL_QUESTIONS.md`; they need the legal team, not code.

## Team

Abdulla Ansari (lead), Abhishek Gadiya, Abhijit Kumar Singh, Aayush Aaditya.
