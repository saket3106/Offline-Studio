"""Answer checking (DECISIONS 2026-12-03): what can be computed or tested is computed or tested before the answer is shown."""
import json
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from document_tools import pasted_table
from code_engine import check_written_code, run_checks
from intelligence import (analyze_request, compute_question, program_output_note, program_to_run, puzzle_question, resolve_deterministic_task, response_plan, validate_response,
                          testable_code_request as code_to_test)
from logic_engine import solve_structured_planning
from model_runtime import starts_tool_call, without_tool_calls
from tests.test_tool_workflow import ScriptedEngine, call
from validators import self_correction_loop
from tool_registry import ToolRegistry

GOOD = 'def double(n):\n    return n * 2'
BAD = 'def double(n):\n    return n + 2'
TESTS = 'assert double(2) == 4\nassert double(5) == 10'
ASK = 'Write a Python function double(n) that returns twice the number.'


def block(code): return f'```python\n{code}\n```'


class RoutingTests(unittest.TestCase):
    def test_counting_number_and_optimisation_questions_are_computed(self):
        for text in ('How many integers from 1 to 1000 are divisible by 3 or 5 but not by 7?',
                     'What is the remainder when 7^222 is divided by 13?',
                     'In how many ways can 8 people sit in a row if 2 of them refuse to sit together?',
                     'What is the probability that two dice add up to 9?',
                     'Four people need 1, 2, 7 and 10 minutes to cross a bridge. What is the minimum total time?'):
            self.assertTrue(compute_question(text), text)

    def test_ordinary_questions_get_no_calculation_round(self):
        for text in ('hi', 'Explain how photosynthesis works.', 'What is a prime number?', 'Who won the 2018 World Cup?',
                     'Write an essay about the number 7 in 300 words.', 'What is the maximum time to keep cooked rice in the fridge?',
                     'How do I remove a stain from a shirt?', 'Give me 5 tips to sleep better.', 'Tell me a joke about 3 programmers.',
                     'What is the latest news about the 2 rovers?', 'Is it safe to take 2 paracetamol tablets?'):
            self.assertFalse(compute_question(text), text)
            self.assertFalse(puzzle_question(text), text)
            self.assertFalse(code_to_test(text), text)
            self.assertEqual(program_to_run(text), '', text)
            self.assertIsNone(pasted_table(text), text)

    def test_closed_puzzles_are_searched_and_talk_about_people_is_not(self):
        for text in ('Rita always lies and Sam always tells the truth. One of them says: "We are both liars." Who said it?',
                     'Nora, Omar, Pia and Quinn sit in a row. Nora is not first. Omar is directly behind Pia. Quinn is somewhere ahead of Nora. Pia is second. Who is last?',
                     'A safe has a three-digit code. 291: one digit is correct and in the right place. 245: one digit is correct but in the wrong place. What is the code?'):
            self.assertTrue(puzzle_question(text), text)
        for text in ('My friends Anna, Ben and Carla do not talk. Anna was first to leave, Ben left after Anna, Carla is different. What should I do?',
                     'Germany did not join France and Italy before 1950. Germany and Italy signed first, France second. Explain why the treaty mattered to France.',
                     'What is the difference between Java, Kotlin and Scala?', 'Is it true that Mount Everest is the highest mountain?'):
            self.assertFalse(puzzle_question(text), text)
        self.assertTrue(compute_question('Seven letters go at random into seven envelopes. In how many arrangements are exactly two right?'))

    def test_a_program_is_only_run_when_its_output_is_asked_for(self):
        code = 'x = [1, 2]\nprint(x * 2)'
        self.assertEqual(program_to_run(f'What does this print?\n```python\n{code}\n```').strip(), code)
        self.assertEqual(program_to_run(f'What is the output of this program?\n\n{code}\n').strip(), code)
        self.assertEqual(program_to_run(f'Add comments to this:\n```python\n{code}\n```'), '')
        self.assertEqual(program_to_run('What does this print?\n```javascript\nconsole.log(1)\n```'), '')
        self.assertEqual(program_to_run('What does this print?\n```python\nprint(\n```'), '')

    def test_the_note_holds_the_real_output(self):
        self.assertIn('[1, 2, 1, 2]', program_output_note('print([1, 2] * 2)'))
        note = program_output_note('print("a")\nprint(1 / 0)')
        self.assertIn('a', note); self.assertIn('ZeroDivisionError', note)
        self.assertEqual(program_output_note('print(open("x.txt").read())'), '')  # needs what the worker does not give: no claim

    def test_only_self_contained_python_requests_are_tested(self):
        self.assertTrue(code_to_test(ASK))
        self.assertTrue(code_to_test('Fix this function:\n```python\ndef f(a):\n    return a[1]\n```'))
        for text in ('Write a Python script that reads a CSV file and plots it.', 'Write a JavaScript function that adds two numbers.',
                     'Explain this function:\n```python\ndef f(a):\n    return a\n```', 'Write a Flask API function in Python.'):
            self.assertFalse(code_to_test(text), text)

    def test_a_pasted_table_is_read_as_rows(self):
        table = pasted_table('Which region sold most?\n\nregion,units,price\nNorth,3,2.5\nSouth,4,1.5\nEast,9,1\n')
        self.assertEqual(len(table['rows']), 3)
        self.assertIsNone(pasted_table('First, I went home, then I ate.\nLater, I slept, and dreamed.\nThen, I woke, and left.\nSo, it, ended.'))

    def test_a_requested_form_is_not_answered_by_a_fixed_shortcut(self):
        solve = lambda text: resolve_deterministic_task({'route_target': 'CALCULATOR', 'text': text})
        self.assertIsNotNone(solve('What is 17 * 23?'))
        self.assertIsNone(solve("What is 17 * 23? Finish with one line in the form 'Answer: <number>'."))

    def test_a_document_with_durations_is_not_a_project_plan(self):
        self.assertIsNone(solve_structured_planning('The meeting took 3 hours. The report cost 400 euros. What was the total cost?'))


class SuspiciousResultTests(unittest.TestCase):
    def test_only_results_that_cannot_be_an_answer(self):
        from intelligence import suspicious_result as doubt
        lock = 'A lock has a three-digit code. What is the code?'
        for result in ('Output:\ninf', 'Output:\n[]', 'Output:\nNone', 'Output:\nbest = None'): self.assertTrue(doubt(result, lock, True), result)
        self.assertTrue(doubt("Output:\n['667', '862']", lock, True))
        for result, question, puzzle in (("Output:\n['042']", lock, True), ('Output:\n0', lock, True), ("Output:\n['667', '862']", lock, False),
                                         ("Output:\n['Ana', 'Ben']", 'Which of them are knights? Name every one.', True), ('Error: x', lock, True)):
            self.assertEqual(doubt(result, question, puzzle), '', result)


class WrittenCodeTests(unittest.TestCase):
    def check(self, answer, *replies, **options):
        asked, replies = [], list(replies)

        def ask(note, limit, freedom): asked.append(note); return replies.pop(0)
        return *check_written_code(answer, ask, **options), asked

    def test_code_that_passes_is_left_alone_and_the_count_is_named(self):
        text, outcome, asked = self.check(f'Use this:\n\n{block(GOOD)}\n\nIt doubles.', block(TESTS))
        self.assertTrue(text.startswith(f'Use this:\n\n{block(GOOD)}\n\nIt doubles.')); self.assertTrue(text.endswith('Tested here: 2 checks passed.'))
        self.assertEqual(len(asked), 1); self.assertIn('double(n)', asked[0]); self.assertFalse(outcome['corrected'])

    def test_wrong_code_is_replaced_by_a_second_solution_that_does_better(self):
        text, outcome, _ = self.check(block(BAD), block(TESTS), 'Part 1: ...\n' + block(GOOD))
        self.assertIn(GOOD, text); self.assertNotIn(BAD, text); self.assertIn('failed a check: `double(5)` returned `7`', text)
        self.assertTrue(outcome['corrected'])

    def test_a_wrong_expectation_never_replaces_the_code(self):
        # Eight of 15 sets of checks had a wrong expected value; both solutions then give the same result.
        text, outcome, _ = self.check(block(GOOD), block(TESTS + '\nassert double(4) == 9'), block(GOOD + '\n# again'))
        self.assertFalse(outcome['corrected']); self.assertNotIn('# again', text)
        self.assertIn('2 checks passed. Look at this result yourself: `double(4)` returns `8`.', text)

    def test_a_worse_second_solution_is_not_taken(self):
        text, outcome, _ = self.check(block(GOOD), block(TESTS + '\nassert double(4) == 9'), block(BAD))
        self.assertIn(GOOD, text); self.assertFalse(outcome['corrected'])

    def test_code_that_does_not_parse_or_was_cut_off_is_written_again(self):
        text, outcome, _ = self.check('```python\ndef double(x):\n    return (x *', block(TESTS), block(GOOD), incomplete=True)
        self.assertIn(GOOD, text); self.assertTrue(text.startswith('The first version was cut off')); self.assertTrue(outcome['corrected'])

    def test_a_third_version_only_when_the_first_two_are_broken(self):
        crash = 'def double(n):\n    return n.missing'
        text, outcome, asked = self.check(block(crash), block(TESTS), block(crash), block(GOOD))
        self.assertIn(GOOD, text); self.assertEqual(len(asked), 3); self.assertIn('`double(2)` raises AttributeError', text)

    def test_nothing_is_said_when_nothing_could_be_tested(self):
        for answer, reply in (('Python is a language.', ''), (block(GOOD), 'I cannot write checks.'), (block('import requests\n' + GOOD), block(TESTS))):
            self.assertEqual(self.check(answer, reply, '', '')[0], answer)

    def test_only_code_stays_only_code(self):
        self.assertEqual(self.check(block(GOOD), block(TESTS), quiet=True)[0], block(GOOD))
        self.assertEqual(self.check(block(BAD), block(TESTS), block(GOOD), quiet=True)[0], block(GOOD))

    def test_one_endless_check_is_a_failure_not_a_freeze(self):
        rows = run_checks('def f(n):\n    while n: pass\n    return 0', ['f(1) == 0'])
        self.assertEqual(rows, [(False, 'f(1)', 'does not finish')])


class FalseNoteTests(unittest.TestCase):
    """"Some requested details may not be fully met." under two correct answers (2026-12-04)."""
    ASK = 'Write a Python function calc(expr) that evaluates an arithmetic string. Do not use eval, exec, compile or ast.'

    def test_a_forbidden_function_counts_only_in_the_code(self):
        good = '```python\ndef calc(expr):\n    # no eval here\n    return len(expr)\n```\nIt evaluates the string without using eval.'
        self.assertEqual(validate_response(good, analyze_request(self.ASK)), [])
        bad = '```python\ndef calc(expr):\n    return eval(expr)\n```'
        self.assertTrue(any('eval' in failure for failure in validate_response(bad, analyze_request(self.ASK))))

    def test_a_share_in_a_sentence_is_not_a_calculation_to_show(self):
        ask = 'A sample has a half-life of 8 days. After how many days is exactly 1/32 of it left?'
        self.assertEqual(validate_response('After 40 days, exactly 1/32 of the sample remains.', analyze_request(ask)), [])
        self.assertTrue(validate_response('It is five.', analyze_request('What is 144/12?')))

    def test_what_does_this_print_needs_no_code(self):
        code = "```python\ndef f():\n    return 'A'\nprint(f())\n```"
        self.assertEqual(validate_response('It prints A.', analyze_request('What exactly does this program print?\n' + code)), [])
        self.assertTrue(validate_response('It is fine now.', analyze_request('Fix this Python function:\n' + code)))


class LongQuestionTests(unittest.TestCase):
    def test_one_question_after_a_long_text_gets_a_direct_answer(self):
        report = 'The turbine ran in April and produced 310 megawatt hours. ' * 25
        for text in (report + 'How many megawatt hours did it produce in May?', report + '\n\nWho is the deputy in July?\n\nFinish with one line.'):
            plan = response_plan(text, analyze_request(text))
            self.assertEqual(plan['kind'], 'question'); self.assertIn('missing figure is not zero', plan['guidance'])

    def test_a_word_problem_is_not_called_a_text_with_missing_facts(self):
        ask = ("A healthy woman has a brother with a recessive condition carried on the X chromosome. Her parents are both healthy, and her partner "
               "is healthy too. They are expecting a son. What is the probability that he has the condition?\n\nFinish with one line in the form 'Answer: <answer>'.")
        plan = response_plan(ask, analyze_request(ask))
        self.assertEqual(plan['kind'], 'question'); self.assertNotIn('not state', plan['guidance']); self.assertIn('general knowledge', plan['guidance'])

    def test_explanations_and_advice_keep_their_plan(self):
        story = 'I moved to a new flat last month and the neighbours are loud every night, so I sleep badly and I am tired at work. ' * 3
        for ask in ('How does sound insulation work?', 'Why do people do this?', 'Can you explain what I can do?', 'What should I do?', 'What is the best way to sleep here?'):
            self.assertNotEqual(response_plan(story + ask, analyze_request(story + ask))['kind'], 'question', ask)


class ToolCallTextTests(unittest.TestCase):
    def test_a_tool_call_written_as_text_is_not_an_answer(self):
        self.assertEqual(without_tool_calls('<tool_call>\n<function=calculator>\n<parameter=expression>1+1'), '')
        self.assertEqual(without_tool_calls('It is 2.\n<tool_call>{"name":"calculator"}</tool_call>'), 'It is 2.')
        shown = 'Qwen writes:\n```\n<tool_call>{"name":"calculator"}</tool_call>\n```'
        self.assertEqual(without_tool_calls(shown), shown)

    def test_the_stream_holds_back_only_a_tool_call(self):
        for text in ('<', '<tool', '  <tool_call>\n<function'): self.assertTrue(starts_tool_call(text), text)
        for text in ('', ' ', 'The', '<table>', '<b>'): self.assertFalse(starts_tool_call(text), text)


class PythonRunnerTests(unittest.TestCase):
    def setUp(self): self.run_tool = lambda **a: ToolRegistry().execute_tool_call('python_runner', a)

    def test_code_runs_and_its_tests_are_counted(self):
        self.assertIn('all 2 tests passed', self.run_tool(code=GOOD, tests=TESTS))
        self.assertIn('6', self.run_tool(code='print(sum([1, 2, 3]))'))

    def test_a_failed_test_names_both_values(self):
        result = self.run_tool(code=BAD, tests=TESTS)
        self.assertTrue(result.startswith('Error:')); self.assertIn('7', result); self.assertIn('10', result)

    def test_files_and_processes_stay_out_of_reach(self):
        for code in ('open("x.txt", "w")', 'import subprocess', 'import socket', 'import os; os.listdir(".")'):
            self.assertFalse(self.run_tool(code=code).startswith('Status: Success'), code)


class AnswerFlowTests(unittest.TestCase):
    def answer(self, responses, prompt=ASK, tools=('python_runner',), finish=(), **analysis_fields):
        from app import ChatWorker
        analysis = analyze_request(prompt)
        analysis.update(agent_tools=list(tools), max_retries=0, **analysis_fields)
        engine = ScriptedEngine(responses); finish = list(finish); ask = engine.chat_completion

        def completion(messages, **kwargs):
            result = ask(messages, **kwargs)
            if callable(result): result()
            if finish: engine.runtime.last_generation_diagnostics['finish_reason'] = finish.pop(0)
            if isinstance(result, str) and kwargs.get('on_token'):
                for piece in (result[i:i + 6] for i in range(0, len(result), 6)): kwargs['on_token'](piece)
            return result
        engine.chat_completion = completion
        worker = ChatWorker('local', [{'role': 'user', 'content': prompt}], engine, analysis)
        done, failed, shown = [], [], []
        worker.done.connect(done.append); worker.failed.connect(failed.append)
        worker.token.connect(shown.append); worker.partial.connect(shown.append)
        worker.run()
        self.assertFalse(failed, failed)
        text = done[0]
        try: text = json.loads(text).get('content', text)
        except (ValueError, AttributeError): pass
        return text, engine, shown, analysis

    def test_the_answer_appears_first_and_is_then_tested(self):
        text, engine, shown, analysis = self.answer([f'Here it is:\n\n{block(GOOD)}', block(TESTS)], check_code=True)
        self.assertIn(GOOD, ''.join(shown[:-1])); self.assertIn('Tested here: 2 checks passed.', text)
        self.assertEqual(len(engine.requests), 2); self.assertEqual(engine.requests[1][1]['allowed_tools'], [])
        self.assertIn('Write only checks', engine.requests[1][0][-1]['content']); self.assertEqual(analysis['code_checked']['passed'], 2)

    def test_a_check_that_breaks_never_costs_the_answer(self):
        with patch('code_engine.run_checks', side_effect=OSError('worker gone')):
            text, _, _, analysis = self.answer([block(GOOD), block(TESTS)], check_code=True)
        self.assertEqual(text.strip(), block(GOOD)); self.assertEqual(analysis['code_checked']['error'], 'OSError')

    def test_wrong_code_is_corrected_in_the_same_message(self):
        text, engine, shown, analysis = self.answer([block(BAD), block(TESTS), block(GOOD)], check_code=True)
        self.assertIn(GOOD, text); self.assertNotIn(BAD, text); self.assertEqual(shown[-1], text)
        self.assertTrue(analysis['code_checked']['corrected']); self.assertEqual(len(engine.requests), 3)

    def test_the_same_failed_calculation_is_asked_for_again_with_more_freedom(self):
        _, engine, _, _ = self.answer([call('calculator', expression='sum(range(9)) / 0')] * 2 + [call('calculator', expression='sum(range(10))'), 'The sum is 45.'],
                                      prompt='What is the sum of all integers from 0 to 9?', tools=('calculator',), calculator_first=True, compute_question=True)
        self.assertLess(engine.requests[1][1]['temperature'], 0.7); self.assertEqual(engine.requests[2][1]['temperature'], 0.7)
        self.assertIn('already failed', engine.requests[2][0][-1]['content'])

    def test_a_crashed_program_is_corrected_not_worked_out_by_hand(self):
        # math-bayes 2026-12-04: a misspelled name in the program, then 1.9 % by hand instead of 31.2 %.
        _, engine, _, _ = self.answer([call('calculator', expression='a = 5\nprint(b)'), call('calculator', expression='a = 5\nprint(a)'), 'It is 5.'],
                                      prompt='What is the probability?', tools=('calculator',), calculator_first=True, compute_question=True)
        self.assertTrue(engine.requests[1][1]['allowed_tools'].required)
        self.assertIn('Do not work it out by hand', engine.requests[1][0][-1]['content'])
        self.assertNotIn('by hand', engine.requests[2][0][-1]['content'])

    def test_a_draft_survives_a_second_attempt_that_runs_out_of_time(self):
        # logic-lock 2026-12-04: 182 s, then "Couldn't finish the answer" although a draft was there.
        draft = 'The code is 042. Wait, let me check that. No, that is wrong. Wait, let me re-check. Hold on, let me recount. Wait, actually it is 042.'
        self.assertTrue(self_correction_loop(draft))
        for left, requests in ((20, 1), (100, 2)):
            with patch('tool_workflow.ToolWorkflowBudget.seconds_left', property(lambda budget: left)):
                def broken(*_, **__): raise RuntimeError('time budget')
                text, engine, _, _ = self.answer([draft, broken], prompt='What is the code of the lock?', tools=())
            self.assertIn('The code is 042.', text); self.assertEqual(len(engine.requests), requests)

    def test_a_result_that_cannot_be_the_answer_is_computed_once_more(self):
        _, engine, _, _ = self.answer([call('calculator', expression="print('inf')"), call('calculator', expression='print(22)'), 'It takes 22 minutes.'],
                                      prompt='What is the least total time?', tools=('calculator',), calculator_first=True, compute_question=True)
        self.assertTrue(engine.requests[1][1]['allowed_tools'].required)
        self.assertIn('Nothing was found', engine.requests[1][0][-1]['content'])

    def test_a_cut_off_program_is_asked_for_once_more_and_shorter(self):
        _, engine, _, _ = self.answer([call('calculator', expression=''), call('calculator', expression='sum(range(10))'), 'The sum is 45.'],
                                      prompt='What is the sum of all integers from 0 to 9?', tools=('calculator',), finish=['length', 'tool_calls', 'stop'],
                                      calculator_first=True, compute_question=True)
        self.assertGreaterEqual(engine.requests[0][1]['max_tokens'], 1600)
        self.assertIn('cut off', engine.requests[1][0][-1]['content'])
        self.assertTrue(engine.requests[1][1]['allowed_tools'].required)

    def test_a_tool_call_written_as_the_final_answer_is_never_shown(self):
        raw = '<tool_call>\n<function=calculator>\n<parameter=expression>\n1+1\n</parameter></function></tool_call>'
        text, _, shown, _ = self.answer([call('calculator', expression=f'{i}+7') for i in range(4)] + [raw, 'The last sum is 10.'],
                                        prompt='Add 7 to 0, 1, 2 and 3.', tools=('calculator',))
        self.assertEqual(text, 'The last sum is 10.'); self.assertNotIn('tool_call', ''.join(shown))

    def test_a_program_in_the_question_is_run_and_its_output_given(self):
        text, engine, _, analysis = self.answer(['It prints [1, 2, 1, 2].'], prompt='What does this print?', tools=(), run_program='print([1, 2] * 2)')
        self.assertTrue(analysis['program_was_run']); self.assertIn('[1, 2, 1, 2]', engine.requests[0][0][-1]['content'])

    def test_a_simple_question_costs_one_model_call(self):
        with patch('code_engine.run_python') as run:
            _, engine, _, _ = self.answer(['A generator yields values lazily.'], prompt='Explain what a generator is in one sentence.', tools=())
        run.assert_not_called(); self.assertEqual(len(engine.requests), 1)


class DraftTests(unittest.TestCase):
    def test_an_empty_draft_for_a_chat_that_is_gone_is_not_an_error(self):
        import sqlite3
        from app import DesktopBridge
        con = sqlite3.connect(':memory:')
        con.executescript('CREATE TABLE chats(id TEXT); CREATE TABLE intelligence_meta(key TEXT PRIMARY KEY, value TEXT);')
        self.addCleanup(con.close)
        bridge = SimpleNamespace(backend=SimpleNamespace(store=SimpleNamespace(lock=threading.RLock(), con=con)))
        self.assertTrue(json.loads(DesktopBridge.savePromptDraft(bridge, 'gone', '{"text":"","attachments":[]}'))['ok'])
        self.assertFalse(json.loads(DesktopBridge.savePromptDraft(bridge, 'gone', '{"text":"kept?","attachments":[]}'))['ok'])


if __name__ == '__main__':
    unittest.main()
