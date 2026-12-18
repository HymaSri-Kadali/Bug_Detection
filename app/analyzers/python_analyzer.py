import ast
import builtins
import symtable
import re
import subprocess
import sys
import importlib.util
import tempfile
from pathlib import Path


def issue(code, message, line, severity='Warning', category='Bug', explanation=None, suggestion=None, confidence='High', corrected_code=None):
    return {'code': code, 'message': message, 'line': line or 1, 'column': 1, 'severity': severity,
            'category': category, 'confidence': confidence, 'explanation': explanation or message,
            'suggestion': suggestion or '', 'corrected_code': corrected_code}


def analyze_python(source: str):
    findings=[]
    try:
        tree=ast.parse(source)
    except SyntaxError as e:
        line=e.lineno or 1
        findings.append(issue('PY-SYNTAX', e.msg, line, 'Error', 'Syntax',
            f'Python cannot parse this source: {e.msg}. The parser stopped near line {line}.',
            'Fix the reported syntax before expecting the program to run.'))
        return findings, {'syntax_valid':False,'complexity':None}

    # AST-backed checks: deterministic and intentionally conservative.
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            findings.append(issue('PY-BARE-EXCEPT','Bare except catches every exception.',node.lineno,'Warning','Reliability',
                'A bare except can hide programming errors and also catches exceptions such as KeyboardInterrupt.',
                'Catch the specific exception types expected, or use `except Exception as exc` and log the error.'))
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for default in node.args.defaults + [d for d in node.args.kw_defaults if d is not None]:
                if isinstance(default,(ast.List,ast.Dict,ast.Set)) or (isinstance(default,ast.Call) and isinstance(default.func,ast.Name) and default.func.id in {'list','dict','set'}):
                    findings.append(issue('PY-MUTABLE-DEFAULT','Mutable default argument is shared between function calls.',default.lineno,'Warning','Bug',
                        'Python evaluates default arguments once when the function is defined. Mutating this list/dict/set can leak state between calls.',
                        'Use `None` as the default and create a new collection inside the function.'))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in {'eval','exec'}:
                findings.append(issue('PY-DYNAMIC-EVAL',f'Use of {node.func.id}() can execute dynamically supplied code.',node.lineno,'High','Security',
                    'Executing strings as code can allow arbitrary code execution when input is not fully trusted.',
                    'Avoid eval/exec. Parse data with a safe format such as json.loads, or use an explicit allowlist.'))
            if node.func.id == 'input' and False:
                pass
        if isinstance(node, ast.BinOp) and isinstance(node.op,(ast.Div,ast.FloorDiv,ast.Mod)) and isinstance(node.right,ast.Constant) and node.right.value == 0:
            findings.append(issue('PY-DIV-ZERO','Division by a literal zero will raise ZeroDivisionError.',node.lineno,'Error','Runtime',
                'The divisor is the constant 0, so this expression cannot complete.', 'Check that the divisor is non-zero before performing the operation.'))
        if isinstance(node, ast.For) and isinstance(node.iter,ast.Name):
            target=node.iter.id
            for child in ast.walk(node):
                if isinstance(child,ast.Delete) and any((isinstance(t,ast.Name) and t.id==target) or (isinstance(t,ast.Subscript) and isinstance(t.value,ast.Name) and t.value.id==target) for t in child.targets):
                    findings.append(issue('PY-MUTATE-ITERATION',f'`{target}` is modified while it is being iterated.',child.lineno,'Error','Runtime',
                        'Deleting entries from a dictionary or set while iterating over it can raise RuntimeError or skip elements.',
                        f'Iterate over a snapshot, for example `for key in list({target}):`, or build a new collection.'))
                if isinstance(child,ast.Call) and isinstance(child.func,ast.Attribute) and isinstance(child.func.value,ast.Name) and child.func.value.id==target and child.func.attr in {'pop','remove','clear'}:
                    findings.append(issue('PY-MUTATE-ITERATION',f'`{target}` is mutated while being iterated.',child.lineno,'Warning','Runtime',
                        'Changing a collection during iteration can invalidate the iterator or skip elements.',
                        f'Iterate over a copy, such as `for item in list({target}):`, or collect changes and apply them afterwards.'))

    # Standard-library symbol-table pass catches unresolved global names even when Ruff is unavailable.
    try:
        symbol_root = symtable.symtable(source, "<submitted>", "exec")
        module_defined = {
            symbol.get_name() for symbol in symbol_root.get_symbols()
            if symbol.is_assigned() or symbol.is_imported()
        }
        implicit_module_names = {"__name__", "__file__", "__package__", "__doc__", "__annotations__", "__builtins__", "__spec__", "__loader__", "__cached__"}
        builtin_names = set(dir(builtins)) | implicit_module_names
        load_locations = {}
        for item in ast.walk(tree):
            if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Load):
                load_locations.setdefault(item.id, item.lineno)
        pending = set()
        def inspect_scope(scope):
            for symbol in scope.get_symbols():
                name = symbol.get_name()
                if (symbol.is_global() and symbol.is_referenced() and not symbol.is_assigned()
                        and not symbol.is_imported() and name not in builtin_names
                        and name not in module_defined):
                    pending.add(name)
            for child_scope in scope.get_children():
                inspect_scope(child_scope)
        inspect_scope(symbol_root)
        for name in sorted(pending):
            findings.append(issue(
                'PY-UNDEFINED-NAME', f"Name '{name}' is referenced but is not defined.",
                load_locations.get(name, 1), 'Error', 'Variables',
                f"Python cannot resolve '{name}' in the current or module scope. This will raise NameError when this path executes.",
                f"Define '{name}', correct the spelling, or import it before it is used."
            ))
    except (SyntaxError, ValueError):
        pass

    # Ruff adds broad syntax/style/name checks if installed.
    if importlib.util.find_spec('ruff') is not None:
        try:
            with tempfile.TemporaryDirectory() as td:
                p=Path(td)/'submitted.py'; p.write_text(source,encoding='utf-8')
                run=subprocess.run([sys.executable,'-m','ruff','check','--isolated','--select','E,F,B','--output-format','json',str(p)],capture_output=True,text=True,timeout=8)
                if run.returncode in (0,1):
                    import json
                    for item in json.loads(run.stdout or '[]'):
                        code=item.get('code','RUFF'); loc=item.get('location') or {}; msg=item.get('message','')
                        if any(x['code']==code and x['line']==loc.get('row') for x in findings): continue
                        sev='Error' if code.startswith(('F','E9','B')) else 'Warning'
                        cat='Variables' if code.startswith('F') else 'Code Quality'
                        fix = item.get('fix') or {}
                        findings.append(issue(code,msg,loc.get('row'),sev,cat,msg,fix.get('message') or 'Review this finding and apply the appropriate correction.'))
        except (FileNotFoundError, subprocess.TimeoutExpired, ValueError):
            pass

    # Bandit security checks are optional at runtime but included in requirements.
    if importlib.util.find_spec('bandit') is not None:
        try:
            with tempfile.TemporaryDirectory() as td:
                p=Path(td)/'submitted.py'; p.write_text(source,encoding='utf-8')
                run=subprocess.run([sys.executable,'-m','bandit','-q','-f','json',str(p)],capture_output=True,text=True,timeout=8)
                if run.stdout.strip():
                    import json
                    payload=json.loads(run.stdout)
                    for item in payload.get('results',[]):
                        line=item.get('line_number',1); test=item.get('test_id','BANDIT')
                        findings.append(issue(test,item.get('issue_text','Potential security issue'),line,
                            'High' if item.get('issue_severity')=='HIGH' else 'Warning','Security',
                            item.get('issue_text','Bandit identified a security-relevant pattern.'),
                            item.get('more_info') or 'Review the unsafe operation and use a safer alternative.',
                            'High' if item.get('confidence')=='HIGH' else 'Medium'))
        except (FileNotFoundError, subprocess.TimeoutExpired, ValueError):
            pass

    # Approximate cyclomatic complexity for functions (AST decision points).
    funcs=[]
    for n in ast.walk(tree):
        if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)):
            complexity=1+sum(isinstance(x,(ast.If,ast.For,ast.AsyncFor,ast.While,ast.IfExp,ast.ExceptHandler,ast.comprehension)) for x in ast.walk(n))
            funcs.append({'name':n.name,'line':n.lineno,'complexity':complexity})
            if complexity>=11:
                findings.append(issue('PY-COMPLEXITY',f'Function `{n.name}` has estimated cyclomatic complexity {complexity}.',n.lineno,'Warning','Maintainability',
                    'Many decision paths make a function harder to understand and test.',
                    'Consider extracting cohesive helper functions and reducing nested conditionals.'))
    return dedupe(findings), {'syntax_valid':True,'functions':funcs,'complexity':sum(x['complexity'] for x in funcs)}


def dedupe(items):
    seen=set(); out=[]
    for x in items:
        k=(x['code'],x['line'],x['message'])
        if k not in seen: seen.add(k); out.append(x)
    return sorted(out,key=lambda x:(x['line'],x['severity']))
