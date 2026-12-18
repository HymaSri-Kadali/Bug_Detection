# CodeReview Platform

## Project overview

CodeReview Platform is a browser-based code-analysis application for reviewing pasted source code, individual source files, and ZIP archives containing source files. It combines deterministic, local static analysis with an optional Google Gemini review to help developers identify likely defects, security concerns, maintainability problems, and risky code patterns.

The application is intended to support code review and learning. It does not execute submitted programs and does not claim that a clean report proves code is bug-free. Findings are evidence-based suggestions that should be reviewed and checked with the project's own tests before changes are adopted.

## Goal

The goal is to make code feedback understandable and actionable while keeping the review process transparent:

- Show findings detected in the original source separately from findings that remain in a proposed correction.
- Validate correction candidates with the available language parser/compiler checks and deterministic static checks before presenting them as accepted.
- Withhold a correction when validation is unavailable, incomplete, or reports errors or warnings.
- Explain validation limits instead of implying that an individual-file check is a complete project build or runtime test.
- Provide a larger editor with syntax coloring and line numbers, alongside file and ZIP upload workflows.

## How the application operates

1. **Input:** A user pastes code into the editor or uploads one or more source files/ZIP archives.
2. **Language detection:** The backend uses the filename extension and source content to determine the language, unless the user selects one explicitly.
3. **Static analysis:** Python source is inspected with Python-specific AST and lint/security checks where available. Other supported source types are passed to the language-aware checks in the generic analyzer.
4. **Optional AI review:** When the application owner has configured a Gemini API key, source text and existing static findings are sent to Google Gemini for additional semantic review. Common inline credential formats are masked on a best-effort basis before transmission.
5. **Finding normalization:** Static and AI findings are combined, de-duplicated, and returned with severity, location, explanation, and a suggested improvement.
6. **Correction validation:** If a correction is proposed, the backend runs the available language validator and re-runs deterministic file-level checks against the candidate. The UI only labels the correction as passing when those checks complete without reported diagnostics or remaining static findings. If a candidate is rejected, remaining findings are displayed and identified as persisting from the original source or introduced by the candidate where the analyzer can make that distinction.
7. **Review and re-analysis:** The user can apply an accepted correction to the editor and analyze the updated source again.

The validation is limited to the uploaded or pasted file. The application does not currently resolve the complete project's dependency graph, compile every file together, execute the project's test suite, or run submitted code. A successful file-level check is not a guarantee of runtime correctness.

## Project structure

```text
CodeReviewPlatform/
├── app/
│   ├── __init__.py
│   ├── main.py                    # FastAPI application, routes, uploads, analysis orchestration
│   ├── analyzers/
│   │   ├── __init__.py
│   │   ├── languages.py           # Language and extension detection
│   │   ├── python_analyzer.py     # Python AST, lint, and security-oriented checks
│   │   ├── generic_analyzer.py    # Language-aware checks for other source types
│   │   ├── validators.py          # Non-executing parser/compiler validation for suggestions
│   │   └── gemini_analyzer.py     # Optional Gemini review and response normalization
│   └── static/
│       ├── index.html             # Browser interface
│       ├── style.css              # Layout, responsive styling, editor and results design
│       └── app.js                 # Editor behavior, uploads, API calls, and result rendering
├── reports/
│   └── .gitkeep                   # Reserved for report output; no report export feature is provided
├── tests/
│   └── test_analyzers.py          # Analyzer and API tests
├── .env.example                   # Safe environment-variable template; contains no credentials
├── .gitignore
├── requirements.txt
└── README.md
```

## Requirements

- Python 3.10 or newer (Python 3.11 or 3.12 recommended).
- Windows, macOS, or Linux.
- Internet access to install Python dependencies.
- Optional Gemini API key for AI-assisted review. Static analysis remains available without it.
- Optional language toolchains (such as Node.js, Java, C/C++, Go, Rust, PHP, Ruby, and others) for the validators that use external compiler or parser commands. If a required tool is missing, the application reports that the candidate could not be validated rather than treating it as accepted.

## Setup on Windows (PowerShell)

Open PowerShell in the extracted `CodeReviewPlatform` project directory:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` only if you want to enable Gemini review. Add your own API key to `GEMINI_API_KEY`. Keep `.env` private and do not upload it, commit it, or include it in a shared ZIP.

Start the application from the project root:

```powershell
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

The startup output prints the local URL and, when detected, a network URL. Use the local URL on the development computer. Use the network URL on another device connected to the same trusted LAN; the host firewall must allow inbound TCP port 8000. Do not expose the development server directly to the public internet.

Stop the server with `Ctrl+C`.

If PowerShell blocks virtual-environment activation, run this in the same PowerShell session and activate again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

## Setup on macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` if Gemini review is required, then start the server:

```bash
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## Environment configuration

The project ships `.env.example` as a template. Create a private `.env` from it for local configuration. The ZIP and source repository should contain only `.env.example`, never a real `.env` file or credential.

Available settings:

```env
GEMINI_API_KEY=
GEMINI_MODEL=gemini-3.1-flash-lite
MAX_SOURCE_BYTES=1000000
MAX_AI_SOURCE_CHARS=40000
MAX_ZIP_FILES=60
MAX_UPLOAD_BYTES=8000000
MAX_AI_FILES_PER_UPLOAD=20
```

Create or manage a Gemini API key through Google AI Studio: <https://aistudio.google.com/api-keys>. The selected model must be enabled for the configured Google account/project. The key is read only by the backend and is never returned by the health endpoint or sent to the browser.

## Main features

- Paste source code into a resizable editor with line numbers and syntax coloring.
- Select a language or use best-effort automatic language detection.
- Upload multiple source files or a ZIP archive.
- Combine deterministic static-analysis findings with optional Gemini semantic review.
- View severity, source location, explanation, root cause where available, and suggested improvements.
- Review a correction candidate only when the configured validator and file-level static checks accept it without reported diagnostics.
- Inspect remaining candidate findings when a correction is rejected.
- Apply an accepted correction to the editor and run the analysis again.
- Use the `/health` endpoint to check service status and whether Gemini is configured.

## Privacy and security notes

- Submitted programs are analyzed as text and are never executed by this application.
- Static analysis is performed locally on the machine hosting the server.
- If Gemini review is enabled, source text and selected findings are sent to Google's Gemini API using the application owner's API key. Do not submit confidential source unless that transfer is permitted by your organization.
- Inline-secret masking covers common formats only and is best-effort; it cannot identify every credential. Review source files before enabling AI review.
- ZIP files are read in memory, not extracted. File-count, source-size, total-upload-size, and compression-ratio limits are applied.
- Binding to `0.0.0.0` enables access from the local network where firewall/network policy permits. Use only on a trusted network. Public deployment requires authentication, HTTPS, rate limiting, and appropriate controls for protecting the owner's API quota.

## Validation behavior and known limitations

- A candidate is not labeled as accepted if its configured parser/compiler rejects it, reports warnings/errors, is unavailable, or if the application's deterministic checks find remaining findings.
- The set of validators depends on the selected language and installed tools. Some languages receive only partial parsing or conservative source-pattern checks; unsupported validation is reported rather than silently treated as success.
- A finding in a candidate is classified as persisting from the original code when its analyzer rule identifier matches an original finding. Findings with different rule identifiers are shown as potentially introduced by the suggestion. This comparison is heuristic, not a formal semantic diff.
- The application reviews uploaded files individually. It does not currently resolve imports and dependency versions across a full project, run whole-project build commands, or execute project tests.
- Static and AI analysis can produce false positives and false negatives. AI may miss defects or suggest incorrect changes. Review every finding and run the project's own test/build process before adopting a correction.
- Runtime behavior that depends on external services, real input data, environment variables, or concurrency cannot be established by non-executing static analysis.

The safest interpretation of a clean result is **“no issues detected by the enabled checks”**, not “bug-free.”

## API endpoints

- `GET /` — browser application.
- `GET /health` — service status and non-secret Gemini configuration status.
- `POST /api/analyze` — analyze pasted source using a JSON request containing `code`, optional `filename`, optional `language`, and `use_ai`.
- `POST /api/analyze-files` — analyze multipart source-file and ZIP uploads; `use_ai` controls optional Gemini review.

## Tests

From the project root, with the virtual environment active:

```powershell
python -m pytest -q
```

The test suite covers language detection, analyzer behavior, correction validation, API responses, ZIP upload handling, secret masking, and operation without a Gemini key. Tests do not call the live Gemini service and cannot prove that all defects will be detected.
