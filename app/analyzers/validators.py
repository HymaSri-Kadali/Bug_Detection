"""Best-effort, non-executing syntax checks for proposed corrected source."""
from __future__ import annotations
import ast
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path


def validate_source(source: str, language: str) -> dict:
    """Return validated/rejected/unsupported with an honest validator description."""
    try:
        if language == 'Python':
            ast.parse(source)
            return {'status': 'validated', 'validator': 'Python AST parser', 'message': 'Python syntax parsed successfully.'}
        if language == 'SQL':
            try:
                import sqlglot
                sqlglot.parse(source)
                return {'status': 'validated', 'validator': 'SQLGlot parser', 'message': 'SQL parsed successfully (dialect defaults may differ).'}
            except ImportError:
                return _unsupported('SQLGlot is not installed; SQL syntax could not be independently validated.')
            except Exception as exc:
                return _invalid('SQLGlot parser', str(exc))
        if language == 'CSS':
            try:
                import tinycss2
                rules = tinycss2.parse_stylesheet(source, skip_whitespace=True, skip_comments=True)
                errors = [x for x in rules if x.type == 'error']
                if errors: return _invalid('tinycss2 parser', '; '.join(x.message for x in errors))
                return {'status': 'validated', 'validator': 'tinycss2 parser', 'message': 'CSS parsed without parser errors.'}
            except ImportError:
                return _unsupported('tinycss2 is not installed; CSS syntax could not be independently validated.')
        if language == 'HTML':
            from html.parser import HTMLParser
            class Parser(HTMLParser): pass
            parser = Parser(); parser.feed(source); parser.close()
            return {'status': 'partial', 'validator': 'Python HTMLParser', 'message': 'HTML tokenization completed; this parser does not enforce full HTML5 conformance.'}
        commands = {
            'JavaScript': (['node', '--check'], '.js'),
            'TypeScript': (['tsc', '--noEmit', '--pretty', 'false'], '.ts'),
            'Go': (['gofmt', '-d'], '.go'),
            'Ruby': (['ruby', '-c'], '.rb'),
            'PHP': (['php', '-l'], '.php'),
            'Perl': (['perl', '-c'], '.pl'),
            'R': (['Rscript', '-e', 'parse(file=commandArgs(TRUE)[1])'], '.R'),
            'Fortran': (['gfortran', '-fsyntax-only'], '.f90'),
            'C': (['gcc', '-fsyntax-only'], '.c'),
            'C++': (['g++', '-fsyntax-only'], '.cpp'),
            'Java': (['javac', '-proc:none', '-d'], '.java'),
            'Rust': (['rustc', '--emit=metadata', '-o'], '.rs'),
            'Kotlin': (['kotlinc'], '.kt'),
            'Pascal': (['fpc', '-Cn'], '.pas'),
        }
        if language == 'C#':
            return _unsupported('A C# compiler/project context (for example, dotnet build) is required; no standalone syntax-only check is configured.')
        if language == 'F#':
            return _unsupported('An F# project/compiler context is required; no safe standalone syntax-only check is configured.')
        spec = commands.get(language)
        if not spec:
            return _unsupported(f'No dedicated syntax validator is configured for {language}.')
        executable = spec[0][0]
        if not shutil.which(executable):
            return _unsupported(f'{executable} is not installed; proposed {language} code was not validated.')
        command, suffix = spec
        with tempfile.TemporaryDirectory(prefix='codereview_validate_') as td:
            path = Path(td) / ('Main' + suffix if language == 'Java' else 'proposed' + suffix)
            path.write_text(source, encoding='utf-8')
            if language == 'Java': args = command + [td, str(path)]
            elif language in {'Rust'}: args = command + [str(path), '-o', str(Path(td)/'out.rmeta')]
            elif language == 'Kotlin': args = command + [str(path), '-d', str(Path(td)/'out.jar')]
            else: args = command + [str(path)]
            try:
                proc = subprocess.run(args, capture_output=True, text=True, timeout=12, cwd=td)
            except subprocess.TimeoutExpired:
                return _unsupported(f'{executable} validation timed out; proposed code was not approved for display.')
            output = '\n'.join(part.strip() for part in (proc.stdout, proc.stderr) if part.strip())
            if proc.returncode != 0:
                return _invalid(executable, output[-1800:] or 'The validator rejected the source.')
            # A successful exit can still carry compiler warnings; never approve those.
            if re.search(r'\b(warning|error)\b', output, flags=re.IGNORECASE):
                return _invalid(executable, output[-1800:] or 'The validator reported diagnostics.')
            return {'status': 'validated', 'validator': executable, 'message': 'The available compiler/parser accepted the source in syntax/check-only mode without reported warnings.'}
    except SyntaxError as exc:
        return _invalid('Python AST parser', f'{exc.msg} (line {exc.lineno})')
    except Exception as exc:
        return _unsupported(f'Validation could not be completed ({type(exc).__name__}); proposed code was withheld.')


def _invalid(validator: str, message: str) -> dict:
    return {'status': 'rejected', 'validator': validator, 'message': message[:2000]}


def _unsupported(message: str) -> dict:
    return {'status': 'unsupported', 'validator': None, 'message': message}
