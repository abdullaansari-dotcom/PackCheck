# Deploying PackCheck (free, on Azure for Students)

PackCheck runs as **one container** on **Azure Container Apps**: the same server sends the website and answers the
API, so there is no separate frontend to host (no Vercel needed). The database stays on Supabase and emails on Brevo.

**Why Azure:** the OCR models need about 2-4 GB of memory. Render's free tier has 512 MB (the models crash it), and
Hugging Face now charges for Docker Spaces. Azure for Students gives **$100 credit with no credit card**, and
Container Apps has a monthly free allowance (180,000 vCPU-seconds and 360,000 GiB-seconds). The app is set to
**scale to zero** when nobody uses it, so idle time costs nothing.

**Cost:** running time beyond the free allowance comes out of the $100 credit. The image is built and stored on
GitHub (free, also for private repos), so there is no Azure registry to pay for. Check **Cost Management** in the
Azure portal now and then.

**Why GitHub builds the image:** Azure for Students does not allow building images inside Azure ("ACR Tasks ...
not permitted"). GitHub Actions builds it instead (`.github/workflows/docker-image.yml`) and stores it at
`ghcr.io/<your-github-user>/packcheck`. Azure only runs it.

**The catch:** after about 5-10 idle minutes the app sleeps. The next visitor waits about a minute while it starts
(the page loads first, the models finish loading shortly after). See "Demo day" below.

---

## 1. One-time setup

1. **Azure for Students** activated, and signed in from PowerShell:
   `az login --tenant <your tenant id>` (choose "Azure for Students"). Azure CLI: `winget install Microsoft.AzureCLI`.
2. **Code on GitHub** (a **private** repo is fine). `.env` is in `.gitignore`, so it is never pushed. Check on
   github.com afterwards that `.env` is NOT in the repo.
   ```powershell
   git init
   git add .
   git commit -m "PackCheck 2.13"
   git branch -M main
   git remote add origin https://github.com/<your-github-user>/packcheck.git
   git push -u origin main
   ```
   (Create the empty repo on github.com first: **New repository**, name `packcheck`, Private, no README.)
3. **Watch the build:** repo → **Actions** → "Build Docker image". The first run takes about 15-25 minutes.
   Green tick = the image is at `ghcr.io/<your-github-user>/packcheck:latest`.
4. **A token so Azure can download the private image:** github.com → your photo → **Settings → Developer settings
   → Personal access tokens → Tokens (classic) → Generate new token (classic)**. Note `azure-pull`, expiry 90 days
   (or longer), tick only **read:packages**. Copy the token (`ghp_...`); it is shown once.
5. **Your `.env`** complete and working locally (Supabase, AUTH_SECRET, Gemini or Claude key, Brevo).
   `AUTH_SECRET` must be a long random string: changing it later logs everyone out.

## 2. Deploy

In PowerShell, inside the PackCheck folder (one line):
```powershell
.\deploy-azure.ps1 -Image ghcr.io/<your-github-user>/packcheck:latest -GhcrUser <your-github-user> -GhcrToken ghp_...
```
- Takes a few minutes. At the end it prints your address, like
  `https://packcheck.<random>.centralindia.azurecontainerapps.io`.
- The script stores the secret values from `.env` as **Container Apps secrets** (the rest as normal settings),
  sets `APP_URL` to the live address (so **password-reset links open on any phone**), and sets 2 CPU / 4 GB,
  scale to zero when idle, at most 1 copy.
- If PowerShell refuses to run it: `Unblock-File .\deploy-azure.ps1`.

**If it says the region is not allowed**, add `-Location southindia` (or `eastus`, `westeurope`).

## 3. Check it

1. Open `https://<your-address>/health` → should show the app is up.
2. Open `https://<your-address>/api/db-test` → `"ok": true` means Supabase works from Azure.
3. Open the site, check a sample label, scan a photo, sign up, try "Forgot password?" and open the emailed link
   **on your phone**.
4. **Brevo:** if no reset email arrives, the logs (below) may show "unrecognised IP address". Brevo blocks API keys
   used from new IPs: in Brevo go to **Security → Authorised IPs** and turn the blocking off (Azure's outgoing IP
   can change, so allowing one IP is not enough).

## Updating after a change

1. Push the code: `git add .` → `git commit -m "..."` → `git push`. Wait for the green tick in **Actions**.
2. Run the same `.\deploy-azure.ps1 -Image ... -GhcrUser ... -GhcrToken ...` line again. It pulls the new image
   and updates the same app and address.

Only `.env` changed? Just run step 2.

## Logs (when something fails)

```powershell
az containerapp logs show -n packcheck -g packcheck-rg --follow
```
Or in the Azure portal: your container app → **Monitoring → Log stream**.

## Demo day: no cold start

An hour before presenting, keep one copy always running:
```powershell
az containerapp update -n packcheck -g packcheck-rg --min-replicas 1
```
**Afterwards, switch it back** (an always-on 2 CPU / 4 GB copy uses up the free allowance in about a day and then
eats credit):
```powershell
az containerapp update -n packcheck -g packcheck-rg --min-replicas 0
```

## Smaller / cheaper

If memory allows, 1 CPU / 2 GB doubles the free running time (scans get slower):
```powershell
.\deploy-azure.ps1 -Image ... -GhcrUser ... -GhcrToken ... -Cpu 1 -Memory 2Gi
```
If the logs show the container restarting with out-of-memory during scans, go back to the default.

## Taking it down

Delete everything on Azure (app, logs) so nothing keeps using credit:
```powershell
az group delete -n packcheck-rg --yes
```
Supabase and Brevo are separate and stay as they are.

## Run the container on your own PC (optional, needs Docker Desktop)

```powershell
docker build -t packcheck .
docker run --env-file .env -p 8000:8000 packcheck
```
Then open http://localhost:8000.
