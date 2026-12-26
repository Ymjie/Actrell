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
        misplaced = self.reject({'role': {'name': '会计', 'duties': '核算'}, 'by': '乙'})
        self.assertEqual(misplaced['template']['role']['by'], '乙')
        self.assertNotIn('by', misplaced['template'])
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
        self.assertEqual(data['claimable'][0]['template']['work_id'], 'W21')
        self.assertEqual(data['active'][0]['work_id'], 'W21')
        self.assertEqual(data['truncated']['active']['total'], 21)
        self.assertEqual(data['truncated']['active']['ref'], 'works')
        coverage = next(g for g in data['gaps'] if g['code'] == 'gap.coverage')
        self.assertEqual(coverage['parameters'], {'kind': 'research', 'field': 'question', 'value': '余量'})
        self.assertIn('余量', coverage['message'])

    def test_compact_forms_match_contracts(self):
        item = self.item
        for key, form in item.context()['forms'].items():
            full = item.context(form['ref'])['detail']
            self.assertEqual(form['template'], full['template'])
            if key == 'role':
                self.assertEqual(form['authorized'], ['甲', '乙'])
                self.assertIn('string[]', form['optional']['participants'])
            if key == 'work':
                self.assertEqual(form['optional']['review'], 'boolean')
                self.assertEqual(form['optional']['submission'], 'object')
        fixed = self.runtime.activate('research-brief', {'topic': '核对'})
        work = fixed.context()['forms']['work']
        self.assertEqual(work['automatic'], fixed.context(work['ref'])['detail']['automatic'])
        self.assertIn('research', work['available_kinds'])
        item.submit(assign(item, 'draft'), {})
        item.propose({'obligation': {'name': '验算', 'by': '甲', 'reason': '确认'}})
        form = item.advance()['forms']['obligation']
        self.assertEqual(form['template'], item.context(form['ref'])['detail']['satisfy_templates']['验算'])
        self.assertEqual(form['assign']['obligation']['version'], 1)

    def test_large_authorization_and_members_expand_by_ref(self):
        members = [f'参与者第{i}号' for i in range(200)]
        folder = self.library / 'large'
        folder.mkdir()
        (folder / 'ARCHITECTURE.md').write_text('自主交付')
        item = start(self.runtime, 'large', {
            'goal': '协作', 'basis': ['自主交付'], 'rules': ['自主'], 'dynamic_roles': True,
            'permissions': {'role': members},
        })
        initial = item.context()
        self.assertEqual(list(initial['forms']), ['work'])
        ref, = initial['truncated']['forms']['refs']
        self.assertEqual(item.context(ref)['detail']['authorized'], members)
        item.propose({'role': {'name': '编辑', 'duties': '编写', 'participants': members, 'by': members[-1]}})
        item.propose({'kind': 'draft', 'objective': '初稿', 'role': '编辑'})
        item.propose({'kind': 'other', 'objective': '另项'})
        ready = item.advance()
        self.assertEqual([row['work_id'] for row in ready['claimable']], ['W2'])
        missing = ready['truncated']['claimable']
        self.assertEqual(missing['remaining'], 1)
        full = item.context(missing['ref'])['detail']['claimable']
        self.assertEqual(full[0]['participants'], members)

    def test_unknown_permission_recovery(self):
        definition = self.item.context('definition')['detail']
        definition['permissions']['work'] = True
        with self.assertRaises(InvalidRequest) as caught:
            self.runtime.compile('coop', definition=definition, version=self.runtime.architectures('coop')['version'])
        failure = caught.exception.feedback
        self.assertEqual(failure['code'], 'permission.unknown')
        self.assertIn('work_type', failure['message'])
        self.assertEqual(failure['violation']['parameters']['unknown'], ['work'])

    def test_invalidated_delivery_uses_current_revision(self):
        item = self.item
        first = item.submit(assign(item, 'draft'), {})
        self.assertEqual(first['outcome'], 'adopted')
        item.propose({'delivery': {'results': ['R1'], 'by': '甲', 'rationale': '初稿'}})
        item.submit(assign(item, 'additional'), {})
        state = item.advance()
        self.assertFalse(state['delivery']['valid'])
        form = state['forms']['delivery']
        self.assertEqual(form['template']['delivery']['version'], state['delivery']['version'])
        self.assertEqual(form['template'], item.context(form['ref'])['detail']['template'])

    def test_candidate_eligibility_and_limit(self):
        item = self.item
        item.propose({'role': {'by': '甲', 'name': '核验', 'duties': '检查', 'participants': ['甲', '乙']}})
        token = assign(item, 'draft', '甲', review=True, reviewer='核验')
        item.submit(token, {})
        for i in range(22):
            item.propose({'kind': 'draft', 'objective': str(i)})
        view = item.advance()
        first = view['claimable'][0]
        self.assertEqual(first['target'], 'R1')
        self.assertEqual(first['exclude'], ['甲'])
        self.assertEqual(first['participants'], ['乙'])
        self.assertEqual(len(view['claimable']), 5)
        meta = view['truncated']['claimable']
        self.assertEqual(meta['remaining'], 18)
        self.assertEqual(len(item.context(meta['ref'])['detail']['claimable']), 23)
        with self.assertRaises(InvalidRequest):
            item.claim(work_id='W2', by='甲')
        self.assertEqual(item.claim(**first['template'])['works'][0]['participant'], '乙')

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

    def test_memory_handoff_and_control(self):
        item = self.item
        note = item.memory(content='交接')['memory_id']
        first = assign(item, 'draft', '甲', submission={'count': {'type': 'integer'}})
        self.assertEqual(item.context()['resume']['claim'], first)
        view = item.context(memory_id=note)['resume']
        self.assertEqual(view['claim'], first)
        self.assertEqual(view['template'], {'count': '<integer>'})
        self.assertEqual(item.submit(first, control='block', reason='缺数据')['next'], 'resume')
        view = item.context(memory_id=note)['resume']
        self.assertEqual((view['reason'], view['control']), ('缺数据', 'resume'))
        self.assertEqual(item.submit(first, control='resume')['next'], 'submit')
        second = assign(item, 'second', '乙')
        multiple = item.context(memory_id=note)
        self.assertNotIn('resume', multiple)
        self.assertEqual([row['ref'] for row in multiple['resume_choices']], ['W1', 'W2'])
        self.assertEqual(item.submit(first, control='release')['next'], 'claim')
        self.assertEqual(item.context(memory_id=note)['resume']['claim'], second)

    def test_review_material_and_replay(self):
        item = self.item
        first = assign(item, 'draft', '甲', review=True)
        submitted = item.submit(first, {})
        self.assertEqual(submitted['outcome'], 'pending_review')
        candidate = item.advance()['claimable'][0]
        self.assertEqual(submitted['review_work_id'], candidate['work_id'])
        options = ExecutionOptions(request_id='review')
        ticket = item.claim(by='乙', options=options)
        self.assertEqual(ticket['material_results']['R1'], submitted['result'])
        decision = item.submit(ticket['works'][0]['claim'], {'approved': True, 'reason': '通过'})
        self.assertEqual((decision['outcome'], decision['target']), ('approved', 'R1'))
        form = item.advance()['forms']['delivery']
        self.assertEqual(decision['forms']['delivery'], form)
        self.assertEqual(decision['next'], 'propose')
        self.assertEqual(form['current_results'], ['R1'])
        self.assertEqual(form['reviews'], ['R2'])
        item.propose({'delivery': {'by': '乙', 'results': ['R1'], 'rationale': '通过'}})
        key = ExecutionOptions(request_id='seal')
        preview = item.advance(options=ExecutionOptions(check=True))
        self.assertTrue(preview['would_complete'])
        self.assertNotIn('delivered_results', preview)
        final = item.advance(options=key)
        self.assertEqual(final['delivered_results'], ticket['material_results'])
        self.assertEqual(item.advance(options=key)['delivered_results'], final['delivered_results'])
        self.assertEqual(item.claim(by='乙', options=options)['material_results'], ticket['material_results'])
        with self.runtime._storage.transaction(item.id) as tx:
            for request in ('review', 'seal'):
                self.assertNotIn('linked_results', tx.receipt(request)['result'])

    def test_submission_delivery_option_is_revision_bound(self):
        item = self.item
        first = assign(item, 'first')
        last = assign(item, 'last')
        self.assertNotIn('forms', item.submit(first, {}))
        key = ExecutionOptions(request_id='adopt')
        adopted = item.submit(last, {}, options=key)
        form = adopted['forms']['delivery']
        self.assertEqual(form['current_results'], ['R2', 'R1'])
        self.assertEqual(form['authorized'], ['甲', '乙'])
        item.propose({'delivery': {'by': '乙', 'results': ['R1'], 'rationale': '完成'}})
        self.assertTrue(item.advance()['completed'])
        replay = item.submit(last, {}, options=key)
        self.assertEqual(replay['forms'], adopted['forms'])
        self.assertTrue(replay['reused'])

    def test_large_materials_and_partial_delivery(self):
        item = self.item
        huge = {name: '一\n"🎨' * 164 for name in 'abcd'}
        fields = {name: {'type': 'string'} for name in huge}
        sources = {key: value[:500] for key, value in huge.items()}
        note = item.memory(content='材料')['memory_id']
        token = assign(item, 'draft', '甲', inputs=sources, review=True,
                       submission=fields)
        view = item.context(memory_id=note)
        self.assertEqual(view['truncated']['resume']['ref'], 'W1')
        self.assertEqual(item.context('W1')['detail']['inputs'], sources)
        request = ExecutionOptions(request_id='huge')
        receipt = item.submit(token, huge, options=request)
        self.assertNotIn('values', receipt['result'])
        self.assertEqual(receipt['truncated']['result']['ref'], 'R1')
        self.assertEqual(receipt['result_refs']['R1']['version'], 1)
        item.advance()
        ticket = item.claim(by='乙')
        self.assertEqual(ticket['result_refs'], receipt['result_refs'])
        self.assertEqual(ticket['truncated']['material_results']['refs'], ['R1'])
        self.assertEqual(item.context('R1')['detail']['values'], huge)
        decision = item.submit(ticket['works'][0]['claim'], {'approved': False, 'reason': '重写'})
        self.assertEqual(decision['outcome'], 'rejected')
        large = item.submit(assign(item, 'large', submission=fields), huge)
        item.submit(assign(item, 'small'), {})
        item.propose({'delivery': {'by': '乙', 'results': ['R3', 'R4'], 'rationale': '齐全'}})
        final = item.advance()
        self.assertEqual(final['result_refs'], large['result_refs'])
        replay = item.submit(token, huge, options=request)
        self.assertEqual(replay['result_refs'], receipt['result_refs'])
        self.assertEqual(replay['revision'], receipt['revision'])
        self.assertEqual(final['truncated']['delivered_results']['refs'], ['R3'])
        self.assertEqual(list(final['delivered_results']), ['R4'])
        self.assertEqual(item.context('R3')['detail']['values'], huge)

    def test_exact_submission_budget_and_memory_confirmation(self):
        from actrell.interaction import budget
        from actrell.interaction.presenter import Presenter

        raw = {'result': {'version': 1, 'result_id': 'R1', 'values': {'text': ''}}}
        raw['result']['values']['text'] = '🌼' * (budget.SUBMISSION - budget.size(raw['result']))
        self.assertEqual(Presenter().render('submit', raw)['result'], raw['result'])
        raw['result']['values']['text'] += '汉'
        self.assertEqual(Presenter().render('submit', raw)['result_refs']['R1']['characters'], 2501)
        note = self.item.memory(content='交接')
        self.assertNotIn('content', note)
        self.assertEqual(self.item.memory(note['memory_id'])['content'], '交接')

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
