"""Exercise task creation through the public API and inspect isolated transaction results."""

import hashlib
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import AuditEvent, HabitCheckin, HabitCheckinSource, Task, TaskHabit
from app.models.create_idempotency import CreateIdempotency
from tests import test_habit_linkage_v12 as fixture


class TaskCreationTests(unittest.TestCase):
    setUp = fixture.HabitLinkageTests.setUp
    habit = fixture.HabitLinkageTests.habit
    action = fixture.HabitLinkageTests.action
    row = fixture.HabitLinkageTests.row

    def post(self, body, key=None, headers=None):
        auth = headers or self.owner
        return self.client.post('/api/v2/tasks', json=body, headers=auth if key is None else {
            **auth, 'Idempotency-Key': key,
        })

    def receipt(self, key, headers=None):
        return self.client.get(f'/api/v2/create-operations/{key}', headers=headers or self.owner)

    def snapshot(self):
        tables = (Task, TaskHabit, AuditEvent, HabitCheckin, HabitCheckinSource, CreateIdempotency)
        with Session(self.engine) as db:
            return [db.scalar(select(func.count()).select_from(model)) for model in tables]

    def completed(self, habits=(), selected=(), day=fixture.DAY):
        return {'title': '即时完成', 'habit_ids': list(habits),
                'completion': {'business_date': day, 'selected_habit_ids': list(selected)}}

    def test_old_body_remains_keyless_and_the_keyed_fingerprint_is_unchanged(self):
        self.assertEqual(self.post({'title': '无键任务'}).json()['status'], 'not_started')
        key = str(uuid4())
        result = self.post({'title': '旧带键任务'}, key)
        self.assertEqual(result.status_code, 201, result.text)
        old_body = dict(title='旧带键任务', priority='medium', note=None, description=None,
                        due=None, scheduled_date=None, category_id=None)
        fingerprint = hashlib.sha256(json.dumps(['v1', 'v2.create', {'route': 'tasks', 'body': old_body}],
                                                ensure_ascii=True, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        with Session(self.engine) as db:
            self.assertEqual(db.get(CreateIdempotency, (self.user_id, 'v2.create', key)).request_sha256, fingerprint)
        self.assertEqual(self.post({'title': '旧带键任务', 'habit_ids': [], 'completion': None}, key).json(), result.json())

    def test_ordinary_link_has_an_audit_and_no_checkin(self):
        habit = self.habit()
        response = self.post({'title': '普通关联', 'habit_ids': [habit]}, str(uuid4()))
        self.assertEqual(response.status_code, 201, response.text)
        task = response.json()
        self.assertEqual((task['status'], task['revision'], task['completed_at']), ('not_started', 1, None))
        edges = self.client.get(f"/api/v2/tasks/{task['id']}/habits", headers=self.owner).json()
        self.assertEqual([edge['habit_id'] for edge in edges], [habit])
        self.assertEqual(self.row(habit), (False, []))
        with Session(self.engine) as db:
            self.assertCountEqual(db.scalars(select(AuditEvent.event_type).where(AuditEvent.subject_key == task['id'])),
                                  ['entity.create', 'task_habit.link'])

    def test_atomic_completed_replay_keeps_time_and_only_releases_its_own_source(self):
        first, second, unchecked = (self.habit(label) for label in ('已打卡', '联动打卡', '保留关联'))
        check = self.client.put(f'/api/v2/habits/{first}/checkins/{fixture.DAY}', headers=self.owner,
                                json={'completed': True, 'operation_id': str(uuid4()), 'expected_revision': 0})
        self.assertEqual(check.status_code, 200, check.text)
        key = str(uuid4())
        with patch('app.services.task_v2.business_time.utc_now', return_value=fixture.NOW):
            result = self.post(self.completed([first, second, unchecked], [first, second]), key)
        self.assertEqual(result.status_code, 201, result.text)
        self.assertEqual(result.headers['Idempotency-Status'], 'created')
        task = result.json()
        self.assertEqual((task['status'], task['revision']), ('completed', 2))
        self.assertEqual(task['completed_at'], '2032-04-04T16:02:03.123456Z')
        options = self.client.get(f"/api/v2/tasks/{task['id']}/completion-options", headers=self.owner).json()
        action_id = options['target_completion_id']
        action = self.client.get(f'/api/v2/operations/{action_id}', headers=self.owner).json()
        self.assertEqual({row['habit_id']: row['status'] for row in action['habit_results']},
                         {first: 'supported', second: 'generated'})
        self.assertEqual(self.row(unchecked), (False, []))
        before = self.snapshot()
        with patch('app.services.task_v2.business_time.utc_now', return_value=fixture.NOW + timedelta(days=1)):
            replay = self.post(self.completed([unchecked, second, first], [second, first]), key)
        self.assertEqual(replay.headers['Idempotency-Status'], 'replayed')
        self.assertEqual(replay.json(), task)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.receipt(key).json(), task)
        self.assertEqual(self.receipt(key, self.other).status_code, 404)
        self.assertEqual(self.post(self.completed([unchecked], []), key).status_code, 409)
        reopened = self.action(task['id'], action='reopen', operation_id=str(uuid4()), expected_revision=task['revision'],
                               target_completion_id=action_id, undo_habit_ids=[first, second])
        self.assertEqual(reopened.status_code, 200, reopened.text)
        self.assertTrue(self.row(first)[0])
        self.assertFalse(self.row(second)[0])

    def test_rejection_and_midtransaction_failure_leave_no_write(self):
        habit = self.habit('可联动')
        future = self.habit('尚未生效', effective_from='2032-04-06')
        foreign = self.habit('其他账号', headers=self.other)
        before = self.snapshot()
        key = str(uuid4())
        with patch('app.services.task_v2.business_time.utc_now', return_value=fixture.NOW):
            self.assertEqual(self.post(self.completed([habit], [habit])).status_code, 422)
            self.assertEqual(self.post(self.completed([habit], [foreign]), key).status_code, 422)
            self.assertEqual(self.post(self.completed([foreign], [foreign]), key).status_code, 404)
            inactive = self.post(self.completed([habit, future], [habit, future]), key)
            self.assertEqual(inactive.status_code, 422)
            self.assertEqual(inactive.json()['detail']['habit_results'][0]['reason'], 'inactive_rule')
            self.assertEqual(self.post(self.completed([habit], [habit], '2032-04-04'), key).status_code, 409)
            self.assertEqual(self.post({**self.completed(), 'completed_at': '2032-04-04T00:00:00Z'}, key).status_code, 422)
            with patch('app.services.habit_linkage.add_source', side_effect=IntegrityError('injected', None, None)):
                result = self.post(self.completed([habit], [habit]), key)
                self.assertEqual(result.status_code, 500, result.text)
            self.assertEqual(self.snapshot(), before)
            self.assertEqual(self.receipt(key).status_code, 404)
            self.assertEqual(self.post(self.completed([habit], [habit]), key).status_code, 201)

    def test_concurrent_confirmation_creates_one_completed_task_and_one_source(self):
        habit = self.habit('同键并发')
        key = str(uuid4())
        before = self.snapshot()
        start = Barrier(2)

        def submit():
            start.wait(timeout=5)
            return self.post(self.completed([habit], [habit]), key)

        with patch('app.services.task_v2.business_time.utc_now', return_value=fixture.NOW), ThreadPoolExecutor(2) as pool:
            requests = [pool.submit(submit) for _ in range(2)]
            first, second = [request.result(timeout=15) for request in requests]
        self.assertEqual([first.status_code, second.status_code], [201, 201])
        self.assertCountEqual([response.headers['Idempotency-Status'] for response in (first, second)], ['created', 'replayed'])
        self.assertEqual(first.json(), second.json())
        after = self.snapshot()
        self.assertEqual([after[i] - before[i] for i in (0, 1, 3, 4, 5)], [1] * 5)

    def test_creation_options_only_show_own_habits_and_current_eligibility(self):
        first = self.habit('当前习惯')
        self.habit('其他账号', headers=self.other)
        with patch('app.services.task_v2.business_time.business_day', return_value=fixture.NOW.date() + timedelta(days=1)):
            result = self.client.get('/api/v2/task-creation-options', headers=self.owner)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json(), {'business_date': fixture.DAY, 'habits': [
            {'habit_id': first, 'name': '当前习惯', 'eligible': True},
        ]})
