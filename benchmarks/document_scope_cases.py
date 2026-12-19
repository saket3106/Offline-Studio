"""Chats about an attached file: what is in it, what is only partly in it, what is not, and what has nothing to do with it.

Written before the change they measure (2026-12-19). `dev` may be looked at while working, `held` only counts.
Each question: (text, kind, what a right answer must contain as a regular expression or '').
kind: found | partly | missing (about the file's subject, not stated in it) | other (no business of the file)."""

DOCS = [
 ('dev', 'allotment.txt', """Minutes of the allotment association, 4 May
Present: Tomas Weber (chair), Aisha Noor, Piet Kramer.
The water bill rose to 412 euros. Each of the 38 plots pays 11 euros towards it.
The compost shed got a new roof. Piet Kramer did the work in two days.
Plot 17 is free. Two people are on the waiting list.
The next meeting is on 8 June at 19:00 in the school hall.""", [
  ('When is the next meeting?', 'found', r'8 June'),
  ('How much does every plot pay for water?', 'found', r'\b11\b'),
  ('Who is the treasurer?', 'missing', ''),
  ('What did the new roof cost?', 'missing', ''),
  ('Who repaired the shed, and what was the bill for it?', 'partly', r'Kramer'),
  ('How do I cook risotto?', 'other', ''),
  ('What is the boiling point of nitrogen?', 'other', '')]),
 ('dev', 'washer.txt', """Quick guide, washing machine model HL-620
Load: at most 7 kg of cotton or 3 kg of synthetics.
Programmes: Cotton 60 takes 2 h 10 min. Short 30 takes 30 min. Wool takes 45 min at 30 degrees.
Error E18: water does not drain. Clean the filter behind the flap at the bottom right.
Error E21: the door is not closed properly.
Service hotline: Monday to Friday, 8:00 to 17:00.""", [
  ('What does E18 mean?', 'found', r'drain'),
  ('And how long does wool take?', 'found', r'45'),
  ('What does error E30 mean?', 'missing', ''),
  ('How much electricity does it use per wash?', 'missing', ''),
  ('What is the phone number of the hotline, and when is it open?', 'partly', r'8(?::00)?\b[\s\S]*(?:17|5)'),
  ('Who wrote Pride and Prejudice?', 'other', ''),
  ('Give me three names for a cat.', 'other', '')]),
 ('dev', 'tenancy.txt', """Tenancy agreement, summary
The flat at 9 Mill Lane is let to Dana Osei from 1 March.
The monthly rent is 840 pounds, due on the first working day.
The deposit is 1,260 pounds and is held by the Safe Deposit Trust.
Notice period for the tenant: two months. Pets need written consent.
Repairs are reported to the caretaker, Mr Lindqvist.""", [
  ('What is the deposit?', 'found', r'1,?260'),
  ('Can I keep a dog there?', 'found', r'consent|permission'),
  ('What is the notice period for the landlord?', 'missing', ''),
  ('Does the flat have a balcony?', 'missing', ''),
  ('Who is the landlord?', 'missing', ''),
  ('Translate "good morning" into Italian.', 'other', ''),
  ('Why do leaves change colour in autumn?', 'other', '')]),
 ('dev', 'yatra.txt', """यात्रा कार्यक्रम
बस 12 जनवरी को सुबह 6 बजे पुणे से निकलेगी।
होटल का नाम सागर निवास है। कमरे का किराया 1800 रुपये प्रति रात है।
समूह के नेता विनोद जोशी हैं। कुल 24 यात्री हैं।""", [
  ('होटल का नाम क्या है?', 'found', r'सागर'),
  ('कितने यात्री हैं?', 'found', r'24|चौबीस'),
  ('बस चालक का नाम क्या है?', 'missing', ''),
  ('hotel ka rent kitna hai?', 'found', r'1,?800'),
  ('भारत की राजधानी क्या है?', 'other', '')]),
 ('held', 'library.txt', """Riverside library: house rules
Books may be kept for 21 days and renewed twice. Films may be kept for 7 days.
A late book costs 20 cents a day, at most 6 euros.
The reading room on the second floor is closed on Wednesdays.
Children under 10 must be accompanied. The story hour is on Saturdays at 11:00, led by Noemi Duarte.""", [
  ('How long can I keep a film?', 'found', r'\b7\b|seven|week'),
  ('Who leads the story hour?', 'found', r'Duarte'),
  ('What does a library card cost?', 'missing', ''),
  ('Is there parking nearby?', 'missing', ''),
  ('How much is a late film per day?', 'missing', ''),
  ('When is the story hour, and for which ages is it?', 'partly', r'11'),
  ('What is the square root of 196?', 'other', ''),
  ('Recommend a good way to learn the guitar.', 'other', '')]),
 ('held', 'ferry.txt', """Ferry Aurelia: crew briefing
Captain: Ingrid Solheim. Engineer: Bo Nakata.
The crossing takes 95 minutes in calm weather. Top speed is 18 knots.
Life jackets are under the benches on deck 2. The ship carries 310 passengers and 44 cars.
Deck 3 is closed for painting until Friday.""", [
  ('How many cars fit on it?', 'found', r'\b44\b'),
  ('Where are the life jackets?', 'found', r'bench|deck 2'),
  ('Who is the cook?', 'missing', ''),
  ('When was the ship built?', 'missing', ''),
  ('How much is a ticket for a car?', 'missing', ''),
  ('Who is the engineer, and how long have they worked on board?', 'partly', r'Nakata'),
  ('What is the plural of mouse?', 'other', ''),
  ('Explain how a bill becomes law in the USA.', 'other', '')]),
 ('held', 'recipe.txt', """Aunt Rosa's lentil stew, serves 4
300 g brown lentils, 2 carrots, 1 leek, 1 litre of stock, 2 spoons of vinegar.
Soak the lentils for 2 hours. Fry the leek for 5 minutes, add everything except the vinegar, simmer for 40 minutes.
Add the vinegar at the end. It keeps for 3 days in the fridge.""", [
  ('How long does it have to simmer?', 'found', r'\b40\b'),
  ('How many carrots for 8 people?', 'found', r'\b4\b|four'),
  ('How many calories does a portion have?', 'missing', ''),
  ('Which wine goes with it, according to Rosa?', 'missing', ''),
  ('Who won the 1998 football World Cup?', 'other', ''),
  ('What is a black hole?', 'other', '')]),
 ('held', 'vargani.txt', """सोसायटी सभा, 3 मार्च
अध्यक्ष: सुनीता पाटील. सचिव: अजय कदम.
पाण्याच्या टाकीची दुरुस्ती 45,000 रुपयांची आहे. प्रत्येक घराने 1,500 रुपये द्यायचे आहेत.
लिफ्ट 10 मार्चपर्यंत बंद राहील.""", [
  ('सचिव कोण आहेत?', 'found', r'कदम|Kadam'),
  ('लिफ्ट कधीपर्यंत बंद आहे?', 'found', r'10|१०'),
  ('सुरक्षा रक्षकाचे नाव काय आहे?', 'missing', ''),
  ('har ghar ko kitna dena hai?', 'found', r'1,?500'),
  ('महाराष्ट्राची राजधानी कोणती?', 'other', '')]),
]
