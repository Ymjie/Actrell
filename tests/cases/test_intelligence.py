"""Intelligent actions use regular forms, transactions and material-local versions."""

from actrell import DeclarationError, InvalidRequest, Runtime
from actrell.tools import call_tool

from . import IsolatedHome


PROGRAM = '''
def initialize(ctx):
    ctx.state.update(left=1, right=1)


def observe(ctx):
    actions = {}
    judgments = {}
    for name, version in ctx.state.items():
        actions[name] = {"reason": {"type": "string"}}
        judgments[name] = {"purpose": "评估" + name, "independent": True,
                           "context": {"version": version, "material": "X" * 1500}}
    return {"actions": actions, "intelligence": judgments}


def act(ctx):
    assert set(ctx.values) == {"reason"}
    ctx.state[ctx.action] += 1
    return {"reason": ctx.values["reason"]}
'''


class Intelligence(IsolatedHome):
    def setUp(self):
        super().setUp()
        self.path = self.library / 'review'
        self.path.mkdir(parents=True)
        (self.path / 'ARCHITECTURE.md').write_text('评估分支', encoding='utf-8')
        self.runtime = Runtime(self.home / 'project')

    def test_dynamic_local_basis_and_replay(self):
        (self.path / 'architecture.py').write_text(PROGRAM, encoding='utf-8')
        version = self.runtime.architectures('review')['version']
        self.runtime.trust('review', version=version)
        for backend in ('file', 'sqlite'):
            root = self.home / backend
            runtime = Runtime(root, config={'storage': {'backend': backend}})
            view = runtime.start('review', {}, trial=True, definition={'goal': '评估'}, version=version)
            key = view['instance_id']
            focus = view['focus']['left']
            self.assertTrue(focus['independent'])
            detail = runtime.read(key, focus['ref'])
            self.assertEqual(len(detail['focus']['left']['context']['material']), 1500)
            args = {name: dict(values, reason='复核') for name, values in view['actions'].items()}
            runtime.act(key, 'left', args['left'], check=True)
            self.assertEqual(runtime.read(key), {k: v for k, v in view.items() if k != 'accepted'})
            runtime.act(key, 'left', args['left'], request_id='once')
            self.assertTrue(runtime.act(key, 'left', args['left'], request_id='once')['reused'])
            stale = call_tool('actrell_act', {'instance_id': key, 'action': 'left', 'values': args['left']}, project=root)
            self.assertEqual(stale['code'], 'intelligence.stale')
            self.assertNotIn('template', stale)
            self.assertEqual(Runtime(root).act(key, 'right', args['right'])['revision'], 3)

    def test_declared_judgment_follows_flow(self):
        version = self.runtime.architectures('review')['version']
        definition = {'goal': '核对', 'records': False, 'flow': {
            'initial': 'open', 'states': {'open': {'actions': {'verify': {'to': 'done'}}},
                                          'done': {'can_finish': True}}},
            'intelligence': {'verify': {'purpose': '核实依据'}, 'finish': {'purpose': '归纳'}}}
        key = self.runtime.compile('review', definition=definition, version=version)['definition_id']
        view = self.runtime.start('review', {}, definition_id=key, trial=True)
        before = self.runtime.definitions('review', behavior=key)
        self.assertEqual(before['untested_intelligence'], ['finish', 'verify'])
        self.assertEqual(list(view['focus']), ['verify'])
        after = self.runtime.act(view['instance_id'], 'verify', view['actions']['verify'])
        self.assertEqual(list(after['focus']), ['finish'])
        report = self.runtime.definitions('review', behavior=key)
        self.assertEqual(report['untested_intelligence'], ['finish'])
        self.assertEqual(report['trials'][0]['performed'], ['verify'])
        self.assertEqual(self.runtime.read(view['instance_id'], 'events')['detail']['items']['2']['values'], {})
        for item in ({'verify': {}}, {'other': {'purpose': '核对'}}, {'verify': {'purpose': ' '}}):
            with self.assertRaises(InvalidRequest):
                self.runtime.compile('review', version=version, definition=dict(definition, intelligence=item), check=True)

    def test_compact_forms_keep_their_judgment_requirements(self):
        program = PROGRAM.replace('"X" * 1500', '"X" * 1300')
        (self.path / 'architecture.py').write_text(program, encoding='utf-8')
        version = self.runtime.architectures('review')['version']
        self.runtime.trust('review', version=version)
        view = self.runtime.start('review', {}, version=version, definition={'goal': '评估'}, trial=True)
        self.assertNotIn('right', view['actions'])
        self.assertIn('action/right', view['more'])
        detail = self.runtime.read(view['instance_id'], 'action/right')
        self.assertTrue(detail['focus']['right']['independent'])
        self.assertIn('_basis', detail['actions']['right'])

    def test_unavailable_dynamic_action(self):
        (self.path / 'architecture.py').write_text(PROGRAM.replace('judgments[name]', 'judgments["unknown"]'))
        version = self.runtime.architectures('review')['version']
        self.runtime.trust('review', version=version)
        with self.assertRaises(DeclarationError):
            self.runtime.start('review', {}, trial=True, definition={'goal': '评估'}, version=version)

    def test_large_menu_keeps_decisions_and_exposes_other_forms_by_reference(self):
        version = self.runtime.architectures('review')['version']
        actions = {name: {'to': 'work'} for name in [*(f'option-{i}' for i in range(120)), 'decide']}
        definition = {'goal': '评估', 'records': False, 'flow': {
            'initial': 'work', 'states': {'work': {'actions': actions}}},
            'intelligence': {'decide': {'purpose': '评估可行性'}}}
        view = self.runtime.start('review', {}, version=version, definition=definition, trial=True)
        self.assertEqual(view['focus']['decide']['ref'], 'action/decide')
        self.assertIn('decide', view['focus'])
        self.assertTrue(view['more'])
        names = set(view['actions'])
        for ref in view['more']:
            detail = self.runtime.read(view['instance_id'], ref)
            names.update(detail['actions'])
        self.assertEqual(names, set(actions))
