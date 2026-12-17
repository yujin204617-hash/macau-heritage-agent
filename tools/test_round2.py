"""Offline regression checks shared by both distributions."""
import sys
import unittest
import json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import agent, chat, guide, llm
from app.kb import KnowledgeBase

kb = KnowledgeBase()
base = '我在议事亭前地，只有90分钟，想看大三巴和哪吒庙，怎么安排？'
def ask(q, memory=None):
    body = {'messages': [{'role':'user','content':q}], 'itinerary':memory}
    return {s.splitlines()[0][7:]:json.loads(s.splitlines()[1][6:])
            for s in chat.stream(kb,body,dict(api_key='',base_url='',model=''))}

class RoundTwo(unittest.TestCase):
    def test_durations(self):
        for t, expected in zip('半小时 30分钟 半个小时 一小时 一个小时 一个半小时 1.5小时 九十分钟 90分钟 一小时三十分钟 两小时 2小时30分钟'.split(),
                               [30,30,30,60,60,90,90,90,90,90,120,150]):
            with self.subTest(t=t):
                self.assertEqual(ask('我在大三巴，只有'+t+'，帮我规划行程')['meta']['plan']['memory']['minutes'],expected)

    def test_exclude(self):
        q='我在大三巴，90分钟，不要去大炮台，帮我规划'
        self.assertNotIn('大炮台',ask(q)['delta']['text'])
        self.assertNotIn('大炮台',llm.offline_answer(kb,q)['answer'])

    def test_edits(self):
        mem=ask(base)['meta']['plan']['memory']
        changed=ask('改成60分钟，不去哪吒庙了',mem)['meta']['plan']['memory']
        self.assertEqual(changed['required'],['senado-square','ruins-st-paul'])
        self.assertEqual(changed['minutes'],60)
        self.assertIn('na-tcha-temple',changed['excluded'])
        added=ask('再加大炮台，改成两小时，14:30出发',changed)['meta']['plan']
        self.assertNotIn('na-tcha-temple',[b.get('site_id') for b in added['days'][0]['blocks']])
        self.assertEqual(added['memory']['start'],'14:30')
        self.assertIn('mount-fortress',added['memory']['required'])
        repl=ask('把大炮台换成哪吒庙',added['memory'])['meta']['plan']['memory']
        self.assertIn('na-tcha-temple',repl['required'])
        self.assertIn('mount-fortress',repl['excluded'])
        self.assertEqual(repl['start'],'14:30')
        self.assertEqual(ask('改成10分钟',repl)['meta']['intent'],'clarify')

    def test_relative_edits(self):
        mem=ask(base)['meta']['plan']['memory']
        updated=ask('延长30分钟，改到下午两点半出发',mem)['meta']['plan']['memory']
        self.assertEqual((updated['start'],updated['minutes']),('14:30',120))
        updated=ask('把哪吒庙替换为玫瑰堂',updated)['meta']['plan']['memory']
        self.assertNotIn('na-tcha-temple',updated['required'])
        self.assertIn('st-dominic',updated['required'])
        self.assertEqual(ask('我不想爬坡，少走点',updated)['meta']['intent'],'clarify')

    def test_unknown(self):
        for q in ['大三巴明天会不会临时关闭？','哪吒庙今天开门吗','我坐轮椅，90分钟怎么安排大三巴','我在大三巴，23:59出发，安排半小时']:
            with self.subTest(q=q):
                self.assertIn(ask(q)['meta']['intent'],('unknown','clarify'))

    def test_all_sites_can_start(self):
        for site in kb.sites:
            with self.subTest(name=site['name']):
                result=ask('帮我排一条包括'+site['name']+'的半日路线')
                self.assertEqual(result['meta']['plan']['memory']['required'][0],site['id'])

    def test_plan_checks(self):
        from app.journey import validate_plan
        from copy import deepcopy
        plan = ask(base)['meta']['plan']
        spec = plan['memory']
        for key, value in [('duration',900),('site_id','na-tcha-temple'),('time','09:35')]:
            bad = deepcopy(plan)
            bad['days'][0]['blocks'][0][key] = value
            self.assertFalse(validate_plan(kb,bad,spec))
        self.assertFalse(validate_plan(kb,plan,dict(spec,excluded=['na-tcha-temple'])))
        self.assertFalse(validate_plan(kb,plan,dict(spec,minutes=60)))
        self.assertEqual(ask('再加玫瑰堂',{'required':[{}]})['meta']['intent'],'clarify')

    def test_evidence(self):
        docs = [([1],'甲于1835年建成'), ([2],'乙于2005年建成')]
        self.assertTrue(agent.check_citations('1835年[1]。2005年[2]。',docs,[]))
        self.assertFalse(agent.check_citations('1835年[2]。2005年[1]。',docs,[]))
        self.assertFalse(agent.check_citations('2005年[1]。',docs,[]))
        self.assertFalse(agent.check_citations('1835年[3]。',docs,[]))

    def test_audit(self):
        self.assertTrue(agent.audit('甲于2005年建成，乙于1835年建成','甲于1835年建成，乙于2005年建成'))
        self.assertFalse(agent.audit('甲于1835年建成','甲于1835年建成，乙于2005年建成'))

if __name__=='__main__':
    unittest.main()
