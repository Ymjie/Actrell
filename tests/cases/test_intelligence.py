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
            focus = view['actions']['left']
            self.assertTrue(focus['independent'])
            detail = runtime.read(key, 'action/left')
            self.assertEqual(len(detail['actions']['left']['context']['material']), 1500)
            args = {'reason': '复核'}
            observed = view['view_id']
            runtime.act(key, 'left', args, view_id=observed, check=True)
            self.assertEqual(runtime.read(key), {k: v for k, v in view.items() if k != 'accepted'})
            runtime.act(key, 'left', args, view_id=observed, request_id='once')
            self.assertTrue(runtime.act(key, 'left', args, view_id=observed, request_id='once')['reused'])
            stale = call_tool('actrell_act', {'instance_id': key, 'action': 'left', 'values': args, 'view_id': observed}, project=root)
            self.assertEqual(stale['code'], 'intelligence.stale')
            self.assertNotIn('template', stale)
            self.assertEqual(Runtime(root).act(key, 'right', args, view_id=observed)['revision'], 3)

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
        after = self.runtime.act(view['instance_id'], 'verify', view_id=view['view_id'])
        self.assertEqual(list(after['actions']), ['finish'])
        self.assertEqual(after['view_id'], self.runtime.read(view['instance_id'])['view_id'])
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
        self.assertEqual(view['actions']['right']['context_ref'], 'action/right')
        detail = self.runtime.read(view['instance_id'], 'action/right')
        self.assertTrue(detail['actions']['right']['independent'])
        self.assertNotIn('_basis', str(detail))
        self.assertNotEqual(detail['view_id'], view['view_id'])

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
        args = {'name': 'review', 'inputs': {}, 'trial': True, 'version': version, 'definition': {'goal': '评估'}}
        current = first.call('actrell_start', args)
        key = current['instance_id']
        other = first.call('actrell_start', args)['instance_id']
        second.call('actrell_read', {'instance_id': key})
        request = {'instance_id': key, 'action': 'left', 'values': {'reason': '确认'}}
        self.assertEqual(first.call('actrell_act', request)['code'], 'intelligence.stale')
        request['view_id'] = current['view_id']
        changed = first.call('actrell_act', request)
        self.assertEqual(changed['mode'], 'delta')
        self.assertNotIn('right', changed['actions'])
        self.assertEqual(second.call('actrell_act', request)['code'], 'intelligence.stale')
        self.assertTrue(second.call('actrell_act', dict(request, action='right'))['accepted'])
        separate = second.call('actrell_read', {'instance_id': other})
        params = dict(request, instance_id=other, view_id=separate['view_id'])
        self.assertTrue(first.call('actrell_act', params)['accepted'])
        with self.assertRaises(InvalidRequest):
            self.runtime.act(other, 'left', request['values'], view_id=current['view_id'])

    def test_view_cache_expiry_and_full_override(self):
        folder = self.runtime.root
        view = self.runtime.start(inputs={'task': '核实'})
        key = view['instance_id']
        params = {'假设': {'内容': '外部因素'}}
        first = self.runtime.act(key, '提交进展', params, view_id=view['view_id'], request_id='first')
        self.assertNotIn('actions', first)
        full = self.runtime.act(key, '提交进展', params, view_id=first['view_id'], full=True)
        self.assertIn('rules', full)
        self.assertEqual(set(full['actions']), {'finish', '提交进展', '调整方向'})
        self.assertNotIn('_basis', str(full))
        from actrell.runtime.views import remember
        instance = Runtime(folder).open(key)
        for i in range(64):
            remember(instance.directory, str(i), {'revision': i})
        self.assertTrue(self.runtime.act(key, '提交进展', params, view_id=view['view_id'], request_id='first')['reused'])
        with self.assertRaises(InvalidRequest) as expired:
            self.runtime.act(key, '提交进展', params, view_id=view['view_id'])
        self.assertEqual(expired.exception.code, 'intelligence.stale')
        self.assertEqual(instance.read()['revision'], 3)

    def test_expired_view_only_blocks_judgment(self):
        version = self.runtime.architectures('review')['version']
        actions = {f'op-{i}': {'to': 'open'} for i in range(64)}
        definition = {'goal': '核对', 'flow': {'initial': 'open', 'states': {'open': {'actions': actions}}},
                      'intelligence': {'op-0': {'purpose': '确认'}}}
        for backend in ('file', 'sqlite'):
            r = Runtime(self.home / backend, config={'storage': {'backend': backend}})
            first = r.start('review', {}, trial=True, version=version, definition=definition)
            key = first['instance_id']
            for action in actions:
                r.read(key, 'action/' + action)
            with self.assertRaises(InvalidRequest) as error:
                r.act(key, 'op-0', view_id=first['view_id'])
            self.assertEqual(error.exception.code, 'intelligence.stale')
            for name, values in [('record', {'name': 'a', 'value': 1}), ('op-1', {})]:
                receipt = r.act(key, name, values, view_id=first['view_id'])
                self.assertNotIn('mode', receipt)
                self.assertEqual(receipt['goal'], '核对')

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
            view = r.start('review', {}, trial=True, version=version, definition={'goal': '投影'})
            key = view['instance_id']
            for position in range(1, 7):
                view = r.act(key, 'next', view_id=view['view_id'])
                clean = r.read(key)
                self.assertEqual(view['view_id'], clean['view_id'])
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

    def test_sealing_requires_current_view_containing_finish(self):
        for backend in ('file', 'sqlite'):
            r = Runtime(self.home / backend, config={'storage': {'backend': backend}})
            view = r.start(inputs={'task': '叫号'})
            key = view['instance_id']
            for label in ('A', 'B'):
                old = view['view_id']
                view = r.act(key, '提交进展', {'发现': [{'内容': label, '来源': '叫号牌'}],
                             '判断': {'结论': label, '依据': '叫号牌明示'}}, view_id=old)
            for observed in (None, old, r.read(key, 'action/提交进展')['view_id']):
                with self.assertRaises(InvalidRequest) as error:
                    r.act(key, 'finish', {'result': 'A'}, view_id=observed)
                self.assertEqual(error.exception.code, 'intelligence.stale')
            done = r.act(key, 'finish', {'result': 'B'}, view_id=view['view_id'], request_id='once')
            self.assertTrue(done['completed'])
            self.assertTrue(r.act(key, 'finish', {'result': 'B'}, request_id='once')['reused'])
