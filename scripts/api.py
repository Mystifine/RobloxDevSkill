"""What one of the skill's Python scripts offers: its public functions, classes and methods with their signatures and
docstrings, read from the source without importing it, so a module that needs Blender answers from any shell and its
source stays out of context.

    python api.py creature_kit                    every public name on one line: its signature and its docstring's first sentence
    python api.py creature_kit match Creature.build   those in full (a class name gives the class and all its methods)
    python api.py creature_kit --find floor       the names whose signature or docstring mentions a word, one line each
    python api.py creature_kit --doc              the module's own docstring: the overview and the worked example
    python api.py creature_kit --all              everything in full

The script is a name in this folder (with or without .py) or a path. A name with no docstring is listed as such.
From Python: api.names(path) gives [(name, signature, docstring or None)], classes and their methods included."""
import argparse
import ast
import sys
from pathlib import Path


def _public(name):
    return not name.startswith('_') or name == '__init__'


def names(path):
    """Every public function, class and method of a script: [(name, signature, docstring or None)], in source order. A
    method is named Class.method; a class's own entry carries its docstring and no signature."""
    tree = ast.parse(Path(path).read_text(encoding='utf-8'))
    out = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and _public(node.name) and node.name != '__init__':
            out.append((node.name, f'({ast.unparse(node.args)})', ast.get_docstring(node)))
        elif isinstance(node, ast.ClassDef) and _public(node.name):
            out.append((node.name, '', ast.get_docstring(node)))
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and _public(item.name):
                    if item.name == '__init__' and not ast.get_docstring(item):
                        continue  # the class's own docstring is what says how it is made
                    args = ast.unparse(item.args)
                    args = args[5:].lstrip(', ') if args.startswith('self') else args  # staticmethods keep theirs
                    out.append((f'{node.name}.{item.name}', f'({args})', ast.get_docstring(item)))
    return out


def module_doc(path):
    """The script's own docstring, or None."""
    return ast.get_docstring(ast.parse(Path(path).read_text(encoding='utf-8')))


def _first(doc):
    """A docstring's first sentence, on one line."""
    text = ' '.join(doc.split())
    cut = text.find('. ')
    return text if cut < 0 else text[:cut + 1]


def find(script):
    """The path of a script given by name (in this folder, .py optional) or by path."""
    p = Path(script)
    if p.is_file():
        return p
    here = Path(__file__).resolve().parent
    for q in (here / script, here / f'{script}.py'):
        if q.is_file():
            return q
    raise SystemExit(f'api: no script {script} in {here}')


def main(argv=None):
    """The command line (the module's docstring lists its forms); returns the exit code."""
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('script', help='a script of this folder by name, or a path')
    ap.add_argument('names', nargs='*', help='names to print in full: match, Creature, Creature.build')
    ap.add_argument('--find', metavar='WORD', help='list the names whose signature or docstring mentions WORD')
    ap.add_argument('--doc', action='store_true', help="print the module's docstring")
    ap.add_argument('--all', action='store_true', help='print every name in full')
    a = ap.parse_args(argv)
    path = find(a.script)
    rows = names(path)
    if a.doc:
        print(module_doc(path) or '(no docstring)')
        return 0
    wanted = set(a.names)
    missing = wanted - {n for n, _, _ in rows} - {n.split('.')[0] for n, _, _ in rows}
    if missing:
        raise SystemExit(f"api: {path.name} has no public {', '.join(sorted(missing))} (python api.py {path.stem} lists them)")
    for name, sig, doc in rows:
        full = a.all or name in wanted or name.split('.')[0] in wanted
        if a.find and a.find.lower() not in f'{name}{sig} {doc or ""}'.lower():
            continue
        if not full and wanted:
            continue
        if full:
            print(f'{name}{sig}\n    ' + (doc or '(no docstring)').replace('\n', '\n    ') + '\n')
        else:
            print(f'{name}{sig}: {_first(doc) if doc else "(no docstring)"}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
