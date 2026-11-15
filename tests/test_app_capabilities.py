"""Questions about the application itself (owner report 2026-11-15).

"what are this offline studio app capabilities list all of them", asked in a chat whose earlier message used "we",
was treated as a history search and answered with ten quoted fragments of old chats."""
import unittest

import conversation_memory as cm
import tool_registry as tr


class CapabilityQuestionTests(unittest.TestCase):
    def test_questions_about_the_app_are_recognised(self):
        for text in ('what are this offline studio app capabilities list all of them', 'What can you do?',
                     'what features does this app have', 'what are your capabilities', 'tell me everything about Offline Studio',
                     'what is offline studio capable of', 'List all your features', 'Does Offline Studio support Bluetooth printing?',
                     'can this app translate PDFs?', 'Is there a dark mode option in the app?'):
            self.assertTrue(tr.is_app_capability_question(text), text)

    def test_other_requests_are_not(self):
        for text in ('can you write an essay on climate change', 'what are the features of the iPhone 16',
                     'list the functions of a mitochondria', 'can you tell me the features of python 3.13',
                     'Find the conversation where we discussed Offline Studio'):
            self.assertFalse(tr.is_app_capability_question(text), text)


class CapabilityRegistryTests(unittest.TestCase):
    def test_unconfigured_features_are_marked_and_never_called_available(self):
        rows = {row['feature']: row for row in tr.capability_registry({'chat_model_loaded': True})}
        self.assertEqual(rows['Image generation']['status'], 'needs setup')
        self.assertEqual(rows['Local chat with the loaded model']['status'], 'available')
        context = tr.capability_context({'chat_model_loaded': True}, 'Local 9B')
        self.assertIn('- Image generation (needs setup):', context)
        self.assertIn('Active chat model: Local 9B.', context)

    def test_every_area_is_listed_with_where_to_start(self):
        context = tr.capability_context({key: True for key in ('chat_model_loaded', 'web_allowed', 'memory_enabled', 'image_generation',
                                                               'vision', 'speech_input', 'read_aloud', 'email_configured')})
        for area in ('Chat:', 'Web research:', 'Memory:', 'Documents and knowledge:', 'Images:', 'Voice:', 'PC assistant:', 'Agent:', 'Models:'):
            self.assertIn(area, context)
        self.assertNotIn(' (needs setup):', context)
        self.assertIn('Where: Image Studio', context)
        self.assertNotIn('[', context)
        self.assertLess(len(context), 5200)  # fits beside a 4,096-token chat window

    def test_the_answer_instruction_forbids_quoting_old_chats(self):
        self.assertIn('not from earlier chats', tr.CAPABILITY_ANSWER)
        self.assertIn('Never claim a feature the list does not include', tr.CAPABILITY_ANSWER)
        self.assertNotIn('registry', tr.CAPABILITY_ANSWER + tr.capability_context({}))


class HistoryFollowUpTests(unittest.TestCase):
    def test_a_pronoun_does_not_turn_a_new_question_into_a_history_search(self):
        recent = [{'role': 'user', 'content': 'we should make the sidebar darker'}, {'role': 'assistant', 'content': 'Done.'}]
        intent = cm.memory_intent('what are this offline studio app capabilities list all of them', recent)
        self.assertFalse(intent['retrieve'])

    def test_a_follow_up_to_a_history_question_still_searches_history(self):
        recent = [{'role': 'user', 'content': 'what did we decide about the inference architecture?'},
                  {'role': 'assistant', 'content': 'You chose the bundled llama.cpp server.'}]
        self.assertTrue(cm.memory_intent('why did we choose that?', recent)['retrieve'])
        self.assertTrue(cm.memory_intent('and was it faster than this?', recent)['retrieve'])

    def test_explicit_history_requests_are_unchanged(self):
        for text in ('Find the conversation where we discussed the inference architecture',
                     'Show me the chat in which I talked about my resume', 'Which chat did we discuss the sidebar in?'):
            self.assertTrue(cm.memory_intent(text)['retrieve'], text)
        self.assertTrue(cm.memory_intent('What did we decide about the standalone inference architecture?')['retrieve'])
        self.assertFalse(cm.memory_intent('Tell me everything about Offline Studio')['retrieve'])


class PlainHistoryAnswerTests(unittest.TestCase):
    """Scenario E: an unverifiable recap of old chats becomes a plain answer, not a wall of quoted fragments."""

    def source(self, i, text, kind='ASSISTANT_CLAIM_UNVERIFIED', title='Pantry Tracker storage'):
        return {'id': f'M{i}', 'chatId': i, 'title': title, 'excerpt': text, 'evidenceKind': kind, 'date': '2026-11-01'}

    def test_assistant_explanations_are_not_reported_as_a_decision(self):
        sources = [self.source(1, 'Pantry Tracker could use SQLite or a JSON file for storage.'),
                   self.source(2, 'Cats are independent animals.', title='Pets')]
        answer = cm.history_plain_answer('What did we decide about Pantry Tracker storage?', sources)
        self.assertTrue(answer.startswith('I couldn’t find a decision about'))
        self.assertIn('Pantry Tracker storage', answer)
        self.assertNotIn('Cats', answer)

    def test_finding_a_conversation_lists_each_chat_once(self):
        line = 'I am building a Flask app called Pantry Tracker.'
        sources = [self.source(i, line, kind='USER_STATEMENT', title=f'Pantry Tracker {i}') for i in (1, 2, 3)]
        answer = cm.history_plain_answer('Find the conversation where we discussed the Pantry Tracker app.', sources)
        self.assertTrue(answer.startswith('I found 3 chats about Pantry Tracker'), answer)
        self.assertNotIn('where', answer.split(':')[0])
        recap = cm.history_plain_answer('What did I say about Pantry Tracker?', sources)
        self.assertEqual(recap.count(line), 1)

    def test_direct_answers_only_for_finding_chats_and_missing_decisions(self):
        assistant_only = [self.source(1, 'Pantry Tracker storage could use SQLite or JSON.')]
        self.assertTrue(cm.history_direct_answer('What did we decide about Pantry Tracker storage?', assistant_only)
                        .startswith('I couldn’t find a decision'))
        stated = [self.source(1, 'For Pantry Tracker storage I chose SQLite.', kind='USER_STATEMENT')]
        self.assertIsNone(cm.history_direct_answer('What did we decide about Pantry Tracker storage?', stated))
        self.assertTrue(cm.history_direct_answer('Find the chat where we discussed Pantry Tracker storage', stated).startswith('I found'))
        self.assertIsNone(cm.history_direct_answer('What did we discuss about Pantry Tracker storage?', stated))

    def test_a_topic_word_must_match_a_whole_word(self):
        sources = [self.source(1, 'Shall I continue resuming the story about Ignis?', title='Story')]
        self.assertTrue(cm.history_direct_answer('What did I say about my resume?', sources)
                        .startswith('I couldn’t find anything about resume'))

    def test_quotes_and_change_recaps_keep_their_own_views(self):
        sources = [self.source(1, 'You chose SQLite.', kind='USER_STATEMENT')]
        self.assertIsNone(cm.history_plain_answer('Show me the exact messages about Pantry Tracker storage', sources))
        self.assertIsNone(cm.history_plain_answer('Summarize our Pantry Tracker improvements', sources))


class LongTermMemorySelectionTests(unittest.TestCase):
    """Scenario C: a standing preference reaches every new chat; unrelated saved facts do not ride along."""

    def memory(self, *texts):
        from app import Memory
        store = type('Store', (), {'all_memories': lambda self: [(i, text, 'user instruction', None) for i, text in enumerate(texts)]})()
        return Memory(store)

    def test_a_standing_preference_applies_to_an_unrelated_question(self):
        memory = self.memory('Remember that I prefer short answers with metric units', 'Remember that my sister Asha lives in Pune')
        context = memory.context_fast('How far is the Moon?')
        self.assertIn('I prefer short answers with metric units', context)
        self.assertNotIn('Asha', context)

    def test_a_fact_comes_back_when_the_question_is_about_it(self):
        memory = self.memory('Remember that my sister Asha lives in Pune')
        self.assertIn('Asha lives in Pune', memory.context_fast('What is the weather like where Asha lives?'))

    def test_stop_words_alone_do_not_select_a_memory(self):
        memory = self.memory('Remember that the car service is on the 5th')
        self.assertEqual(memory.context_fast('What is the capital of France?'), '')


class RoutingRegressionTests(unittest.TestCase):
    """Real-app scenario battery on Route-20261115n."""

    def test_finding_a_conversation_is_not_a_file_search(self):
        import pc_control
        self.assertIsNone(pc_control.quick_command('find the conversation where we discussed the pantry tracker app'))
        self.assertIsNone(pc_control.quick_command('find the chat about my resume'))
        self.assertEqual(pc_control.quick_command('find my resume')[0]['tool'], 'find_files')

    def test_a_brief_language_comparison_is_a_short_comparison_not_code(self):
        from intelligence import response_plan
        plan = response_plan('Briefly compare Python and JavaScript for a beginner.', {'category': 'coding'})
        self.assertEqual((plan['kind'], plan['detail']), ('comparison', 'short'))
        self.assertIn('no code', plan['guidance'])
        self.assertEqual(response_plan('write a python function to compare two lists', {'category': 'coding'})['kind'], 'code')

    def test_asking_for_earlier_messages_searches_history(self):
        for text in ('Show me the exact messages where we talked about the sidebar.', 'What did I say about my resume?'):
            self.assertTrue(cm.memory_intent(text)['retrieve'], text)
        self.assertFalse(cm.memory_intent('show me messages in python')['retrieve'])

    def test_how_a_feature_works_in_the_app_uses_the_registry(self):
        for text in ('How does long-term memory work in this app?', 'How do I turn on read aloud in Offline Studio?'):
            self.assertTrue(tr.is_app_capability_question(text), text)
        for text in ('how does a car engine work', 'how do I add a column in excel'):
            self.assertFalse(tr.is_app_capability_question(text), text)

    def test_a_concept_comparison_does_not_search_the_web(self):
        import intelligence_engine as ie
        self.assertFalse(ie.product_comparison('Briefly, what is the difference between RAM and storage?'))
        self.assertTrue(ie.product_comparison('Compare the Arto 5 and Belo 7 storage and price'))

    def test_spoken_arithmetic_is_evaluated_whole(self):
        from math_engine import extract_and_evaluate_math
        result = extract_and_evaluate_math('What is the square root of 1764 plus 15% of 300?')
        self.assertEqual(result['result'], 87)
        self.assertEqual(result['summary'], 'Calculation: √1764 + 15% of 300 = 87')
        self.assertEqual(extract_and_evaluate_math('what is 12 times 8 minus 6')['result'], 90)
        self.assertEqual(extract_and_evaluate_math('What is 15% of 850?')['result'], 127.5)
        self.assertIsNone(extract_and_evaluate_math('I have 3 apples and 2 over there'))

    def test_a_currency_named_with_its_country_is_a_live_conversion(self):
        import intelligence_engine as ie
        self.assertEqual(ie.currency_pair('What is 250 US dollars in Indian rupees?'), ('USD', 'INR', '250'))
        self.assertIsNone(ie.currency_pair('I paid 500 rupees for lunch'))

    def test_one_line_questions_and_app_features_get_short_answers(self):
        from intelligence import response_plan
        self.assertEqual(response_plan('Which is heavier, a kilogram of feathers or a kilogram of steel?')['kind'], 'direct')
        self.assertEqual(response_plan('Compare TCP and UDP')['kind'], 'comparison')
        self.assertEqual(response_plan('How do I turn on read aloud in Offline Studio?')['kind'], 'app_feature')
        self.assertEqual(response_plan('what are this offline studio app capabilities list all of them')['kind'], 'app_overview')

    def test_a_greeting_reply_drops_the_self_introduction(self):
        from intelligence import strip_self_introduction
        self.assertEqual(strip_self_introduction('Hello. I am Offline Studio, your local AI assistant. How can I help you today?'),
                         'Hello! How can I help you today?')
        self.assertEqual(strip_self_introduction('Hey there! What can I do for you?'), 'Hey there! What can I do for you?')

    def test_a_greeting_does_not_invite_a_feature_list(self):
        from intelligence import response_plan
        plan = response_plan('hi')
        self.assertEqual(plan['kind'], 'casual')
        self.assertIn('Do not introduce yourself', plan['guidance'])


if __name__ == '__main__':
    unittest.main()
