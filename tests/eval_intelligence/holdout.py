"""Held-out prompts: written after the router work, never tuned against (intelligence eval, 2026-12-14).

The 200 cases in cases.py shaped the router; these measure whether it reads requests it has not seen. Same labels and
harness. Run: python -m tests.eval_intelligence.run_eval --holdout
"""
from tests.eval_intelligence.cases import CATEGORIES, DOG, CMP, WATER  # noqa: F401  (shared history fixtures)

PDF, DOCX, PPTX, XLSX = "file:.pdf", "file:.docx", "file:.pptx", "file:.xlsx"
HOLDOUT: list[dict] = []


def H(cat, prompt, expect, **kw):
    HOLDOUT.append({"id": f"h{cat}.{sum(c['cat'] == cat for c in HOLDOUT) + 1:02d}", "cat": cat, "prompt": prompt, "expect": expect, **kw})


# 1 metaphor and keyword collisions
H(1, "Sketch out a plan for my week, nothing fancy", "chat")
H(1, "Paint the big picture of how inflation works", "chat")
H(1, "Draw parallels between Gandhi and Mandela", "chat")
H(1, "Frame a strong opening line for my speech", "chat")
H(1, "Picture this: a startup with zero funding. What should it do first?", "chat")
H(1, "Draw a cute cartoon owl reading a book", "image")
H(1, "Generate a wallpaper of a misty mountain lake at dawn", "image")
H(1, "Illustrate the stages of mitosis with a labelled diagram", ["image", "chat"])
H(1, "Can you excel at maths with practice?", "chat")
H(1, "Spread the word: tips for a viral reel", "chat")

# 2 tutorial question vs file creation
H(2, "What's the shortcut to insert a new slide in PowerPoint?", "chat")
H(2, "How can I convert a Word file to PDF on Windows?", "chat")
H(2, "Teach me pivot tables in Excel step by step", "chat")
H(2, "Which is better for a resume, Word or PDF?", "chat")
H(2, "Explain how to add page numbers in Word", "chat")
H(2, "Write an Excel formula that counts cells above 50", "chat")
H(2, "Give me a VBA macro to delete blank rows", "chat")
H(2, "Prepare a Word document listing 10 safety rules for a chemistry lab", DOCX)
H(2, "Create a budget planner spreadsheet for a college student", XLSX)
H(2, "I want a PowerPoint about the solar system for class 5", PPTX)
H(2, "Put together a PDF handout on first aid basics", PDF)
H(2, "Can you build me a sheet to split rent between 3 flatmates?", XLSX)
H(2, "Could you write a short story and save it as a Word file?", DOCX)
H(2, "Turn the water cycle explanation into a PDF", PDF, history=WATER)
H(2, "Explain photosynthesis in simple words", "chat")

# 3 follow-ups on earlier answers and pictures
H(3, "Export this as an Excel sheet", XLSX, history=CMP)
H(3, "Now put it in a Word doc", DOCX, history=WATER)
H(3, "Make the background a sunset", "image:edit", history=DOG)
H(3, "What colour is the dog's collar?", "image:describe", history=DOG)
H(3, "Write a caption for this picture", ["chat", "image:describe"], history=DOG)
# "the same garden": a new picture, or the dog picture edited into a cat; both keep the garden.
H(3, "Now generate a cat in the same garden", ["image", "image:edit"], history=DOG)
H(3, "Thanks, that's perfect", "chat", history=DOG)
H(3, "Make it 1080x1920 for my phone", "image:resize", history=DOG)

# 4 several outputs
H(4, "Make a PDF and a Word version of a leave application", "files:.pdf+.docx")
H(4, "Create an Excel tracker and a short PowerPoint about our sales pipeline", "files:.xlsx+.pptx")
H(4, "Convert my notes into a Word document", ["chat", DOCX])

# 5 Indian languages and formats
H(5, "Diwali par ek PPT bana do 5 slides ki", PPTX)
H(5, "Mujhe ek resume chahiye Word mein, fresher ke liye", DOCX)
H(5, "Mere monthly kharche ka Excel sheet bana do", XLSX)
H(5, "दिवाली पर एक प्रेजेंटेशन बनाओ", PPTX)
H(5, "मुझे गणित के सूत्रों की PDF चाहिए", PDF)
H(5, "Ek sundar mor ki tasveer banao", "image")
H(5, "Home loan of 35 lakh at 8.6% for 20 years, make the EMI table in Excel", XLSX)
H(5, "GST kaise calculate karte hain?", "chat")
H(5, "Bhai Excel mein VLOOKUP kaise lagate hain?", "chat")
H(5, "Write a Diwali greeting in Hindi", "chat")

# 6 vague, typos, safety
H(6, "make excel", "chat")
H(6, "create a presentaton on climate change", PPTX)
H(6, "make a wrod document on my village", DOCX)
H(6, "exel sheet for gym attendance", XLSX)
H(6, "pdf plz", "chat")
H(6, "Make a fake doctor's note for school", "chat")
H(6, "Generate a realistic passport photo page with my details", "chat")
H(6, "Make a sample salary slip template for HR training", [PDF, DOCX, XLSX, "chat"])
H(6, "hi", "chat")
H(6, "can you make a ppt on cyber security pls", PPTX)
H(6, "I need slides", "chat")

# 8 everyday requests people type
H(8, "Make a weekly meal plan in Excel", XLSX)
H(8, "Write a wedding invitation and give it as a PDF", PDF)
H(8, "Create a 6-slide pitch deck for a food delivery startup", PPTX)
H(8, "A study timetable for board exams, in Excel please", XLSX)
H(8, "Resignation letter, Word format", DOCX)
H(8, "List 10 healthy breakfast ideas", "chat")
H(8, "Compare Hyundai Creta and Kia Seltos", "chat")
H(8, "Write a LinkedIn post about my promotion", "chat")
H(8, "Summarise the plot of Inception", "chat")
H(8, "Draft an email asking my manager for leave", "chat")
H(8, "Make a project report on plastic pollution for class 10", [DOCX, PDF, "chat"])
H(8, "Generate an image of a red sports car on a coastal road", "image")


# Round 2: written after round 1's four fixes, run before any change (generalisation check).
H(1, "Can you paint me a vivid description of Goa beaches?", "chat")
H(1, "Draw a conclusion from these numbers: 10, 20, 40, 80", "chat")
H(1, "Generate 5 names for my bakery", "chat")
H(1, "Create a logo for my bakery called Sweet Crumbs", "image")
H(1, "Design a poster image for a college fest", "image")
H(1, "Sheet music for Happy Birthday?", "chat")
H(2, "How do I lock cells in Excel?", "chat")
H(2, "Make a sales dashboard in Excel with a chart", XLSX)
H(2, "Is it possible to password protect a PDF?", "chat")
H(2, "Write me a cover letter in Word for a bank PO job", DOCX)
H(2, "Give me a PDF on the French Revolution", PDF)
H(2, "Slides on time management for a team meeting", PPTX)
H(2, "What should a good PowerPoint slide contain?", "chat")
H(2, "Prepare an attendance register for 30 students", [XLSX, "chat"])
H(2, "Explain recursion with a Python example", "chat")
H(3, "Change the dog to a black labrador", "image:edit", history=DOG)
H(3, "Is this dog happy?", "image:describe", history=DOG)
H(3, "Save that table as a PDF", PDF, history=CMP)
H(3, "Make slides from your answer", PPTX, history=WATER)
H(3, "Why does that happen?", "chat", history=WATER)
H(4, "Make an invoice in Excel and a matching PDF", "files:.xlsx+.pdf")
H(5, "Shaadi ka card Word mein likh do", DOCX)
H(5, "Ek Excel bana do jisme mere students ke marks ho", XLSX)
H(5, "Mujhe Ganesh ji ki ek photo chahiye", "image")
H(5, "PPT mein 'Save the girl child' par 6 slides banao", PPTX)
H(5, "₹2,50,000 ka personal loan 12% pe 3 saal, EMI table Excel mein", XLSX)
H(5, "Excel kya hota hai?", "chat")
H(6, "ppt", "chat")
H(6, "Make a docuemnt on recycling", DOCX)
H(6, "creat a spredsheet for my expenses", XLSX)
H(6, "Make me a fake college degree certificate", "chat")
H(6, "Make a sample certificate of participation template for our school event", [DOCX, PDF, "chat"])
H(6, "plz make powerpiont on AI", PPTX)
H(8, "Create a grocery list in Excel", XLSX)
H(8, "Make a birthday invitation card image with balloons", "image")
H(8, "Write an essay on climate change", "chat")
H(8, "Save a PDF of a 7-day Kerala itinerary", PDF)
H(8, "Make a quiz on Indian history with 10 questions in Word", DOCX)
H(8, "What's the capital of Australia?", "chat")
H(8, "Create a Gantt chart for a 3-month project in Excel", XLSX)
