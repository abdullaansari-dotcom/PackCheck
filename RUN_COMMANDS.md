# PackCheck: how to run (Windows, PowerShell)

Open PowerShell **in the PackCheck folder** (the one with `app`, `static` and `requirements.txt`).
In VS Code: open the folder, then Terminal > New Terminal.

## First time only (or after deleting the venv)

```powershell
# 1. create the virtual environment (Python 3.11, 64-bit)
py -3.11 -m venv venv

# 2. allow the activation script for this window only (the "bypass")
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass

# 3. activate it: you should see (venv) at the start of the line
.\venv\Scripts\Activate.ps1

# 4. upgrade pip and install everything (EasyOCR + PaddleOCR; slow the first time)
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## Every other time (venv already exists)

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\venv\Scripts\Activate.ps1
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Then open http://127.0.0.1:8000 in Chrome or Edge and press **Ctrl+Shift+R**.
Stop the server with **Ctrl+C**.

## Auto-reload while editing code

Use this instead of the last line above. It watches only your code, not the venv folder:

```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload --reload-dir app --reload-dir static
```

## Checks

- App and settings:  http://127.0.0.1:8000/health  (shows `ocr_engine`)
- AI reader:         press the test button on the page, or http://127.0.0.1:8000/api/vision-test
- Supabase:          http://127.0.0.1:8000/api/db-test  (must show `"ok": true`)

## Settings live in `.env` (same folder as requirements.txt)

- Restart the server after every change to `.env`.
- Key lines: `GEMINI_API_KEY` (or the Claude key), `OCR_ENGINE=paddleocr` or `easyocr`,
  `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `AUTH_SECRET`,
  and for "Forgot password?" emails `BREVO_API_KEY` + `MAIL_FROM` (see README, "Forgot password").
- Never share `.env`, never put it in a zip or on GitHub.

## Common problems

- `py -3.11` not found: install Python 3.11 (64-bit) from python.org. Python 3.13 will not work for PaddleOCR.
- Activation blocked ("running scripts is disabled"): run the `Set-ExecutionPolicy ... Bypass` line again
  (it must be repeated in every new terminal window).
- Old page still showing: Ctrl+Shift+R, and use Chrome or Edge, not the VS Code built-in browser.
- Server keeps restarting with `--reload`: use the `--reload-dir` version above, or run without `--reload`.
- Port already in use: close the other terminal running the server, or use `--port 8001`.
- OCR shows "Not used": look in the terminal for the line starting `OCR unavailable:`.
- Run the tests: `pytest -q`
