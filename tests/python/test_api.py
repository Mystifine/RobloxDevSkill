"""scripts/api.py: a script's public names with their signatures and docstrings, read from its source, and the rule it
lets the documents lean on: every public name of the creature scripts says what it does."""
import contextlib
import io
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import api  # noqa: E402

DOCUMENTED = ('creature_kit', 'creature_paint', 'creature_clips', 'ref_match', 'api')


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = api.main(list(argv))
    return code, out.getvalue()


class Names(unittest.TestCase):
    def test_a_script_that_needs_blender_is_listed_without_it(self):
        code, text = run('creature_kit')
        self.assertEqual(code, 0)
        names = [line.split('(')[0].split(':')[0] for line in text.splitlines()]
        for name in ('hero_px', 'Creature', 'Creature.__init__', 'Creature.build', 'match', 'solve_view', 'web', 'bundle'):
            self.assertIn(name, names)
        self.assertEqual([n for n in names if n.split('.')[-1].startswith('_') and not n.endswith('__init__')], [], 'private names stay out')
        build = next(line for line in text.splitlines() if line.startswith('Creature.build('))
        self.assertTrue(build.startswith('Creature.build(draft=False, '), 'a method is shown without self')
        self.assertTrue(build.endswith('.'), 'and its docstring\'s first sentence')
        self.assertEqual(len(text.splitlines()), len(api.names(api.find('creature_kit'))), 'one line a name')

    def test_names_print_in_full_and_a_class_brings_its_methods(self):
        code, text = run('creature_kit', 'horn', 'Volume')
        self.assertEqual(code, 0)
        self.assertIn('sink: studs the base carries on', text)
        self.assertIn('Volume.sdf(P)\n    ', text)
        self.assertNotIn('\nmatch(', text)

    def test_find_lists_what_mentions_a_word_and_doc_prints_the_overview(self):
        _, text = run('creature_kit', '--find', 'scallop')
        self.assertEqual([line.split('(')[0] for line in text.splitlines()], ['web'])
        _, doc = run('creature_kit', '--doc')
        self.assertIn("ck.Creature('Fox'", doc)
        _, everything = run('api', '--all')
        self.assertIn('names(path)\n    Every public function, class and method', everything)

    def test_an_unknown_name_or_script_stops_with_one_line(self):
        with self.assertRaises(SystemExit) as stop:
            run('creature_kit', 'nothing')
        self.assertIn('has no public nothing', str(stop.exception))
        with self.assertRaises(SystemExit) as stop:
            run('no_such_script')
        self.assertIn('no script no_such_script', str(stop.exception))

    def test_a_path_is_taken_as_well_as_a_name(self):
        rows = api.names(ROOT / 'scripts' / 'api.py')
        self.assertEqual([name for name, _, _ in rows], ['names', 'module_doc', 'find', 'main'])
        self.assertEqual(rows[0][1], '(path)')
        self.assertIn('without importing it', api.module_doc(ROOT / 'scripts' / 'api.py'))


class Docstrings(unittest.TestCase):
    def test_every_public_name_of_the_creature_scripts_has_one(self):
        for script in DOCUMENTED:
            missing = [name for name, _, doc in api.names(api.find(script)) if not doc]
            self.assertEqual(missing, [], f'{script}.py: the documents send the reader to these docstrings')


if __name__ == '__main__':
    unittest.main()
