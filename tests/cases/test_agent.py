import json

from actrell import ExecutionOptions, InvalidRequest, InvalidState, Runtime
from . import IsolatedHome
from .test_protocol import assign, start


class AgentReceipts(IsolatedHome):
    def setUp(self):
        super().setUp()
        self.root = self.home / 'project'
        folder = self.library / 'coop'
        folder.mkdir(parents=True)
        (folder / 'ARCHITECTURE.md').write_text('自主交付')
        self.runtime = Runtime(self.root)
        self.item = start(self.runtime, 'coop', {
            'goal': '交付', 'basis': ['自主交付'], 'rules': ['自主'], 'dynamic_roles': True,
            'permissions': {name: ['甲', '乙'] for name in ('role', 'delivery', 'obligation')},
        })

    def reject(self, proposal):
        with self.assertRaises(InvalidRequest) as caught:
            self.item.propose(proposal)
        failure = caught.exception.feedback
        self.assertNotIn('interaction_error', failure)
        return failure

    def test_repair_keeps_actor_and_fields(self):
        missing = self.reject({'role': {'name': '会计', 'duties': '核算'}})
        self.assertEqual(missing['authorized'], ['甲', '乙'])
        self.assertEqual(missing['template']['role']['by'], '<授权人>')
        repair = self.reject({'role': {'by': '乙', 'duties': '核算'}})['template']
        self.assertEqual(repair['role']['by'], '乙')
        self.assertEqual(repair['role']['duties'], '核算')
        repair['role']['name'] = '会计'
        self.item.propose(repair)
        change = self.reject({'role': {'name': '会计', 'duties': '复算'}})
        self.assertIn('contracts/propose/role', change['inspect'])
        self.assertEqual(change['template']['role']['version'], 1)
        change['template']['role']['by'] = '乙'
        self.item.propose(change['template'])

    def test_nested_repair_keeps_valid_values(self):
        fields = {'rows': {'type': 'array', 'items': {'type': 'object', 'fields': {
            'name': {'type': 'string'}, 'counts': {'type': 'array', 'items': {'type': 'integer'}}}}}}
        claim = assign(self.item, 'draft', submission=fields)
        values = {'rows': [{'name': '甲', 'counts': [3, 4]}, {'name': '乙', 'counts': [5, '6']}]}
        with self.assertRaises(InvalidRequest) as caught:
            self.item.submit(claim, values)
        repair = caught.exception.feedback['template']
        self.assertEqual(repair['rows'][0], values['rows'][0])
        self.assertEqual(repair['rows'][1], {'name': '乙', 'counts': [5, '<integer>']})
        repair['rows'][1]['counts'][1] = 6
        self.item.submit(claim, repair)

    def test_judgment_and_delivery_repair(self):
        self.item.submit(assign(self.item, 'draft'), {})
        self.item.propose({'obligation': {'name': '审阅', 'by': '乙', 'reason': '检查'}})
        data = {'name': '审阅', 'by': '乙', 'reason': '符合', 'results': ['R1'],
                'action': 'satisfy', 'version': 1, 'judgment': {'approved': True}}
        repair = self.reject({'obligation': data})['template']
        del data['judgment']
        self.assertEqual(repair['obligation'], data)
        self.item.propose(repair)
        delivery = {'results': ['R1'], 'by': '乙', 'rationale': '齐全'}
        self.item.propose({'delivery': delivery})
        repair = self.reject({'delivery': delivery})['template']
        self.assertEqual(repair, {'delivery': dict(delivery, version=1)})
        self.item.propose(repair)

    def test_inspect_matches_failure(self):
        with self.assertRaises(InvalidRequest) as caught:
            self.runtime.activate('research-brief', {}, check=True)
        self.assertEqual(caught.exception.feedback['template'], {'topic': '<string>'})
        self.assertEqual(caught.exception.feedback['inspect'], 'architectures research-brief')
        with self.assertRaises(InvalidRequest) as caught:
            self.runtime.definitions('coop', ref='missing')
        self.assertEqual(caught.exception.feedback['inspect'], 'definitions coop')

    def test_actionable_work_and_structured_gaps(self):
        runtime = Runtime(self.root)
        item = runtime.activate('research-brief', {'topic': '库存', 'questions': ['余量']})
        for i in range(21):
            item.propose({'kind': 'research', 'objective': str(i),
                          'depends_on': ['W1'] if 0 < i < 20 else []})
        item.advance()
        item.claim(work_id='W1')
        data = item.context()
        self.assertEqual(data['ready'], ['W21'])
        self.assertEqual(data['active'][0]['work_id'], 'W21')
        self.assertEqual(data['truncated']['active']['total'], 21)
        self.assertEqual(data['truncated']['active']['ref'], 'works')
        coverage = next(g for g in data['gaps'] if g['code'] == 'gap.coverage')
        self.assertEqual(coverage['parameters'], {'kind': 'research', 'field': 'question', 'value': '余量'})
        self.assertIn('余量', coverage['message'])

    def test_original_and_basis_recovery(self):
        original = self.runtime.architectures('coop', ref='original')
        self.assertEqual(original['original'], '自主交付')
        with self.assertRaises(InvalidRequest) as caught:
            self.runtime.compile('coop', version=original['version'],
                                 definition={'goal': '任务', 'basis': ['误抄'], 'rules': ['规则']})
        self.assertEqual(caught.exception.feedback['inspect'], 'architectures coop --ref original')

    def test_repair_uses_effective_obligation_fields(self):
        self.item.submit(assign(self.item, 'draft'), {})
        self.item.propose({'obligation': {'name': '审阅', 'by': '乙', 'reason': '核算',
                                          'submission': {'n': {'type': 'integer'}, 'ok': {'type': 'boolean'}}}})
        data = {'name': '审阅', 'by': '乙', 'version': 1, 'reason': '符合', 'results': ['R1'],
                'action': 'satisfy', 'judgment': {'n': 3, 'ok': 'yes'}}
        repair = self.reject({'obligation': data})['template']
        self.assertEqual(repair['obligation']['judgment'], {'n': 3, 'ok': '<boolean>'})
        repair['obligation']['judgment']['ok'] = True
        self.item.propose(repair)

    def test_long_gap_list_is_expandable(self):
        questions = [str(i) for i in range(25)]
        item = self.runtime.activate('research-brief', {'topic': '库存', 'questions': questions})
        data = item.advance()
        meta = data['truncated']['gaps']
        full = item.context(meta['ref'])['detail']
        self.assertEqual(len(full), meta['total'])
        self.assertEqual(full[:meta['shown']], data['gaps'])
        self.assertEqual(full[-1]['code'], 'gap.final')

    def test_sealed_replay_precedes_read_only_diagnostic(self):
        item = self.item
        item.submit(assign(item, 'draft'), {})
        item.propose({'delivery': {'by': '乙', 'results': ['R1'], 'rationale': '完成'}})
        saved = ExecutionOptions(request_id='memo')
        item.memory(content='完成', options=saved)
        final = item.advance()
        self.assertIn('只读', final['guidance'][0])
        self.assertTrue(item.memory(content='完成', options=saved)['reused'])
        with self.assertRaises(InvalidState) as caught:
            item.memory(content='更新', options=ExecutionOptions(expected_revision=1))
        self.assertEqual(caught.exception.feedback['code'], 'instance.sealed')
        with self.assertRaises(InvalidRequest) as caught:
            item.context('recent')
        self.assertIn('--ref results', caught.exception.feedback['inspect'])

    def test_cancel_correction(self):
        self.item.propose({'kind': 'draft', 'objective': '审阅'})
        repair = self.reject({'cancel': {'work': 'W1'}})['template']
        self.assertEqual(repair['cancel']['work'], 'W1')
        repair['cancel']['reason'] = '更新任务'
        self.item.propose(repair)

    def test_fixed_sequence_size(self):
        self.assertLessEqual(measure(self.root), 24437 * 0.70)  # b55aa74, compact JSON


def measure(root):
    runtime = Runtime(root)
    name = 'research-brief'
    inputs = {'topic': '库存', 'questions': ['余量']}
    rows = [runtime.architectures(name), runtime.activate(name, inputs, check=True)]
    item = runtime.activate(name, inputs)
    rows.extend([item.context(), item.advance(), item.context('contracts/propose/work'),
                 item.propose({'kind': 'research', 'objective': '余量'}), item.advance()])
    ticket = item.claim()
    rows.append(ticket)
    rows.append(item.submit(ticket['works'][0]['claim'], {
        'question': '余量', 'answer': '3', 'evidence': [{'source': '账本', 'content': '3'}]}))
    rows.append(item.advance())
    return sum(len(json.dumps(row, ensure_ascii=False, separators=(',', ':'))) for row in rows)
