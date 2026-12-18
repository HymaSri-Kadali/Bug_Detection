from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from pathlib import Path
from contextlib import asynccontextmanager
from zipfile import ZipFile, BadZipFile
import io, os, re, socket
from dotenv import load_dotenv
from .analyzers.languages import detect_language, SUPPORTED_LANGUAGES, EXTENSIONS
from .analyzers.validators import validate_source
from .analyzers.python_analyzer import analyze_python
from .analyzers.generic_analyzer import analyze_generic
from .analyzers.gemini_analyzer import analyze_with_gemini

BASE = Path(__file__).resolve().parent
PROJECT_ROOT = BASE.parent
load_dotenv(PROJECT_ROOT / '.env')
MAX_FILE = int(os.getenv('MAX_SOURCE_BYTES', '1000000'))
MAX_TOTAL = int(os.getenv('MAX_UPLOAD_BYTES', '8000000'))
MAX_FILES = int(os.getenv('MAX_ZIP_FILES', '60'))
MAX_AI_FILES = int(os.getenv('MAX_AI_FILES_PER_UPLOAD', '20'))
ALLOWED_TEXT = set(EXTENSIONS)
async def announce_server_urls():
    # UDP connect discovers the preferred LAN interface without sending a packet.
    addresses = set()
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            probe.connect(('192.0.2.1', 80))
            address = probe.getsockname()[0]
            if address and not address.startswith('127.'):
                addresses.add(address)
        finally:
            probe.close()
    except OSError:
        pass
    try:
        for item in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            address = item[4][0]
            if not address.startswith('127.'):
                addresses.add(address)
    except OSError:
        pass
    print('\\nCodeReview is available at:')
    print('  Local:   http://127.0.0.1:8000')
    for address in sorted(addresses):
        print(f'  Network: http://{address}:8000')
    if not addresses:
        print('  Network: unavailable (no LAN IPv4 address detected)')
    print('  Ensure your firewall allows inbound TCP port 8000.\\n')


@asynccontextmanager
async def lifespan(_app):
    await announce_server_urls()
    yield


app = FastAPI(title='AI-Powered Code Review and Bug Detection Platform', version='2.1.0', description='Gemini-assisted code review with deterministic static analysis', lifespan=lifespan)
app.mount('/static', StaticFiles(directory=BASE/'static'), name='static')


class AnalyzeRequest(BaseModel):
    code: str
    filename: str = ''
    language: str = ''
    use_ai: bool = True

@app.get('/', response_class=HTMLResponse)
def home():
    return (BASE/'static'/'index.html').read_text(encoding='utf-8')

@app.get('/health')
def health():
    return {
        'status': 'ok',
        'application': 'AI-Powered Code Review and Bug Detection Platform',
        'version': '2.1.0',
        'static_analysis': True,
        'gemini_configured': bool(os.getenv('GEMINI_API_KEY', '').strip()),
        'gemini_model': os.getenv('GEMINI_MODEL', 'gemini-3.1-flash-lite'),
        'api_key_exposed': False,
    }

def _merge_findings(static_findings, ai_findings):
    merged = list(static_findings)
    seen = {(str(x.get('code')), int(x.get('line') or 1), re.sub(r'\W+', '', str(x.get('message','')).lower())) for x in merged}
    for item in ai_findings:
        key = (str(item.get('code')), int(item.get('line') or 1), re.sub(r'\W+', '', str(item.get('message','')).lower()))
        # Keep AI findings distinct unless the title substantially duplicates a static finding.
        title_key = key[2]
        if any(existing[1] == key[1] and (existing[2] in title_key or title_key in existing[2]) for existing in seen):
            continue
        if key not in seen:
            merged.append(item)
            seen.add(key)
    severity_order = {'Error': 0, 'High': 0, 'Warning': 1, 'Info': 2, 'Style': 3}
    return sorted(merged, key=lambda x: (int(x.get('line') or 1), severity_order.get(x.get('severity'), 4)))

def analyze_one(code, filename, language='Auto-detect', use_ai=True):
    lang = detect_language(filename, code) if language.strip().lower() in {'auto-detect','auto',''} else language
    if lang not in SUPPORTED_LANGUAGES and lang != 'Unknown':
        lang = 'Unknown'
    if lang == 'Python':
        static_findings, meta = analyze_python(code)
    else:
        static_findings, meta = analyze_generic(code, lang, filename)

    ai_result = {'status': 'disabled' if not use_ai else 'not_configured', 'summary': '', 'findings': [], 'corrected_code': None, 'optimized_code': None, 'optimization_notes': ''}
    if use_ai:
        try:
            ai_result = analyze_with_gemini(code, filename, lang, static_findings)
        except Exception as exc:
            # Do not expose keys, request headers, or raw provider payloads to the browser.
            name = type(exc).__name__
            ai_result = {'status': 'error', 'summary': f'Gemini review could not be completed ({name}). Static-analysis findings are still available.', 'findings': [], 'corrected_code': None, 'optimized_code': None, 'optimization_notes': ''}

    findings = _merge_findings(static_findings, ai_result.get('findings', []))
    errors = sum(x['severity'] in {'Error', 'High'} for x in findings)
    warnings = sum(x['severity'] == 'Warning' for x in findings)
    infos = sum(x['severity'] in {'Info', 'Style'} for x in findings)
    static_corrected = code
    for f in findings:
        if f.get('code') == 'PY-MUTATE-ITERATION':
            import re as _re
            match = _re.search(r'`([^`]+)`', f.get('message', ''))
            target = match.group(1) if match else None
            if target:
                static_corrected = _re.sub(r'(for\s+\w+\s+in\s+)'+_re.escape(target)+r'(\s*:)', r'\1list('+target+r')\2', static_corrected, count=1)
    proposed = (ai_result.get('corrected_code') or (static_corrected if static_corrected != code else None)) if findings else None
    corrected_validation = None
    corrected = None
    corrected_code_findings = []
    if proposed:
        corrected_validation = validate_source(proposed, lang)
        candidate_findings = []
        if corrected_validation['status'] == 'validated':
            if lang == 'Python':
                candidate_findings, _ = analyze_python(proposed)
            else:
                candidate_findings, _ = analyze_generic(proposed, lang, filename)
            original_codes = {str(item.get('code')) for item in findings}
            for item in candidate_findings:
                classified = dict(item)
                classified['classification'] = ('remaining_original' if str(item.get('code')) in original_codes
                                                 else 'introduced_by_suggestion')
                corrected_code_findings.append(classified)
            if candidate_findings:
                corrected_validation = {
                    'status': 'rejected',
                    'validator': corrected_validation.get('validator'),
                    'message': (f'Candidate still has {len(candidate_findings)} potential finding(s) under '
                                'the available file-level static checks. The suggestion is withheld.'),
                }
            else:
                corrected = proposed
                corrected_validation = {
                    **corrected_validation,
                    'status': 'checks_passed',
                    'message': (corrected_validation['message'] + ' File-level static checks found no remaining '
                                'findings. Project dependencies, cross-file behavior, full builds, tests, and '
                                'runtime behavior were not verified.'),
                }
        elif corrected_validation['status'] in {'rejected', 'partial'}:
            # A failed/partial compiler or parser result is surfaced verbatim; never label it validated.
            corrected_validation = {**corrected_validation, 'status': 'rejected'}
    optimized_proposed = ai_result.get('optimized_code')
    optimized_validation = validate_source(optimized_proposed, lang) if optimized_proposed else None
    optimized = None
    if optimized_proposed and optimized_validation and optimized_validation['status'] == 'validated':
        if lang == 'Python':
            opt_findings, _ = analyze_python(optimized_proposed)
        else:
            opt_findings, _ = analyze_generic(optimized_proposed, lang, filename)
        if not opt_findings:
            optimized = optimized_proposed
            optimized_validation = {**optimized_validation, 'status': 'checks_passed',
                'message': optimized_validation['message'] + ' Project static checks found no remaining findings in this file; whole-project dependencies/builds were not verified.'}
        else:
            optimized_validation = {'status':'rejected','validator':optimized_validation.get('validator'),
                'message':f'Candidate still has {len(opt_findings)} static finding(s); optimization withheld.'}
    return {
        'filename': filename or 'Pasted code', 'language': lang, 'total_issues': len(findings), 'errors': errors, 'warnings': warnings, 'info': infos,
        'issues': findings,
        'summary': (f'{len(findings)} potential issue(s): {errors} error/high, {warnings} warning(s), {infos} informational/style.' if findings else 'No issues detected by the enabled checks.'),
        'metadata': meta,
        'corrected_code': corrected,
        'corrected_code_validation': corrected_validation,
        'corrected_code_findings': corrected_code_findings,
        'optimized_code': optimized,
        'optimized_code_validation': optimized_validation,
        'optimization_notes': ai_result.get('optimization_notes', ''),
        'ai_summary': ai_result.get('summary', ''),
        'ai_model': ai_result.get('model'),
        'ai_status': ai_result.get('status', 'unknown'),
        'analysis_sources': ['Static analysis'] + (['Gemini AI'] if ai_result.get('status') == 'completed' else []),
        'disclaimer': 'Corrected and optimized code is displayed only when an available dedicated validator and file-level static checks accept it without diagnostics. Rejected candidates include remaining file-level findings where available. Unsupported or unavailable validation causes the suggestion to be withheld. AI and static analysis can miss defects or report false positives. Submitted source is analyzed as text and is not executed by this application. When AI review is enabled, source text (with common inline secrets masked) is sent to Google Gemini using the owner-configured API key. Validate suggested changes with tests and review.',
    }

@app.post('/api/analyze')
def analyze(req: AnalyzeRequest):
    if not req.code.strip():
        raise HTTPException(400, 'Please provide source code.')
    if len(req.code.encode('utf-8')) > MAX_FILE:
        raise HTTPException(413, 'Code exceeds the 1 MB per-file limit.')
    return analyze_one(req.code, req.filename, req.language, req.use_ai)

async def read_upload(upload: UploadFile):
    data = await upload.read(MAX_FILE + 1)
    if len(data) > MAX_FILE:
        raise HTTPException(413, f'{upload.filename} exceeds the 1 MB per-file limit.')
    try:
        return data.decode('utf-8-sig')
    except UnicodeDecodeError:
        raise HTTPException(415, f'{upload.filename} is not a UTF-8 text source file.')

@app.post('/api/analyze-files')
async def analyze_files(files: list[UploadFile] = File(...), use_ai: bool = True):
    results = []; total = 0; expanded_total = 0; ai_calls = 0
    for upload in files:
        name = Path(upload.filename or 'uploaded.txt').name
        raw = await upload.read(MAX_TOTAL + 1); total += len(raw)
        if total > MAX_TOTAL:
            raise HTTPException(413, 'Combined upload exceeds 8 MB.')
        if name.lower().endswith('.zip'):
            try:
                z = ZipFile(io.BytesIO(raw))
            except BadZipFile:
                raise HTTPException(400, f'{name} is not a valid ZIP archive.')
            accepted = 0
            for info in z.infolist():
                if info.is_dir() or Path(info.filename).suffix.lower() not in ALLOWED_TEXT:
                    continue
                if info.file_size > MAX_FILE or (info.file_size > 0 and info.file_size / max(info.compress_size, 1) > 100):
                    continue
                if accepted >= MAX_FILES:
                    break
                expanded_total += info.file_size
                if expanded_total > MAX_TOTAL:
                    raise HTTPException(413, 'Combined expanded source content exceeds 8 MB.')
                try:
                    text = z.read(info).decode('utf-8-sig')
                except UnicodeDecodeError:
                    continue
                # Avoid excessive owner-key usage on huge archives; first 20 files receive AI review by default.
                file_ai = use_ai and ai_calls < MAX_AI_FILES
                result = analyze_one(text, Path(info.filename).name, use_ai=file_ai)
                if file_ai and result.get('ai_status') in {'completed', 'error'}:
                    ai_calls += 1
                results.append(result); accepted += 1
        else:
            if len(raw) > MAX_FILE:
                raise HTTPException(413, f'{name} exceeds the {MAX_FILE // 1_000_000} MB per-file limit.')
            if Path(name).suffix.lower() not in ALLOWED_TEXT:
                continue
            try:
                text = raw.decode('utf-8-sig')
            except UnicodeDecodeError:
                continue
            file_ai = use_ai and ai_calls < MAX_AI_FILES
            result = analyze_one(text, name, use_ai=file_ai)
            if file_ai and result.get('ai_status') in {'completed', 'error'}:
                ai_calls += 1
            results.append(result)
    if not results:
        raise HTTPException(400, 'No supported UTF-8 source files were found. Supported languages: C, C++, CSS, F#, Fortran, Go, HTML, Java, JavaScript, Kotlin, PHP, Pascal, Perl, Python, R, Ruby, SQL, TypeScript, C#, and Rust.')
    return {'file_count': len(results), 'uploaded_filenames': [r['filename'] for r in results], 'total_issues': sum(r['total_issues'] for r in results), 'results': results,
            'ai_review_file_limit': MAX_AI_FILES, 'disclaimer': 'Uploaded programs are analyzed as text and never executed. If AI review is enabled, source text (with common inline secrets masked) is sent to Google Gemini using the owner-configured API key.'}

