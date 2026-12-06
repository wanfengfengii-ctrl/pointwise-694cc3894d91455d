from copy import deepcopy

from collection.service import initialize_workshop
from tests.support import BLUE, OCHRE, WorkshopCase


class PreparationTests(WorkshopCase):
    def test_reinitialize_after_trial(self):
        revision = self.call('/proof', self.proof_body('user-r2'))['revision']
        plan = self.plan('user-a', 'A', [[OCHRE], [BLUE]], revision=revision['id'])
        baseline = self.counts()
        initialize_workshop(self.database)
        self.restart_site()
        self.assertEqual(self.call('/revision', key='user-r2'), revision)
        self.assertEqual(self.call('/trial-plan', key='user-a'), plan)
        self.assertEqual(self.counts(), baseline)

    def test_reinitialize_preserves_lesson(self):
        first = self.call('/lesson', key='morning')
        later = self.call('/proof', self.proof_body('next-edition'))['revision']
        initialize_workshop(self.database)
        self.assertEqual(self.call('/lesson', key='morning'), later)
        self.assertEqual(self.call('/revision', key=first['id']), first)

    def test_reinitialize_preserves_trials(self):
        declared = self.plan('my-plan', 'A', [[OCHRE, BLUE, BLUE], [BLUE, OCHRE]])
        self.assertEqual(declared['options'], [[BLUE, OCHRE]])
        ticket = self.issue('my-ticket', ('my-plan', 'candidate-b'))
        actual = self.actual(ticket, 'A', [OCHRE, BLUE, OCHRE])
        initialize_workshop(self.database)
        self.restart_site()
        self.assertEqual(self.call('/trial-plan', key='my-plan'), declared)
        self.assertEqual(self.call('/trial-result', key=actual['id']), actual)
        self.assertEqual(self.actual(ticket, 'A', [BLUE, OCHRE]), actual)
        self.plan('my-plan', 'A', [[BLUE]], status=409, error='plan_conflict')
        self.assertEqual(self.call('/trial-plan', key='my-plan'), declared)

    def test_invalid_trial_plan(self):
        before = self.counts()
        for options, error in (([], 'invalid_options'), ([[]], 'invalid_colors'),
                               ([['未登记色']], 'unknown_color')):
            with self.subTest(options=options):
                self.plan('invalid', 'A', options, status=400, error=error)
                self.call('/trial-plan', key='invalid', status=404, error='unknown_plan')
        self.assertEqual(self.counts(), before)

    def test_bad_proof_preserves_previous(self):
        original = self.call('/lesson', key='morning')
        before = self.counts()
        self.call('/proof', self.proof_body('bad-edition', seam_b='other'), status=409, error='bad_proof')
        self.call('/revision', key='bad-edition', status=404, error='unknown_revision')
        self.assertEqual(self.call('/lesson', key='morning'), original)
        self.assertEqual(self.call('/revision', key=original['id']), original)
        self.assertEqual(self.counts(), before)

    def test_good_proof(self):
        old = self.call('/lesson', key='morning')
        fresh = self.proof_body('revised', seam_a='reed', seam_b='reed')
        published = self.call('/proof', fresh)
        self.assertEqual(published['proof'], {'artwork': 'revised-art', 'seam': 'reed'})
        self.assertEqual(published['revision']['halves'], {'A': 'revised-west', 'B': 'revised-east'})
        self.assertEqual(self.call('/lesson', key='morning'), published['revision'])
        self.assertEqual(self.call('/proof', fresh), published)
        conflict = deepcopy(fresh)
        conflict['artwork'] = 'replacement-art'
        self.call('/proof', conflict, status=409, error='revision_conflict')
        self.assertEqual(self.call('/revision', key=old['id']), old)
        self.call('/proof', self.proof_body('newest'))
        self.assertEqual(self.call('/proof', fresh), published)
        self.assertEqual(self.call('/lesson', key='morning')['id'], 'newest')

    def test_palette_addition_preserves_old_declarations(self):
        original = self.call('/trial-plan', key='candidate-a')
        added = self.call('/palette', {'lesson': 'morning', 'colors': ['靛', '靛']})
        self.assertIn('靛', added['colors'])
        self.assertEqual(self.call('/palette', key='morning'), added)
        self.assertEqual(self.plan('new-ink', 'A', [['靛']])['options'], [['靛']])
        self.assertEqual(self.call('/trial-plan', key='candidate-a'), original)
