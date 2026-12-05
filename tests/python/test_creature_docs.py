"""The creature references against the scripts they describe: every kit call a reference shows exists, takes each keyword it is
shown with, and every command-line flag shown belongs to its script. An agent builds from the references alone, so a renamed
parameter that the text still shows is a failed build."""
import ast
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
REFERENCES = sorted((ROOT / 'references' / 'rigs').glob('creature-*.md')) + [ROOT / 'references' / 'rigs' / 'custom-creatures.md']
MODULES = {'ck': 'creature_kit', 'cc': 'creature_clips', 'cp': 'creature_paint', 'rm': 'ref_match'}
# What a reference calls an instance, and the class it is one of.
INSTANCES = {'c': ('ck', 'Creature'), 'rig': ('cc', 'Rig'), 'clip': ('cc', 'Clip'), 'pose': ('cc', 'Pose')}
COMMANDS = ('ref_match.py', 'creature_studio.py', 'clip_import.py')


def signatures(name):
    """{'function': (parameters, takes anything)}, {'Class': {'method': (...)}} of a script, read without importing it."""
    tree = ast.parse((ROOT / 'scripts' / f'{name}.py').read_text(encoding='utf-8'))

    def params(fn):
        a = fn.args
        return {x.arg for x in a.posonlyargs + a.args + a.kwonlyargs} - {'self', 'cls'}, a.kwarg is not None

    functions, classes = {}, {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            functions[node.name] = params(node)
        elif isinstance(node, ast.ClassDef):
            # what an instance holds (self.notes = ...) and class-level names, then the methods
            classes[node.name] = {t.attr: (set(), True) for n in ast.walk(node) if isinstance(n, ast.Attribute)
                                  and isinstance(n.ctx, ast.Store) and isinstance(n.value, ast.Name) and n.value.id == 'self'
                                  for t in [n]}
            classes[node.name].update({t.id: (set(), True) for n in node.body if isinstance(n, ast.Assign) for t in n.targets
                                       if isinstance(t, ast.Name)})
            classes[node.name].update({n.name: params(n) for n in node.body if isinstance(n, ast.FunctionDef)})
    return functions, classes


SIGNATURES = {alias: signatures(name) for alias, name in MODULES.items()}


def resolve(prefix, names):
    """(parameters, takes anything) of prefix.names, or None when the scripts have no such thing."""
    if prefix in INSTANCES:
        alias, cls = INSTANCES[prefix]
        names = [cls, *names]
    else:
        alias = prefix
    functions, classes = SIGNATURES[alias]
    if len(names) == 1:
        if names[0] in functions:
            return functions[names[0]]
        if names[0] in classes:
            return classes[names[0]].get('__init__', (set(), False))
        return None
    if len(names) == 2 and names[0] in classes and names[1] in classes[names[0]]:
        found, anything = classes[names[0]][names[1]]
        if anything and names[0] == 'Creature':  # a volume: its own parameters and Volume's
            return found | classes['Volume']['__init__'][0], False
        return found, anything
    return None


def arguments(text, start):
    """The text between the bracket at `start` and its match (to the end of the text when it never closes)."""
    depth, quote = 0, None
    for i in range(start, len(text)):
        ch = text[i]
        if quote:
            quote = None if ch == quote and text[i - 1] != '\\' else quote
        elif ch in '\'"':
            quote = ch
        elif ch in '([{':
            depth += 1
        elif ch in ')]}':
            depth -= 1
            if depth == 0:
                return text[start + 1:i]
    return text[start + 1:]


def keywords(args):
    """The keyword names at the top level of an argument list."""
    out, depth, quote, item = [], 0, None, ''
    for ch in args + ',':
        if quote:
            quote = None if ch == quote else quote
            continue
        if ch in '\'"':
            quote = ch
        elif ch in '([{':
            depth += 1
        elif ch in ')]}':
            depth -= 1
        elif ch == ',' and depth == 0:
            m = re.match(r'\s*([A-Za-z_]\w*)\s*=(?!=)', item)
            if m:
                out.append(m.group(1))
            item = ''
            continue
        if depth >= 0:
            item += ch
    return out


def code_spans(text):
    """Every fenced block and inline code span."""
    spans = re.findall(r'```[^\n]*\n(.*?)```', text, re.S)
    spans += re.findall(r'`([^`\n]+)`', re.sub(r'```.*?```', '', text, flags=re.S))
    return spans


CALL = re.compile(r'(?<![\w.\'"])(ck|cc|cp|rm|c|rig|clip|pose)((?:\.[A-Za-z_]\w*)+)(\()?')


class Calls(unittest.TestCase):
    def test_every_call_shown_exists_with_its_keywords(self):
        wrong, seen = [], 0
        for path in REFERENCES:
            for span in code_spans(path.read_text(encoding='utf-8')):
                for m in CALL.finditer(span):
                    prefix, names = m.group(1), m.group(2)[1:].split('.')
                    found = resolve(prefix, names)
                    if found is None and len(names) > 1:  # c.volumes.append(...), rig.legs.items(): an attribute's own method
                        continue
                    seen += 1
                    where = f'{path.name}: {prefix}.{".".join(names)}'
                    if found is None:
                        wrong.append(f'{where} is not in {MODULES.get(prefix) or INSTANCES[prefix][1]}')
                        continue
                    if m.group(3):
                        params, anything = found
                        for key in keywords(arguments(span, m.end() - 1)):
                            if not anything and key not in params:
                                wrong.append(f'{where}({key}=) takes no such parameter')
        self.assertEqual(wrong, [])
        self.assertGreater(seen, 60, 'the references show the kit by its calls')

    def test_the_reader_finds_what_is_there_and_what_is_not(self):
        self.assertIsNotNone(resolve('ck', ['match']))
        self.assertIsNotNone(resolve('cc', ['Rig', 'read']))
        self.assertIsNotNone(resolve('c', ['ball']))
        self.assertIn('facing', resolve('c', ['ball'])[0], 'a volume method takes Volume\'s parameters')
        self.assertIn('mirror', resolve('c', ['ball'])[0])
        self.assertIsNone(resolve('ck', ['no_such_function']))
        self.assertIsNone(resolve('clip', ['no_such_method']))
        self.assertEqual(keywords("'Leg', [a, b], bone=('A', 'B'), into='Torso', k=fn(x=1), mirror=True"), ['bone', 'into', 'k', 'mirror'])
        self.assertEqual(arguments('f(a, (b, c), "x)")', 1), 'a, (b, c), "x)"')
        self.assertEqual(code_spans('a `b.c()` d\n```python\ne = 1\n```\n'), ['e = 1\n', 'b.c()'])


class Parameters(unittest.TestCase):
    def test_every_keyword_named_alone_is_some_functions_parameter(self):
        # `facing=`, `into=`, `near=`: a parameter named in passing must exist somewhere in the kit.
        known = set()
        for functions, classes in SIGNATURES.values():
            for params, _ in functions.values():
                known |= params
            for methods in classes.values():
                for params, _ in methods.values():
                    known |= params
        wrong = []
        for path in REFERENCES:
            for span in code_spans(path.read_text(encoding='utf-8')):
                m = re.fullmatch(r'([a-z_][a-z_0-9]*)=(?:[^=].*)?', span.strip())
                if m and m.group(1) not in known:
                    wrong.append(f'{path.name}: `{span}`')
        self.assertEqual(wrong, [])


class Flags(unittest.TestCase):
    def test_every_flag_shown_with_a_script_is_one_of_its_flags(self):
        wrong, seen = [], set()
        for path in REFERENCES:
            for span in code_spans(path.read_text(encoding='utf-8')):
                for line in span.replace('\\\n', ' ').splitlines():  # a command continued over two lines is one command
                    script = next((s for s in COMMANDS if s in line), None)
                    if not script:
                        continue
                    source = (ROOT / 'scripts' / script).read_text(encoding='utf-8')
                    for flag in re.findall(r'(?<![\w-])(--[a-z][a-z-]*)', line[line.index(script):]):
                        seen.add(f'{script} {flag}')
                        if f"'{flag}'" not in source:
                            wrong.append(f'{path.name}: {script} {flag}')
        self.assertEqual(wrong, [])
        self.assertGreater(len(seen), 6)
        self.assertIn('clip_import.py --sheet', seen, 'the flags of a continued line are read')

    def test_modes_shown_are_modes(self):
        modes = {'creature_studio.py': {'preview', 'setup', 'audit', 'hold', 'remove', 'publish'}, 'clip_import.py': {'rbxanim', 'deltas', 'clean'},
                 'ref_match.py': {'mask', 'measure', 'palette', 'compare', 'fit'}}
        wrong = []
        for path in REFERENCES:
            for span in code_spans(path.read_text(encoding='utf-8')):
                for script, known in modes.items():
                    for m in re.finditer(re.escape(script) + r' ([a-z]+)\b', span):
                        if m.group(1) not in known:
                            wrong.append(f'{path.name}: {script} {m.group(1)}')
        self.assertEqual(wrong, [])


if __name__ == '__main__':
    unittest.main()
