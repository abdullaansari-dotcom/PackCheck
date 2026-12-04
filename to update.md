# How to update PackCheck

Work only in the `repo` folder: `C:\Users\spide\OneDrive\Desktop\abd\repo`.
Open **Windows PowerShell** (not cmd) and go there first:

```powershell
cd C:\Users\spide\OneDrive\Desktop\abd\repo
```

---

## A. I changed the code (Python, index.html, logos, anything in the repo)

**1. (Optional) Test it on your PC first**
```powershell
.\run.bat
```
Open http://localhost:8000, check it, then press Ctrl+C in PowerShell to stop.

**2. Upload to GitHub**
```powershell
git add .
git commit -m "describe what you changed"
git push
```

**3. Wait for the image build**
Open https://github.com/abdullaansari-dotcom/PackCheck/actions and wait for the **green tick**
on "Build Docker image" (about 5-25 minutes). Red X = open it, click the failed step, read the error.

**4. Put the new version live**
```powershell
.\deploy-azure.ps1 -Image ghcr.io/abdullaansari-dotcom/packcheck:latest -GhcrUser abdullaansari-dotcom -GhcrToken ghp_YOUR_TOKEN
```
Done when it prints the green `Deployed:` line.

---

## B. I only changed settings in `.env` (API keys, Brevo, OCR engine, ...)

No push needed. Just run step 4:
```powershell
.\deploy-azure.ps1 -Image ghcr.io/abdullaansari-dotcom/packcheck:latest -GhcrUser abdullaansari-dotcom -GhcrToken ghp_YOUR_TOKEN
```
`.env` never goes to GitHub. The script copies its values to Azure (keys are stored as Azure secrets).

---

**If the live site does not pick up a `.env` change** (for example reset emails still show an old address),
restart the running copy so it reloads its settings:
```powershell
az containerapp revision restart -n packcheck -g packcheck-rg --revision packcheck--latest
```
Then wait about a minute. Old reset emails keep their old link, so always test with a new one.

---

## C. Useful extras

**Live logs (when something breaks on the site)**
```powershell
az containerapp logs show -n packcheck -g packcheck-rg --follow
```
Ctrl+C to stop.

**Demo day: no 1-minute wait on the first visit**
Before the demo (keeps one copy always running):
```powershell
az containerapp update -n packcheck -g packcheck-rg --min-replicas 1
```
After the demo (back to free sleeping mode; do NOT forget, it uses up credit):
```powershell
az containerapp update -n packcheck -g packcheck-rg --min-replicas 0
```

**"Please run az login" / not signed in to Azure**
```powershell
az login --tenant 2b8ac30c-9acc-42e7-9b9c-20928ed9c143
```
Pick "Azure for Students".

**PowerShell says the script "cannot be loaded"**
```powershell
Unblock-File .\deploy-azure.ps1
```

**GitHub token expired** (the site stops starting / deploy cannot pull the image)
GitHub → your photo → Settings → Developer settings → Personal access tokens → Tokens (classic) →
Generate new token (classic), tick only `read:packages`, then run step 4 with the new `ghp_...` token.

**Check credit left**
https://portal.azure.com → search "Cost Management" (or "Subscriptions" → Azure for Students).

**Short address (Cloudflare Worker)**
Nothing to do on updates. Only if the Azure address ever changes: Cloudflare dashboard → Workers & Pages →
packcheck → Edit code → change `ORIGIN` at the top → Deploy.

**Take everything off Azure** (stops all costs; Supabase, Brevo and GitHub stay)
```powershell
az group delete -n packcheck-rg --yes
```

---

## Never
- Never put `.env` or the `ghp_` token on GitHub or in screenshots.
- Never change `AUTH_SECRET` in `.env` unless you want to log every user out.
