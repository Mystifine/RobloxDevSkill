"""The skill's shape at a glance, for a quality update's analyse, optimise and budget steps (references/learning/quality-update.md).

  python tests/skill_report.py map                    every reference: tokens, its headings, the route rows and the references that load it
  python tests/skill_report.py budgets                SKILL.md, every reference and every typical task against its limit, tightest first
  python tests/skill_report.py budgets --raise WHY    each limit a total now passes goes to that total rounded up to 50, WHY added to its comment
        [--only KEY...]                               only those totals ('SKILL.md', 'route:<task>'), so each group gets its own reason
  python tests/skill_report.py overlap [--words N]    passages of N or more words (default 12) found in two files: one-home-per-fact candidates

Tokens are characters / 4, as tests/python/test_skill_shape.py counts them; the limits live there and --raise edits that file.
--raise never raises the one-reference limit: a reference over it splits along its routes (docs/developing.md).
Exit codes: 0; 1 when budgets finds a total over its limit (without --raise), or --raise had nothing to raise."""
import argparse
import importlib.util
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHAPE = ROOT / 'tests' / 'python' / 'test_skill_shape.py'


def shape():
    spec = importlib.util.spec_from_file_location('test_skill_shape', SHAPE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def references():
    return sorted((ROOT / 'references').rglob('*.md'))


def route_rows():
    """(task words, [reference paths]) for each row of SKILL.md's route table."""
    text = (ROOT / 'SKILL.md').read_text(encoding='utf-8')
    table = text[text.index('## Route'):text.index('## Scripts')]
    rows = []
    for line in table.splitlines():
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        if len(cells) == 2 and not set(cells[0]) <= set('-: ') and cells[0] != 'Task':
            rows.append((cells[0], re.findall(r'`([\w/-]+\.md)`', cells[1])))
    return rows


def ceil50(n):
    return int(math.ceil(n / 50.0) * 50)


# ---------- map ----------

def cmd_map(_args):
    s = shape()
    rows = route_rows()
    linked = defaultdict(list)
    for path in references():
        for target in s.links(path):
            file = target.partition('#')[0]
            if file.endswith('.md'):
                resolved = (path.parent / file).resolve()
                if resolved != path.resolve():
                    linked[resolved].append(path.relative_to(ROOT / 'references').as_posix())
    for path in references():
        name = path.relative_to(ROOT / 'references').as_posix()
        heads = [m.group(1) for m in re.finditer(r'(?m)^## (.+)$', path.read_text(encoding='utf-8'))]
        routes = [task for task, files in rows if name in files]
        print(f'{name}  {s.tokens(path):,} tokens')
        print(f'  routes: {"; ".join(routes) or "-"}')
        print(f'  linked from: {", ".join(sorted(set(linked[path.resolve()]))) or "-"}')
        print(f'  sections: {" | ".join(heads) or "-"}')
    return 0


# ---------- budgets ----------

def totals(s):
    """{key: (total, limit)}: 'SKILL.md', each reference, and each typical task as 'route:<task>'."""
    out = {'SKILL.md': (s.tokens(ROOT / 'SKILL.md'), s.SKILL_MD)}
    for path in references():
        name = path.relative_to(ROOT).as_posix()
        out[name] = (s.tokens(path), s.EXCEPTIONS.get(name, s.REFERENCE))
    skill = s.tokens(ROOT / 'SKILL.md')
    for task, (files, limit) in s.ROUTES.items():
        out[f'route:{task}'] = (skill + sum(s.tokens(ROOT / 'references' / f'{f}.md') for f in files), limit)
    return out


def untracked(s):
    """References a route row loads with no typical task of their own in ROUTES."""
    tracked = {f for files, _ in s.ROUTES.values() for f in files}
    loaded = {f[:-3] for _, files in route_rows() for f in files}
    return sorted(loaded - tracked)


def raise_limits(source, over, why):
    """The shape test's source with each over limit raised. `over` maps 'SKILL.md' or 'route:<task>' to its new total."""
    lines = source.splitlines(keepends=True)
    for i, line in enumerate(lines):
        m = re.match(r'(SKILL_MD = )(\d+)(\s*#\s*)?(.*?)(\r?\n)?$', line)
        if m and 'SKILL.md' in over:
            comment = f'{why}, {m.group(4)}' if m.group(4) else why
            lines[i] = f'{m.group(1)}{ceil50(over["SKILL.md"])}  # {comment}{m.group(5) or ""}'
            continue
        m = re.match(r"(\s*'([^']+)': \(\[.*?\], )(\d+)(\),)(\s*#\s*)?(.*?)(\r?\n)?$", line)
        if m and f'route:{m.group(2)}' in over:
            comment = f'{why}; {m.group(6)}' if m.group(6) else why
            lines[i] = f'{m.group(1)}{ceil50(over["route:" + m.group(2)])}{m.group(4)}  # {comment}{m.group(7) or ""}'
    return ''.join(lines)


def cmd_budgets(args):
    s = shape()
    found = totals(s)
    over = {k: t for k, (t, limit) in found.items() if t > limit}
    width = max(len(k) for k in found)
    for key, (total, limit) in sorted(found.items(), key=lambda kv: kv[1][1] - kv[1][0]):
        flag = 'OVER' if total > limit else ''
        print(f'{key:<{width}}  {total:>6,} / {limit:>6,}  headroom {limit - total:>6,}  {flag}')
    for name in untracked(s):
        print(f'no typical task in ROUTES loads references/{name}.md: add one with a comment')
    if not args.raise_why:
        return 1 if over else 0
    split = sorted(k for k in over if k.startswith('references/'))
    for name in split:
        print(f'{name} is over the one-reference limit: split it along its routes (not raised)')
    raisable = {k: t for k, t in over.items() if not k.startswith('references/') and (not args.only or k in args.only)}
    if not raisable:
        print('nothing to raise')
        return 1
    SHAPE.write_text(raise_limits(SHAPE.read_text(encoding='utf-8'), raisable, args.raise_why), encoding='utf-8', newline='')
    for key, total in sorted(raisable.items()):
        print(f'raised {key}: {found[key][1]:,} -> {ceil50(total):,}')
    return 0


# ---------- overlap ----------

WORD = re.compile(r"[a-z0-9][a-z0-9_.'/-]*")


def words(path):
    """(word, line number) of a doc's prose and code alike, lower-cased; fenced code blocks skipped."""
    out, fenced = [], False
    for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
        if line.lstrip().startswith('```'):
            fenced = not fenced
            continue
        if not fenced:
            out += [(w.strip(".'/-"), number) for w in WORD.findall(line.lower())]
    return [(w, n) for w, n in out if w]


def overlaps(texts, size):
    """Runs of `size`+ words shared by two or more files, longest first: [(words, [(file, line), ...])], each run reported
    once, from the first file (by name) holding it, with the line where each other file shares it. `texts` maps a file
    name to its (word, line) list."""
    index = defaultdict(list)
    for name, ws in texts.items():
        for i in range(len(ws) - size + 1):
            index[tuple(w for w, _ in ws[i:i + size])].append((name, ws[i][1]))
    shared = {k for k, places in index.items() if len({n for n, _ in places}) > 1}
    found = []
    for name, ws in texts.items():
        keys = [tuple(w for w, _ in ws[i:i + size]) for i in range(len(ws) - size + 1)]
        i = 0
        while i < len(keys):
            if keys[i] not in shared:
                i += 1
                continue
            j = i
            while j + 1 < len(keys) and keys[j + 1] in shared:
                j += 1
            others = {}
            for key in keys[i:j + 1]:
                for other, line in index[key]:
                    if other != name:
                        others.setdefault(other, line)
            if name < min(others):
                found.append((' '.join(w for w, _ in ws[i:j + size]), [(name, ws[i][1])] + sorted(others.items())))
            i = j + 1
    return sorted(found, key=lambda rp: -len(rp[0].split()))


def cmd_overlap(args):
    files = [ROOT / 'SKILL.md'] + references()
    texts = {p.relative_to(ROOT).as_posix(): words(p) for p in files}
    found = overlaps(texts, args.words)
    for run, places in found[:args.limit]:
        where = ', '.join(f'{n}:{l}' for n, l in places)
        print(f'{len(run.split())} words  {where}\n  {run[:240]}{"..." if len(run) > 240 else ""}')
    print(f'{len(found)} shared passages of {args.words}+ words')
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('map')
    b = sub.add_parser('budgets')
    b.add_argument('--raise', dest='raise_why', metavar='WHY')
    b.add_argument('--only', nargs='+', metavar='KEY')
    o = sub.add_parser('overlap')
    o.add_argument('--words', type=int, default=12)
    o.add_argument('--limit', type=int, default=40)
    args = parser.parse_args(argv)
    return {'map': cmd_map, 'budgets': cmd_budgets, 'overlap': cmd_overlap}[args.command](args)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
