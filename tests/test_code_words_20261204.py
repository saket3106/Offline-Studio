"""Everyday questions with programming words in them ("What is the function of the liver?") are not answered with a program."""
import unittest

from intelligence import response_plan
from router import about_code, asks_for_code, route_request

EVERYDAY = """
What is the function of the liver?
What is the cost function in logistic regression?
What does the sigmoid function do?
Which class of drugs do beta blockers belong to and what are they for?
Explain the scientific method
Show me a method to remember names
Help me with my class 10 science project
Write a speech for my class
Create a class timetable for five subjects
What is the dress code for a wedding?
How do I remove rust from a bike chain?
How long does a ball python live?
I have a stomach bug, what should I eat?
Write a script for a 2 minute YouTube video about tea
Compile a list of the ten longest rivers
Which social class did Gandhi come from?
Create a workout program for beginners
What is the function of the Supreme Court?
Which Node.js version is the current LTS?
Find the inverse function of f(x) = 2x + 3
What script is Marathi written in?
What is the function of RAM in a computer?
""".strip().splitlines()
CODE = """
Write a function that reverses a string
write a script to rename all files in a folder
Write a script that downloads a YouTube video
What is the difference between a class and an object?
What does this function do?
Create a class for a bank account with deposit and withdraw
There is a bug in my website, the button does nothing
Which file in my project has the bug?
Fix the divide function in calc.py
How do I catch an exception in Java?
Implement binary search in C++
I get a TypeError when I call get_user()
Write a program to print the Fibonacci series
How do I compile a C program with gcc?
""".strip().splitlines()


class CodeWordTests(unittest.TestCase):
    def test_everyday_questions_get_no_program(self):
        for text in EVERYDAY:
            with self.subTest(text):
                analysis = route_request(text)
                self.assertFalse(about_code(text) or asks_for_code(text))
                self.assertNotEqual(analysis["category"], "coding")
                self.assertNotEqual(response_plan(text, analysis)["kind"], "code")

    def test_programming_questions_still_do(self):
        for text in CODE:
            with self.subTest(text):
                self.assertTrue(about_code(text) or asks_for_code(text))


if __name__ == "__main__":
    unittest.main()
