import json, re, subprocess, tempfile
from pathlib import Path
from html.parser import HTMLParser
from .python_analyzer import issue

class MarkupParser(HTMLParser):
    pass

def analyze_generic(source: str, language: str, filename: str):
    out=[]
    def add(code,msg,line,sev='Warning',cat='Bug',why=None,fix=None): out.append(issue(code,msg,line,sev,cat,why,fix,'Medium'))
    lines=source.splitlines() or ['']
    low=source.lower()
    if language in {'JavaScript','JavaScript (JSX)','TypeScript','TypeScript (TSX)'}:
        # Ask Node to parse plain JS when available. JSX/TS require a dedicated parser, so avoid false syntax claims.
        if language=='JavaScript':
            try:
                with tempfile.NamedTemporaryFile('w',suffix='.js',encoding='utf-8',delete=False) as f: f.write(source); name=f.name
                r=subprocess.run(['node','--check',name],capture_output=True,text=True,timeout=5)
                Path(name).unlink(missing_ok=True)
                if r.returncode:
                    m=re.search(r':(\d+)',r.stderr); add('JS-SYNTAX','JavaScript syntax check failed: '+(r.stderr.strip().splitlines()[-1] if r.stderr.strip() else 'Invalid syntax.'),int(m.group(1)) if m else 1,'Error','Syntax','The JavaScript parser rejected this file.','Correct the syntax reported by Node.js.')
            except (FileNotFoundError,subprocess.TimeoutExpired): pass
        patterns=[(r'\beval\s*\(','JS-EVAL','Use of eval() can execute arbitrary strings as code.','High','Security','Avoid eval; use JSON.parse for JSON or explicit logic.'),
                  (r'\binnerHTML\s*=','JS-INNERHTML','Assigning untrusted content to innerHTML can cause cross-site scripting.','High','Security','Use textContent for plain text or sanitize HTML with a trusted sanitizer.'),
                  (r'\bvar\s+','JS-VAR','var has function scope and can cause unexpected variable visibility.','Info','Maintainability','Prefer const by default and let when reassignment is required.'),
                  (r'==(?!=)','JS-LOOSE-EQUALITY','Loose equality performs type coercion.','Warning','Bug','Use === or !== unless coercion is intentional.')]
        for pat,code,msg,sev,cat,fix in patterns:
            for i,line in enumerate(lines,1):
                if re.search(pat,line): add(code,msg,i,sev,cat,msg,fix)
        if re.search(r'\bfetch\s*\(',source) and not re.search(r'\.catch\s*\(|try\s*\{',source):
            add('JS-UNHANDLED-PROMISE','Fetch promise may not handle request failures.',1,'Warning','Reliability','Network requests can reject; an unhandled rejection can hide failures.','Use await inside try/catch or attach a .catch() handler.')
    elif language in {'HTML'}:
        try: MarkupParser().feed(source)
        except Exception as e: add('HTML-PARSE',str(e),1,'Error','Syntax','The HTML parser reported malformed markup.','Check tag nesting and attribute quoting.')
        for i,line in enumerate(lines,1):
            if re.search(r'<script\b(?![^>]*\bsrc=)',line,re.I) and 'nonce=' not in line.lower():
                add('HTML-INLINE-SCRIPT','Inline script detected; review Content Security Policy and injection risks.',i,'Warning','Security','Inline scripts can complicate a strict Content Security Policy and increase XSS risk.','Prefer an external script or a nonce/hash-based Content Security Policy.')
            if re.search(r'<img\b',line,re.I) and not re.search(r'\balt\s*=',line,re.I): add('HTML-IMG-ALT','Image is missing alternative text.',i,'Warning','Accessibility','Screen readers need meaningful alternative text for informative images.','Add an appropriate alt attribute; use alt="" for decorative images.')
            if re.search(r'on(click|load|error|mouseover)\s*=',line,re.I): add('HTML-INLINE-HANDLER','Inline event handler detected.',i,'Info','Security','Inline handlers make strict CSP harder and mix behavior with markup.','Attach event listeners from a script instead.')
    elif language in {'CSS','SCSS'}:
        if source.count('{')!=source.count('}'):
            add('CSS-BRACES','Opening and closing brace counts do not match.',1,'Error','Syntax','An unmatched brace can make following CSS rules invalid.','Match every { with a closing }.')
        for i,line in enumerate(lines,1):
            if '!important' in line: add('CSS-IMPORTANT','!important may make styles difficult to override.',i,'Info','Maintainability','Excessive specificity overrides make stylesheets harder to maintain.','Prefer a clear selector hierarchy where possible.')
            if re.search(r'#[0-9a-fA-F]{3,8}\b',line) and 'color' in line: pass
    elif language=='JSON':
        try: json.loads(source)
        except json.JSONDecodeError as e: add('JSON-SYNTAX',e.msg,e.lineno,'Error','Syntax',f'Invalid JSON at line {e.lineno}, column {e.colno}.','Check commas, quotes, brackets and trailing commas.')
    elif language=='SQL':
        for i,line in enumerate(lines,1):
            if re.search(r'\bSELECT\s+\*',line,re.I): add('SQL-SELECT-STAR','SELECT * retrieves every column.',i,'Info','Performance','Fetching unused columns increases I/O and couples code to schema changes.','Select only the columns the application needs.')
            if re.search(r'\b(password|token|secret)\s*=\s*[\'\"]',line,re.I): add('SQL-HARDCODED-SECRET','Possible hard-coded secret in SQL/source.',i,'High','Security','Credentials embedded in source can be exposed in repositories and logs.','Move secrets to a protected environment/configuration store and rotate exposed credentials.')
    # Generic security checks applicable to many languages.
    for i,line in enumerate(lines,1):
        if re.search(r'(password|api[_-]?key|secret|token)\s*[:=]\s*[\'\"][^\'\"]{6,}[\'\"]',line,re.I):
            add('SEC-HARDCODED-SECRET','Possible hard-coded credential or secret.',i,'High','Security','A credential stored in source code can leak through version control or logs.','Load it from an environment variable or a secret manager, and rotate it if real.')
    return out, {'syntax_valid':not any(x['severity']=='Error' and x['category']=='Syntax' for x in out),'functions':[],'complexity':None}
