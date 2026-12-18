from pathlib import Path

SUPPORTED_LANGUAGES = [
    'C', 'C++', 'CSS', 'F#', 'Fortran', 'Go', 'HTML', 'Java', 'JavaScript',
    'Kotlin', 'PHP', 'Pascal', 'Perl', 'Python', 'R', 'Ruby', 'SQL',
    'TypeScript', 'C#', 'Rust',
]

EXTENSIONS = {
    '.c': 'C', '.h': 'C', '.cc': 'C++', '.cpp': 'C++', '.cxx': 'C++', '.hpp': 'C++',
    '.css': 'CSS', '.fs': 'F#', '.fsi': 'F#', '.fsx': 'F#', '.f': 'Fortran', '.for': 'Fortran', '.f90': 'Fortran', '.f95': 'Fortran', '.f03': 'Fortran',
    '.go': 'Go', '.html': 'HTML', '.htm': 'HTML', '.java': 'Java', '.js': 'JavaScript', '.mjs': 'JavaScript', '.cjs': 'JavaScript',
    '.kt': 'Kotlin', '.kts': 'Kotlin', '.php': 'PHP', '.pas': 'Pascal', '.pp': 'Pascal', '.pl': 'Perl', '.pm': 'Perl',
    '.py': 'Python', '.pyw': 'Python', '.r': 'R', '.R': 'R', '.rb': 'Ruby', '.sql': 'SQL', '.ts': 'TypeScript', '.tsx': 'TypeScript',
    '.cs': 'C#', '.rs': 'Rust',
}


def detect_language(filename: str = '', source: str = '') -> str:
    """Detect only the 20 supported languages; return Unknown when evidence is weak."""
    ext = Path(filename or '').suffix.lower()
    if ext in EXTENSIONS:
        return EXTENSIONS[ext]
    text = (source or '').strip()
    if not text:
        return 'Unknown'
    if text.startswith(('<!DOCTYPE html', '<html', '<head', '<body')) or ('<html' in text[:500].lower()): return 'HTML'
    if text.startswith(('{', '[')):
        # JSON is deliberately not in the supported 20; do not mislabel it as another language.
        return 'Unknown'
    if any(token in text for token in ('def ', 'import ', 'from ', 'if __name__', 'print(')) and not any(token in text for token in ('function ', '=>', 'const ', 'let ')): return 'Python'
    if 'package main' in text or 'func main(' in text: return 'Go'
    if '#include' in text:
        return 'C++' if any(x in text for x in ('std::', 'iostream', 'cout')) else 'C'
    if 'using System' in text or 'namespace ' in text: return 'C#'
    if 'public static void main' in text: return 'Java'
    if 'fun main(' in text: return 'Kotlin'
    if 'fn main(' in text or 'let mut ' in text: return 'Rust'
    if '<?php' in text: return 'PHP'
    if 'SELECT ' in text.upper() and ' FROM ' in text.upper(): return 'SQL'
    if 'function ' in text or 'console.log' in text or '=>' in text: return 'JavaScript'
    if '<-' in text and ('library(' in text or 'data.frame(' in text): return 'R'
    if 'puts ' in text or 'def initialize' in text: return 'Ruby'
    if re_fortran(text): return 'Fortran'
    if 'module ' in text.lower() and 'let ' in text: return 'F#'
    return 'Unknown'


def re_fortran(text: str) -> bool:
    low = text.lower()
    return 'program ' in low and ('implicit none' in low or 'end program' in low)
