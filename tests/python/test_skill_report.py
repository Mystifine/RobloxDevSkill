"""tests/skill_report.py: raising limits edits only what is over, and overlap finds passages shared by two files."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import skill_report  # noqa: E402

SOURCE = (
    "SKILL_MD = 3100  # a route row\n"
    "ROUTES = {\n"
    "    'audio': (['art/audio', 'safety/assets'], 7150),\n"
    "    'video': (['art/video'], 6150),  # clips and timing\n"
    "    'funnels': (['design/analytics'], 7300),  # the 10 slots\n"
    "}\n"
)


def words(text, line=1):
    return [(w, line) for w in text.split()]


class RaiseLimits(unittest.TestCase):
    def test_raises_each_over_limit_to_its_total_rounded_up_to_50_and_says_why(self):
        out = skill_report.raise_limits(SOURCE, {'SKILL.md': 3106, 'route:audio': 7151, 'route:video': 6200}, 'ads route row')
        self.assertIn("SKILL_MD = 3150  # ads route row, a route row\n", out)
        self.assertIn("'audio': (['art/audio', 'safety/assets'], 7200),  # ads route row\n", out)
        self.assertIn("'video': (['art/video'], 6200),  # ads route row; clips and timing\n", out)

    def test_leaves_every_other_line_as_it_was(self):
        out = skill_report.raise_limits(SOURCE, {'route:video': 6151}, 'why')
        self.assertIn("SKILL_MD = 3100  # a route row\n", out)
        self.assertIn("'funnels': (['design/analytics'], 7300),  # the 10 slots\n", out)
        self.assertEqual(len(out.splitlines()), len(SOURCE.splitlines()))

    def test_keeps_windows_line_endings(self):
        out = skill_report.raise_limits(SOURCE.replace('\n', '\r\n'), {'route:audio': 7160}, 'why')
        self.assertIn("7200),  # why\r\n", out)

    def test_rounds_up_to_50(self):
        self.assertEqual([skill_report.ceil50(n) for n in (7100, 7101, 7149, 7150)], [7100, 7150, 7150, 7150])


class Overlap(unittest.TestCase):
    def test_finds_a_passage_shared_by_two_files_once_with_both_lines(self):
        shared = 'a death screen opens only when a run is at stake with souls in the pot'
        texts = {
            'a.md': words('intro words here ' + shared + ' then a different ending', 3),
            'b.md': words('other text ' + shared + ' and more', 9),
        }
        found = skill_report.overlaps(texts, 12)
        self.assertEqual(len(found), 1)
        run, places = found[0]
        self.assertIn(shared, run)
        self.assertEqual([p[0] for p in places], ['a.md', 'b.md'])

    def test_ignores_repeats_inside_one_file_and_short_matches(self):
        texts = {
            'a.md': words('one two three four five six seven eight nine ten eleven twelve ' * 2),
            'b.md': words('one two three four five six seven eight nine ten eleven'),
        }
        self.assertEqual(skill_report.overlaps(texts, 12), [])

    def test_the_skill_itself_reports_without_error(self):
        self.assertEqual(skill_report.main(['overlap', '--limit', '0']), 0)


if __name__ == '__main__':
    unittest.main()
