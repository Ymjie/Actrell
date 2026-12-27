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
            candidate = runtime.compile('review', version=version, definition={'goal': '评估'})
            view = runtime.start('review', {}, trial=True, definition_id=candidate['definition_id'])
            key = view['instance_id']
            focus = view['actions']['left']
            self.assertTrue(focus['independent'])
            detail = runtime.read(key, 'action/left')
            self.assertEqual(len(detail['actions']['left']['context']['material']), 1500)
            args = {'reason': '复核'}
            observed = view['view_id']
            concurrent = runtime.read(key)["view_id"]
            runtime.act(observed, 'left', args, check=True)
            self.assertEqual(runtime.read(key)['actions'], view['actions'])
            runtime.act(observed, 'left', args)
            self.assertTrue(runtime.act(observed, 'left', args)['reused'])
            stale = call_tool('actrell_act', {'action': 'left', 'values': args, 'view_id': concurrent}, project=root)
            self.assertEqual(stale['code'], 'intelligence.stale')
            self.assertEqual(stale['latest']['revision'], 2)
            self.assertEqual(stale['changes']['recent']['2']['action'], 'left')
            self.assertNotEqual(stale['latest']['view_id'], runtime.read(key)['view_id'])
            self.assertNotIn('template', stale)
            self.assertEqual(Runtime(root).act(concurrent, 'right', args)['revision'], 3)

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
        self.assertEqual(list(view['actions']), ['verify'])
        self.assertEqual(view['actions']['verify']['purpose'], '核实依据')
        after = self.runtime.act(view['view_id'], 'verify')
        self.assertEqual(list(after['actions']), ['finish'])
        self.assertEqual(after['actions']['finish']['purpose'], '归纳')
        self.assertNotEqual(after['view_id'], self.runtime.read(view['instance_id'])['view_id'])
        report = self.runtime.definitions('review', behavior=key)
        self.assertEqual(report['untested_intelligence'], ['finish'])
        self.assertEqual(report['trials'][0]['performed'], ['verify'])
        self.assertEqual(self.runtime.read(view['instance_id'], 'events')['detail']['items']['2']['values'], {})
        for item in ({'verify': {}}, {'other': {'purpose': '核对'}}, {'verify': {'purpose': ' '}}):
            with self.assertRaises(InvalidRequest):
                self.runtime.compile('review', version=version, definition=dict(definition, intelligence=item), check=True)

    def test_observer_adds_current_material_to_declared_question(self):
        (self.path / 'architecture.py').write_text('''
def observe(ctx):
    return {"actions": {"verify": {}}, "intelligence": {
        "verify": {"context": ctx.records.get("稿件")},
        "finish": {"purpose": "可以定稿吗？"},
    }}

def act(ctx):
    return {}
''', encoding='utf-8')
        version = self.runtime.architectures('review')['version']
        self.runtime.trust('review', version=version)
        question = {'purpose': '稿件有出处吗？', 'guidance': ['核对原文']}
        definition = {'goal': '审稿', 'intelligence': {
            'verify': question, 'finish': {'purpose': '可以交付吗？', 'independent': True}}}
        key = self.runtime.compile('review', version=version, definition=definition)['definition_id']
        view = self.runtime.start('review', {}, definition_id=key, trial=True)
        self.assertTrue(view['actions']['finish']['independent'])
        self.assertEqual(view['actions']['finish']['purpose'], '可以定稿吗？')
        instance = view['instance_id']
        updated = self.runtime.act(self.runtime.read(instance)["view_id"], 'record', {'name': '稿件', 'value': '第二稿'})
        material = {'version': 1, 'value': '第二稿'}
        self.assertEqual(updated['actions']['verify'], {**question, 'context': material})
        with self.assertRaises(InvalidRequest) as stale:
            self.runtime.act(view['view_id'], 'verify')
        self.assertEqual(stale.exception.code, 'intelligence.stale')
        self.assertTrue(self.runtime.act(updated['view_id'], 'verify')['accepted'])
        with self.assertRaisesRegex(DeclarationError, 'intelligence.verify.purpose'):
            other = self.runtime.compile('review', version=version, definition={'goal': '审稿'})
            self.runtime.start('review', {}, definition_id=other['definition_id'], trial=True)

    def test_compact_forms_keep_their_judgment_requirements(self):
        program = PROGRAM.replace('"X" * 1500', '"X" * 1300')
        (self.path / 'architecture.py').write_text(program, encoding='utf-8')
        version = self.runtime.architectures('review')['version']
        self.runtime.trust('review', version=version)
        candidate = self.runtime.compile('review', version=version, definition={'goal': '评估'})
        view = self.runtime.start('review', {}, trial=True, definition_id=candidate['definition_id'])
        self.assertEqual(view['actions']['right']['context_ref'], 'action/right')
        detail = self.runtime.read(view['instance_id'], 'action/right')
        self.assertTrue(detail['actions']['right']['independent'])
        self.assertNotEqual(detail['view_id'], view['view_id'])

    def test_unavailable_dynamic_action(self):
        (self.path / 'architecture.py').write_text(PROGRAM.replace('judgments[name]', 'judgments["unknown"]'))
        version = self.runtime.architectures('review')['version']
        self.runtime.trust('review', version=version)
        with self.assertRaises(DeclarationError):
            candidate = self.runtime.compile('review', version=version, definition={'goal': '评估'})
            self.runtime.start('review', {}, trial=True, definition_id=candidate['definition_id'])

    def test_large_menu_keeps_decisions_and_exposes_other_forms_by_reference(self):
        version = self.runtime.architectures('review')['version']
        actions = {name: {'to': 'work', 'fields': {'text': {'type': 'string'}}}
                   for name in [*(f'option-{i}' for i in range(120)), 'decide']}
        definition = {'goal': '评估', 'records': False, 'flow': {
            'initial': 'work', 'states': {'work': {'actions': actions}}},
            'intelligence': {'decide': {'purpose': '评估可行性'}}}
        candidate = self.runtime.compile('review', version=version, definition=definition)
        view = self.runtime.start('review', {}, trial=True, definition_id=candidate['definition_id'])
        self.assertEqual(set(view['actions']), set(actions))
        refs = [card['ref'] for card in view['actions'].values() if 'ref' in card]
        self.assertTrue(refs)
        detail = self.runtime.read(view['instance_id'], refs[-1])
        self.assertIn('fields', next(iter(detail['actions'].values())))

    def test_connection_views_are_local_to_each_instance_and_reader(self):
        from actrell.tools.mcp_server import Connection

        (self.path / 'architecture.py').write_text(PROGRAM)
        version = self.runtime.architectures('review')['version']
        self.runtime.trust('review', version=version)
        first, second = Connection(self.runtime.root), Connection(self.runtime.root)
        candidate = self.runtime.compile('review', version=version, definition={'goal': '评估'})
        args = {'name': 'review', 'inputs': {}, 'trial': True, 'definition_id': candidate['definition_id']}
        current = first.call('actrell_start', args)
        key = current['instance_id']
        other = first.call('actrell_start', args)['instance_id']
        concurrent = second.call('actrell_read', {'instance_id': key})
        request = {'action': 'left', 'values': {'reason': '确认'}}
        self.assertEqual(first.call('actrell_act', request)['code'], 'field.required')
        request['view_id'] = current['view_id']
        changed = first.call('actrell_act', request)
        self.assertEqual(changed['mode'], 'delta')
        self.assertEqual(changed['actions']['right'], current['actions']['right'])
        request['view_id'] = concurrent['view_id']
        self.assertEqual(second.call('actrell_act', request)['code'], 'intelligence.stale')
        self.assertTrue(second.call('actrell_act', dict(request, action='right'))['accepted'])
        separate = second.call('actrell_read', {'instance_id': other})
        params = dict(request, view_id=separate['view_id'])
        self.assertTrue(first.call('actrell_act', params)['accepted'])
        with self.assertRaises(InvalidRequest):
            Runtime(self.home / 'elsewhere').act(current['view_id'], 'left', request['values'])

    def test_expired_view_requires_new_menu(self):
        version = self.runtime.architectures('review')['version']
        actions = {f'op-{i}': {'to': 'open'} for i in range(64)}
        definition = {'goal': '核对', 'flow': {'initial': 'open', 'states': {'open': {'actions': actions}}},
                      'intelligence': {'op-0': {'purpose': '确认'}}}
        for backend in ('file', 'sqlite'):
            r = Runtime(self.home / backend, config={'storage': {'backend': backend}})
            candidate = r.compile('review', version=version, definition=definition)
            first = r.start('review', {}, trial=True, definition_id=candidate['definition_id'])
            key = first['instance_id']
            for action in actions:
                r.read(key, 'action/' + action)
            with self.assertRaises(InvalidRequest) as error:
                r.act(first['view_id'], 'op-0')
            self.assertEqual(error.exception.code, 'view.expired')
            latest = error.exception.violation['parameters']['latest']
            for name, values in [('record', {'name': 'a', 'value': 1}), ('op-1', {})]:
                with self.assertRaises(InvalidRequest):
                    r.act(first['view_id'], name, values)
                latest = r.act(latest['view_id'], name, values)
                self.assertTrue(latest['accepted'])

    def test_reference_projection_switches_and_dynamic_removal(self):
        program = """
def observe(ctx):
    position = ctx.state.get('position', 0)
    data = [{'pending': 1}, {'long': '一'*2500}, {'ref': 'business'}, {},
            {'long': '二'*2500}, {'long': '三'*2500}, {}]
    actions = {'next': {}}
    questions = {}
    if not position:
        actions['old'] = {}
        questions['old'] = {'purpose': '旧问题'}
    return dict(data[position], actions=actions, intelligence=questions)

def act(ctx):
    ctx.state['position'] = ctx.state.get('position', 0) + 1
"""
        (self.path / 'architecture.py').write_text(program)
        version = self.runtime.architectures('review')['version']
        self.runtime.trust('review', version=version)
        for backend in ('file', 'sqlite'):
            r = Runtime(self.home / backend, config={'storage': {'backend': backend}})
            candidate = r.compile('review', version=version, definition={'goal': '投影'})
            view = r.start('review', {}, trial=True, definition_id=candidate['definition_id'])
            key = view['instance_id']
            for position in range(1, 7):
                view = r.act(view['view_id'], 'next')
                clean = r.read(key)
                self.assertNotEqual(view['view_id'], clean['view_id'])
                if position in (1, 2, 4, 6):
                    self.assertNotIn('mode', view)
                    self.assertNotIn('removed_observation', view)
                    self.assertEqual(view['goal'], '投影')
                    self.assertEqual(view.get('observation'), clean.get('observation'))
                if position == 3:
                    self.assertEqual(view['removed_observation'], ['ref'])
                if position == 5:
                    self.assertEqual(view['observation_ref'], 'observation')
                    self.assertEqual(r.read(key, 'observation')['detail']['long'], '三'*2500)
