"""The skill's shape: what a task pays for stays within budget, every link resolves, and every reference can be reached from the route.
docs/developing.md says why. Over a budget? Move rare detail out or split the file; raise a limit only when every task on that route needs it."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
SKILL_MD = 3200  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself, SKILL.md's rewarded-ads and quality-update route rows, an experience notifications route row, a player data route row, since saving tasks load their own file, heavy agent fan-outs sharing the plan's usage limit, Blender-only background agents beside Studio work, a cleanup route row, backslashes kept out of inline scripts with their signs, pipeline intermediates, the monetization row, review output kept out of the project with its evidence, the top bar checked in a user's Play, the rules read as production experience, long scripts kept in files
DESCRIPTION = 450  # characters: read in every session, Roblox or not
REFERENCE = 10000  # the maintainer's limit for one reference; routing still comes first, so a file splits when its routes mostly need only a part of it
EXCEPTIONS = {}
# What a typical task loads, SKILL.md included.
ROUTES = {
    'incremental': (['design/game-economy', 'design/incremental'], 11150),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; nineteenth quality update: Studio-measured text-stroke scaling, Inner-stroke insets, emulator previews and clicks, key checks, analytics name characters; SKILL.md's rewarded-ads and quality-update route rows; rebirth and +1 pacing: read from game-economy
    'luau code': (['code/coding'], 8000),
    'save recovery': (['code/coding', 'code/data'], 9300),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; SKILL.md's rewarded-ads and quality-update route rows; player data: the everyday save rules, resets, recovery and quotas, split from coding
    'teleports': (['code/coding', 'code/servers'], 8800),  # teleports, memory stores, restarts: split from coding
    'streaming': (['code/coding', 'code/streaming'], 9100),  # streamed models, binders and travel: split from coding
    'economy': (['design/game-economy'], 9500),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; nineteenth quality update: Studio-measured text-stroke scaling, Inner-stroke insets, emulator previews and clicks, key checks, analytics name characters; currencies, pacing models, ladders, live ops
    'studio testing': (['code/coding', 'code/studio-testing'], 13900),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; nineteenth quality update: Studio-measured text-stroke scaling, Inner-stroke insets, emulator previews and clicks, key checks, analytics name characters
    'performance': (['code/coding', 'code/performance'], 9500),  # measurement in its own file
    'hud': (['art/visual-style', 'ui/ui'], 11100),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; nineteenth quality update: Studio-measured text-stroke scaling, Inner-stroke insets, emulator previews and clicks, key checks, analytics name characters; SKILL.md's rewarded-ads and quality-update route rows; lists, grids and tabs moved to ui/lists
    'ui lists': (['art/visual-style', 'ui/ui', 'ui/lists'], 12350),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; nineteenth quality update: Studio-measured text-stroke scaling, Inner-stroke insets, emulator previews and clicks, key checks, analytics name characters; scrolling lists, grids, tab strips, drop-downs
    'icons': (['art/visual-style', 'ui/icons', 'safety/assets', 'safety/no-gore', 'safety/uploading'], 13950),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; upload sizing, portraits
    'vfx': (['art/visual-style', 'art/vfx', 'safety/no-gore', 'safety/uploading'], 13850),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; SKILL.md's rewarded-ads and quality-update route rows
    'hit vfx': (['art/visual-style', 'art/vfx', 'art/hit-vfx', 'safety/no-gore', 'safety/uploading'], 15050),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; attacks in their own file
    'bake': (['art/visual-style', 'art/modeling', 'art/baking'], 10450),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; SKILL.md's rewarded-ads and quality-update route rows
    'weapon': (['art/visual-style', 'art/modeling', 'rigs/gear', 'safety/no-gore', 'safety/uploading'], 15300),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; the weapon's own joint
    'character skin': (['art/visual-style', 'art/modeling', 'rigs/rigs', 'rigs/skins', 'safety/characters', 'safety/no-gore', 'safety/uploading'], 25500),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; SKILL.md's rewarded-ads and quality-update route rows; bare skin is the colored body, not a shell
    'catalog character': (['rigs/rigs', 'rigs/catalog', 'rigs/hair'], 12000),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; SKILL.md's rewarded-ads and quality-update route rows; a look from Marketplace items, with a Humanoid
    'r6-like clip': (['animation/r6-on-r15', 'animation/animation'], 11550),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; SKILL.md's rewarded-ads and quality-update route rows
    'r6-like weapon clip': (['animation/r6-on-r15', 'animation/animation', 'animation/r6-weapons'], 13050),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; weapon clips in their own file  # the weapon's own joint; R6 walks in their own file
    'blender clip': (['animation/animation', 'animation/blender'], 10750),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; was 18,700 with animate-roblox-characters loaded
    'r6-like clip in blender': (['animation/r6-on-r15', 'animation/animation', 'animation/blender'], 15150),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself
    'default r6 clips': (['animation/r6-default-set'], 4900),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself
    'funnels': (['design/analytics'], 7700),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; nineteenth quality update: Studio-measured text-stroke scaling, Inner-stroke insets, emulator previews and clicks, key checks, analytics name characters; SKILL.md's rewarded-ads and quality-update route rows
    'journeys': (['design/analytics', 'design/journeys'], 8950),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; nineteenth quality update: Studio-measured text-stroke scaling, Inner-stroke insets, emulator previews and clicks, key checks, analytics name characters; nineteenth quality update: Studio-measured text-stroke scaling, Inner-stroke insets, emulator previews and clicks, key checks, analytics name characters
    'monetization': (['design/monetization'], 7500),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; SKILL.md's rewarded-ads and quality-update route rows; products, shop, offers, gifts; split from game-economy
    'maps': (['art/visual-style', 'art/modeling', 'art/maps'], 11350),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; SKILL.md's rewarded-ads and quality-update route rows; maps, bases and buildings: their own file beside modeling
    'ui windows': (['art/visual-style', 'ui/ui', 'ui/windows'], 12050),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; nineteenth quality update: Studio-measured text-stroke scaling, Inner-stroke insets, emulator previews and clicks, key checks, analytics name characters; SKILL.md's rewarded-ads and quality-update route rows; windows, modals and sheets
    'vfx pack': (['art/visual-style', 'art/vfx', 'art/vfx-packs', 'safety/no-gore', 'safety/uploading'], 14300),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; effects from a supplied pack
    'audio': (['art/audio', 'safety/assets'], 7250),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; SKILL.md's rewarded-ads and quality-update route rows
    'video': (['art/video', 'art/visual-style'], 6300),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; SKILL.md's rewarded-ads and quality-update route rows
    'cutscene': (['art/cutscenes', 'art/vfx', 'art/visual-style'], 15950),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; SKILL.md's rewarded-ads and quality-update route rows
    'studio captures': (['code/coding', 'code/studio-testing', 'code/captures'], 15300),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; nineteenth quality update: Studio-measured text-stroke scaling, Inner-stroke insets, emulator previews and clicks, key checks, analytics name characters; a hand-over rule in studio-testing, SKILL.md's ads and quality-update rows; what captures show and miss, catching short moments
    'project cleanup': (['code/coding', 'code/cleanup'], 8950),  # retired systems, old-save code, status docs
    'hud feedback': (['art/visual-style', 'ui/ui', 'ui/hud'], 12600),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; nineteenth quality update: Studio-measured text-stroke scaling, Inner-stroke insets, emulator previews and clicks, key checks, analytics name characters; SKILL.md's rewarded-ads and quality-update route rows; gains, stat readouts, notifications
    'fight controls': (['art/visual-style', 'ui/ui', 'ui/controls'], 12850),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; nineteenth quality update: Studio-measured text-stroke scaling, Inner-stroke insets, emulator previews and clicks, key checks, analytics name characters; touch ring, PC tiles, gamepad
    'character vfx': (['art/visual-style', 'art/vfx', 'art/character-fx', 'safety/no-gore', 'safety/uploading'], 16050),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; SKILL.md's rewarded-ads and quality-update route rows; auras, transformations, payoffs, camera kicks
    'editable mesh': (['art/visual-style', 'art/modeling', 'art/editable-mesh', 'safety/uploading'], 13650),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; SKILL.md's rewarded-ads and quality-update route rows; meshes built and published in Studio
    'play input': (['code/coding', 'code/studio-testing', 'code/play-input'], 17850),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; nineteenth quality update: Studio-measured text-stroke scaling, Inner-stroke insets, emulator previews and clicks, key checks, analytics name characters; a hand-over rule in studio-testing, SKILL.md's ads and quality-update rows; clicks, prompts, camera, touch: split from studio testing
    'product setup': (['design/monetization', 'design/product-setup'], 8700),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; Open Cloud creates, updates and retries
    'offers': (['design/monetization', 'design/offers'], 10150),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; nineteenth quality update: Studio-measured text-stroke scaling, Inner-stroke insets, emulator previews and clicks, key checks, analytics name characters; shop, offers and the popup queue: split from monetization
    'chatgpt images': (['art/visual-style', 'ui/icons', 'ui/chatgpt-images', 'safety/assets', 'safety/no-gore', 'safety/uploading'], 14550),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; SKILL.md's rewarded-ads and quality-update route rows; icon sheets through ChatGPT in the user's Chrome
    'cutscene captions': (['art/cutscenes', 'art/captions', 'art/vfx', 'art/visual-style'], 16250),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; SKILL.md's rewarded-ads and quality-update route rows; spoken lines: split from cutscenes
    'notifications': (['design/notifications'], 7800),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; nineteenth quality update: Studio-measured text-stroke scaling, Inner-stroke insets, emulator previews and clicks, key checks, analytics name characters; experience notifications: strings, keys, secrets, sending, opt-in, offline reminders
    'key bindings': (['code/input'], 3950),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; keys, gamepad and on-screen bindings, freezing input
    'physics and npcs': (['code/gameplay'], 6350),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; physics, network ownership, NPC movement, playing animations in game
    'rojo project': (['code/rojo-project'], 6050),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; a new Rojo project or a Studio game converted to one
    'environment': (['art/environment'], 4850),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; lighting, atmosphere, sky, terrain, custom materials
    'custom creature': (['rigs/custom-creatures'], 6200),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; mobs, bosses and custom skeletons
    'creature from a picture': (['workflows', 'rigs/custom-creatures', 'rigs/creature-spec', 'rigs/creature-build', 'rigs/creature-clips', 'rigs/creature-studio'], 33700),  # creature-studio.md's Publish section carries what guards a permanent upload, each found by a review of the upload scripts: a named receipt that must be found, what is refused before Studio is asked, nothing sent twice in a Studio session, an upload that did not answer; A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; the whole pipeline: every stage file, each loaded as its stage comes
    'model handed over, animate and import': (['workflows', 'rigs/custom-creatures', 'rigs/creature-clips', 'rigs/creature-studio'], 19050),  # creature-studio.md's Publish section carries what guards a permanent upload, each found by a review of the upload scripts: a named receipt that must be found, what is refused before Studio is asked, nothing sent twice in a Studio session, an upload that did not answer; A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; entered at the clips: no spec or build file
    'stylized violence': (['safety/stylized-violence'], 4200),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; hits, injuries, defeat, monsters and horror shown safely
    'r6-like ik clip in blender': (['animation/r6-on-r15', 'animation/blender', 'animation/r6-ik'], 12150),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; FK or IK posing in Blender
    'onboarding': (['design/onboarding'], 5800),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; nineteenth quality update: Studio-measured text-stroke scaling, Inner-stroke insets, emulator previews and clicks, key checks, analytics name characters; tutorials and pointers
    'game design': (['design/game-design'], 9550),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; a new game, redesign or audit, the design plan
    'rewarded ads': (['design/rewarded-ads'], 4650),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; AdService rewards, the ad button, timed choices, Creator Hub ad settings: split from monetization
    'quality update': (['learning/quality-update'], 5600),  # A workflows row and the api.py pointer in SKILL.md (3,103 to 3,194, paid by every route); the creature references carry the pipeline as measured on eight creatures: studs and brick seams, masses sized to their studs, a style read from models in the place, and publishing from Studio itself; the learning cycle: analyse, learn, re-shape, optimise, budgets
}
LINK = re.compile(r'\[[^\]]*\]\(([^)\s]+)\)')


def tokens(path):
    return len(path.read_text(encoding='utf-8')) // 4


def docs():
    roots = [ROOT / 'SKILL.md', ROOT / 'README.md', ROOT / 'INSTALL.md']
    return roots + sorted((ROOT / 'references').rglob('*.md')) + sorted((ROOT / 'docs').rglob('*.md'))


def links(path):
    # Code fences and code spans show examples, not links.
    text = re.sub(r'```.*?```', '', path.read_text(encoding='utf-8'), flags=re.S)
    text = re.sub(r'`[^`\n]*`', '', text)
    return [t for t in LINK.findall(text) if not re.match(r'[a-z]+:', t)]


def route_paths():
    text = (ROOT / 'SKILL.md').read_text(encoding='utf-8')
    return re.findall(r'`([\w/-]+\.md)`', text[text.index('## Route'):text.index('## Scripts')])


def anchors(path):
    found = set()
    for line in path.read_text(encoding='utf-8').splitlines():
        m = re.match(r'#{1,6} (.+)', line)
        if m:
            slug = re.sub(r'[^\w\- ]', '', m.group(1).lower()).strip().replace(' ', '-')
            found.add(slug)
    return found


STAGES = ('rigs/creature-spec', 'rigs/creature-build', 'rigs/creature-clips', 'rigs/creature-studio')


class Workflows(unittest.TestCase):
    """references/workflows.md orders the routes for a request that crosses them; a pipeline's stage files say what they need,
    give and pass on, so a path can be entered at any stage."""

    def test_every_step_is_a_reference_the_route_table_or_a_hub_reaches(self):
        text = (ROOT / 'references/workflows.md').read_text(encoding='utf-8')
        steps = re.findall(r'\]\(([\w/-]+\.md)\)', text)
        self.assertGreater(len(steps), 15)
        for step in steps:
            self.assertTrue((ROOT / 'references' / step).is_file(), step)
        self.assertIn('`workflows.md`', (ROOT / 'SKILL.md').read_text(encoding='utf-8'))

    def test_each_stage_file_opens_with_its_contract(self):
        for stage in STAGES:
            head = (ROOT / 'references' / f'{stage}.md').read_text(encoding='utf-8').split('\n## ')[0]
            for label in ('- **Needs:**', '- **Gives:**', '- **Passes when:**'):
                self.assertEqual(head.count(label), 1, f'{stage}.md: {label}')
            self.assertLess(head.index('- **Needs:**'), head.index('- **Gives:**'))
            self.assertLess(head.index('- **Gives:**'), head.index('- **Passes when:**'))

    def test_entering_midway_loads_less_than_the_whole_path(self):
        whole, midway = (sum(tokens(ROOT / 'references' / f'{f}.md') for f in ROUTES[task][0])
                         for task in ('creature from a picture', 'model handed over, animate and import'))
        self.assertLess(midway, 0.6 * whole, 'a model handed over must not pay for the stages it skips')


class Budgets(unittest.TestCase):
    def test_skill_md_is_within_budget(self):
        self.assertLessEqual(tokens(ROOT / 'SKILL.md'), SKILL_MD, 'SKILL.md is read on every task: move detail to its reference')

    def test_description_is_within_budget(self):
        text = (ROOT / 'SKILL.md').read_text(encoding='utf-8')
        self.assertLessEqual(len(re.search(r'^description: (.*)$', text, re.M).group(1)), DESCRIPTION)

    def test_references_are_within_budget(self):
        over = {}
        for path in (ROOT / 'references').rglob('*.md'):
            name = path.relative_to(ROOT).as_posix()
            if tokens(path) > EXCEPTIONS.get(name, REFERENCE):
                over[name] = tokens(path)
        self.assertEqual(over, {}, 'split the file along its routes')

    def test_every_routed_reference_has_a_typical_task(self):
        # A reference with no typical task has no budget watching what its route loads: tests/skill_report.py budgets lists them.
        tracked = {f for files, _ in ROUTES.values() for f in files}
        self.assertEqual(sorted({p[:-3] for p in route_paths()} - tracked), [], 'add a typical task to ROUTES, with a comment')

    def test_typical_tasks_are_within_budget(self):
        over = {}
        for task, (files, limit) in ROUTES.items():
            total = tokens(ROOT / 'SKILL.md') + sum(tokens(ROOT / 'references' / f'{f}.md') for f in files)
            if total > limit:
                over[task] = (total, limit)
        self.assertEqual(over, {})


class Frontmatter(unittest.TestCase):
    def test_the_description_is_valid_yaml(self):
        # Its colon is invalid YAML unquoted, and an agent then shows the skill with no description: seen on a CRLF checkout, which Windows installs get.
        text = (ROOT / 'SKILL.md').read_text(encoding='utf-8')
        self.assertRegex(text, r"(?m)^description: '[^']+'$")


class Links(unittest.TestCase):
    def test_every_relative_link_and_anchor_resolves(self):
        broken = []
        for path in docs():
            for target in links(path):
                file, _, anchor = target.partition('#')
                resolved = (path.parent / file).resolve() if file else path
                name = path.relative_to(ROOT).as_posix()
                if not resolved.exists():
                    broken.append(f'{name}: {target}')
                elif anchor and resolved.suffix == '.md' and anchor not in anchors(resolved):
                    broken.append(f'{name}: {target} (no such heading)')
        self.assertEqual(broken, [])

    def test_paths_named_in_code_exist(self):
        broken = []
        for folder in ('scripts', 'tests'):
            for path in (ROOT / folder).rglob('*'):
                if path.suffix not in {'.py', '.luau', '.mjs', '.sh'} or '__pycache__' in path.parts or path.name == Path(__file__).name:
                    continue
                for named in re.findall(r'references/[\w/-]+\.md', path.read_text(encoding='utf-8', errors='replace')):
                    if not (ROOT / named).exists():
                        broken.append(f'{path.relative_to(ROOT).as_posix()}: {named}')
        self.assertEqual(broken, [])

    def test_codex_prompts_name_files_that_exist(self):
        source = (ROOT / 'scripts/codex/handoff.mjs').read_text(encoding='utf-8')
        for parts in re.findall(r"path\.join\(skillRoot, ((?:'[^']+'(?:, )?)+)\)", source):
            self.assertTrue(ROOT.joinpath(*re.findall(r"'([^']+)'", parts)).exists(), parts)

    def test_every_path_in_the_route_exists(self):
        missing = [p for p in route_paths() if not (ROOT / 'references' / p).exists()]
        self.assertEqual(missing, [])

    def test_every_reference_can_be_reached_from_the_route(self):
        seen = {(ROOT / 'references' / p).resolve() for p in route_paths()}
        queue = [*seen, ROOT / 'SKILL.md']
        while queue:
            path = queue.pop()
            for target in links(path):
                file = target.partition('#')[0]
                resolved = (path.parent / file).resolve() if file else path
                if resolved.suffix == '.md' and resolved.exists() and resolved not in seen and resolved.is_relative_to(ROOT / 'references'):
                    seen.add(resolved)
                    queue.append(resolved)
        orphans = [p.relative_to(ROOT).as_posix() for p in (ROOT / 'references').rglob('*.md') if p.resolve() not in seen]
        self.assertEqual(orphans, [])


if __name__ == '__main__':
    unittest.main()
