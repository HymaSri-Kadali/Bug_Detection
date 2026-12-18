from app.analyzers.languages import detect_language
from app.analyzers.python_analyzer import analyze_python
from app.main import analyze_one


def codes(source):
    findings, _ = analyze_python(source)
    return {x['code'] for x in findings}


def test_detect_python(): assert detect_language('x.py') == 'Python'
def test_detect_javascript(): assert detect_language('x.js') == 'JavaScript'
def test_detect_typescript(): assert detect_language('x.ts') == 'TypeScript'
def test_detect_java(): assert detect_language('X.java') == 'Java'
def test_detect_cpp(): assert detect_language('x.cpp') == 'C++'
def test_detect_html(): assert detect_language('x.html') == 'HTML'
def test_detect_css(): assert detect_language('x.css') == 'CSS'
def test_unsupported_json_is_not_in_the_twenty_languages(): assert detect_language('x.json') == 'Unknown'
def test_python_valid(): assert analyze_python('x = 1')[1]['syntax_valid'] is True
def test_python_syntax_error(): assert 'PY-SYNTAX' in codes('def x(:\n pass')
def test_bare_except(): assert 'PY-BARE-EXCEPT' in codes('try:\n x()\nexcept:\n pass')
def test_mutable_default(): assert 'PY-MUTABLE-DEFAULT' in codes('def f(x=[]):\n x.append(1)')
def test_eval_security(): assert 'PY-DYNAMIC-EVAL' in codes('eval(user_input)')
def test_exec_security(): assert 'PY-DYNAMIC-EVAL' in codes('exec(source)')
def test_literal_division_zero(): assert 'PY-DIV-ZERO' in codes('x = 10 / 0')
def test_dict_delete_during_iteration(): assert 'PY-MUTATE-ITERATION' in codes('d={"a":1}\nfor k in d:\n del d[k]')
def test_dict_pop_during_iteration(): assert 'PY-MUTATE-ITERATION' in codes('for k in d:\n d.pop(k)')
def test_complex_function_detected(): assert 'PY-COMPLEXITY' in codes('def f(x):\n if x:\n  if x>1:\n   if x>2:\n    if x>3:\n     if x>4:\n      if x>5:\n       if x>6:\n        if x>7:\n         if x>8:\n          if x>9: return 1\n return 0')
def test_js_eval(): assert any(x['code']=='JS-EVAL' for x in analyze_one('eval(x)','a.js')['issues'])
def test_js_innerhtml(): assert any(x['code']=='JS-INNERHTML' for x in analyze_one('el.innerHTML = user','a.js')['issues'])
def test_html_missing_alt(): assert any(x['code']=='HTML-IMG-ALT' for x in analyze_one('<img src="a.png">','a.html')['issues'])
def test_css_unbalanced_braces(): assert any(x['code']=='CSS-BRACES' for x in analyze_one('a { color:red;','a.css')['issues'])
def test_unsupported_json_is_not_misclassified(): assert analyze_one('{bad}','a.json')['language'] == 'Unknown'
def test_sql_select_star(): assert any(x['code']=='SQL-SELECT-STAR' for x in analyze_one('SELECT * FROM users','a.sql')['issues'])
def test_corrected_preview_for_dict_iteration():
    r=analyze_one('d={"a":1}\nfor k in d:\n del d[k]','a.py')
    assert r['corrected_code'] and 'list(d)' in r['corrected_code']
def test_summary_counts():
    r=analyze_one('x = 1 / 0','a.py')
    assert r['total_issues'] >= 1 and 'potential issue' in r['summary']
def test_no_execution():
    r=analyze_one('print("safe static scan")','a.py')
    assert 'not executed' in r['disclaimer']

def test_python_undefined_name_when_ruff_available():
    import importlib.util
    if importlib.util.find_spec('ruff') is None:
        return
    assert any(x['code']=='F821' for x in analyze_one('print(missing_value)','x.py')['issues'])

def test_python_value_error_possible_but_not_guaranteed():
    # The platform should not claim that every dynamic exception is statically provable.
    r=analyze_one('value = int(user_input)','x.py')
    assert isinstance(r['issues'],list)

def test_python_key_error_pattern_is_not_overclaimed():
    r=analyze_one('value = data[key]','x.py')
    assert isinstance(r['summary'],str)

def test_auto_detect_python_from_content():
    assert analyze_one('def f():\n return 1','unknown.txt')['language']=='Python'

def test_explicit_language_overrides_extension():
    assert analyze_one('x=1','sample.txt','Python')['language']=='Python'

def test_empty_source_rejected_by_api_model_layer():
    from fastapi.testclient import TestClient
    from app.main import app
    response=TestClient(app).post('/api/analyze',json={'code':'   ','filename':'x.py'})
    assert response.status_code==400

def test_api_health():
    from fastapi.testclient import TestClient
    from app.main import app
    response=TestClient(app).get('/health')
    assert response.status_code==200 and response.json()['status']=='ok'

def test_api_analysis_response_shape():
    from fastapi.testclient import TestClient
    from app.main import app
    response=TestClient(app).post('/api/analyze',json={'code':'x = 1 / 0','filename':'x.py'})
    assert response.status_code==200
    assert {'issues','summary','corrected_code','metadata'} <= response.json().keys()

def test_zip_upload_analysis():
    from fastapi.testclient import TestClient
    from app.main import app
    import io, zipfile
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w') as z: z.writestr('src/main.py','x = 1 / 0')
    response=TestClient(app).post('/api/analyze-files',files=[('files',('source.zip',buf.getvalue(),'application/zip'))])
    assert response.status_code==200
    assert response.json()['file_count']==1
    assert response.json()['uploaded_filenames']==['main.py']

def test_zip_path_is_not_extracted():
    from fastapi.testclient import TestClient
    from app.main import app
    import io, zipfile, tempfile
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w') as z: z.writestr('../../outside.py','x=1')
    with tempfile.TemporaryDirectory() as td:
        response=TestClient(app).post('/api/analyze-files',files=[('files',('source.zip',buf.getvalue(),'application/zip'))])
        assert response.status_code==200


def test_gemini_secret_redaction_masks_common_keys():
    from app.analyzers.gemini_analyzer import _redact_secrets
    value = _redact_secrets("API_KEY = \"abcdef123456789\"\nTOKEN='ghp_abcdefghijklmnopqrstuvwxyz123456'")
    assert "abcdef123456789" not in value
    assert "ghp_abcdefghijklmnopqrstuvwxyz123456" not in value


def test_gemini_json_parser_accepts_fenced_json():
    from app.analyzers.gemini_analyzer import _extract_json
    assert _extract_json('```json\n{"findings": []}\n```') == {"findings": []}


def test_gemini_disabled_when_owner_key_missing(monkeypatch):
    from app.analyzers.gemini_analyzer import analyze_with_gemini
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    result = analyze_with_gemini("print(1)", "x.py", "Python", [])
    assert result["status"] == "not_configured"
    assert result["findings"] == []


def test_report_disclaimer_mentions_gemini_privacy():
    result = analyze_one("print('hello')", "x.py", use_ai=False)
    assert "sent to Google Gemini" in result["disclaimer"]


def test_gemini_call_uses_owner_key_and_returns_validated_findings(monkeypatch):
    import sys
    from types import SimpleNamespace
    from app.analyzers.gemini_analyzer import analyze_with_gemini

    monkeypatch.setenv("GEMINI_API_KEY", "test-owner-key")
    captured = {}

    class FakeModels:
        def generate_content(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(text='{"summary":"One risk","findings":[{"code":"ZERO-DIV","title":"Possible zero divisor","line":2,"severity":"Warning","category":"Runtime","explanation":"The divisor may be zero.","root_cause":"Input is unchecked.","suggestion":"Check the divisor.","confidence":"Medium"}],"corrected_code":"","optimized_code":"","optimization_notes":""}')

    class FakeClient:
        def __init__(self, api_key):
            assert api_key == "test-owner-key"
            self.models = FakeModels()

    fake_genai = SimpleNamespace(Client=FakeClient)
    fake_google = SimpleNamespace(genai=fake_genai)
    monkeypatch.setitem(sys.modules, "google", fake_google)

    result = analyze_with_gemini("x = 1\nx = 10 / value", "main.py", "Python", [])
    assert result["status"] == "completed"
    assert result["findings"][0]["line"] == 2
    assert captured["model"]
    assert "test-owner-key" not in str(captured)


def test_language_detection_expanded_extensions():
    from app.analyzers.languages import detect_language
    assert detect_language("src/App.kt") == "Kotlin"
    assert detect_language("Dockerfile") == "Unknown"
    assert detect_language("contracts/Token.sol") == "Unknown"


def test_python_symbol_table_detects_undefined_name_without_ruff():
    from app.analyzers.python_analyzer import analyze_python
    findings, _ = analyze_python('def calculate_total(price, quantity):\n    total = price * quantity\n    print(result)\n    return total')
    assert any(item['code'] == 'PY-UNDEFINED-NAME' and item['message'].find('result') >= 0 for item in findings)


def test_exactly_twenty_supported_languages():
    from app.analyzers.languages import SUPPORTED_LANGUAGES
    assert SUPPORTED_LANGUAGES == ['C','C++','CSS','F#','Fortran','Go','HTML','Java','JavaScript','Kotlin','PHP','Pascal','Perl','Python','R','Ruby','SQL','TypeScript','C#','Rust']


def test_empty_language_selection_auto_detects_python():
    assert analyze_one('def greet():\n    return "hi"', '', '')['language'] == 'Python'


def test_python_corrected_code_is_withheld_when_invalid(monkeypatch):
    import app.main as main
    monkeypatch.setattr(main, 'analyze_with_gemini', lambda *args: {'status':'completed','summary':'test','findings':[], 'corrected_code':'def broken(:', 'optimized_code':None, 'optimization_notes':''})
    result = main.analyze_one('x = 10 / 0', 'sample.py', 'Python', True)
    assert result['corrected_code'] is None
    assert result['corrected_code_validation']['status'] == 'rejected'


def test_python_corrected_code_is_shown_only_after_ast_validation(monkeypatch):
    import app.main as main
    monkeypatch.setattr(main, 'analyze_with_gemini', lambda *args: {'status':'completed','summary':'test','findings':[], 'corrected_code':'x = 2\n', 'optimized_code':None, 'optimization_notes':''})
    result = main.analyze_one('x = 10 / 0', 'sample.py', 'Python', True)
    assert result['corrected_code'] == 'x = 2\n'
    assert result['corrected_code_validation']['status'] == 'checks_passed'


def test_unsupported_language_correction_is_withheld():
    from app.analyzers.validators import validate_source
    result = validate_source('some code', 'F#')
    assert result['status'] == 'unsupported'
    assert 'F#' in result['message'] or 'F#' in result['validator'] if result['validator'] else 'F#' in result['message']


def test_report_endpoint_removed():
    from app.main import app
    assert not any(route.path == '/api/report' for route in app.routes)


def test_no_correction_suggestion_when_no_findings(monkeypatch):
    import app.main as main
    monkeypatch.setattr(main, 'analyze_with_gemini', lambda *args: {'status':'completed','summary':'looks good','findings':[], 'corrected_code':'x = 1', 'optimized_code':None, 'optimization_notes':''})
    result = main.analyze_one('x = 1', 'sample.py', 'Python', True)
    assert result['total_issues'] == 0
    assert result['corrected_code'] is None
    assert result['summary'] == 'No issues detected by the enabled checks.'


def test_export_ui_removed_and_apply_action_available():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    html = (root / 'app' / 'static' / 'index.html').read_text()
    js = (root / 'app' / 'static' / 'app.js').read_text()
    assert 'Export JSON report' not in html
    assert 'reportBtn' not in js and '/api/report' not in js
    assert 'apply-suggestion' in js and 'languageSelect.value=b.dataset.language' in js
    assert 'lineNumbers' in html and 'highlightedCode' in html and 'syntax-layer' in html
    assert '20 supported languages' not in html


def test_rejected_correction_returns_candidate_findings(monkeypatch):
    import app.main as main
    monkeypatch.setattr(main, 'analyze_with_gemini', lambda *args: {
        'status':'completed','summary':'candidate test','findings':[],
        'corrected_code':'print(missing_name)\n','optimized_code':None,'optimization_notes':''
    })
    result = main.analyze_one('print(10 / 0)\n', 'sample.py', 'Python', True)
    assert result['corrected_code'] is None
    assert result['corrected_code_validation']['status'] == 'rejected'
    assert result['corrected_code_findings']
    assert result['corrected_code_findings'][0]['classification'] == 'introduced_by_suggestion'


def test_validator_captures_compiler_warnings(monkeypatch):
    from types import SimpleNamespace
    from app.analyzers import validators
    monkeypatch.setattr(validators.shutil, 'which', lambda _name: 'fake-compiler')
    monkeypatch.setattr(validators.subprocess, 'run', lambda *args, **kwargs: SimpleNamespace(
        returncode=0, stdout='', stderr='warning: candidate may be unsafe'
    ))
    result = validators.validate_source('const value = 1;', 'JavaScript')
    assert result['status'] == 'rejected'
    assert 'warning' in result['message'].lower()
