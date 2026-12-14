"""Academic tasks share the offline slide reader. Never apply an unreviewed answer."""

TASKS = {
    "Teaching opening": "Write one short spoken opening grounded in the notes. Use no fillers, greetings, new facts or stage directions. Return only that sentence.",
    "Explain the slide": "Explain the central idea and one consequence.",
    "Simplify": "Use everyday language. Explain technical terms for a first-year student.",
    "Graduate discussion": "Explain assumptions and limitations, then ask a research question.",
    "Worked example": "Give one short worked example with all intermediate steps. Label any hypothetical values.",
    "Mathematical derivation": "Derive the displayed relationship step by step. Define symbols and state assumptions. If information is missing, say so.",
    "Speaker notes": "Write a clear spoken explanation of the key idea.",
    "Quiz": "Write five multiple choice questions with four options each. Mark the correct choice and give a reason for each.",
    "Three-point summary": "Write exactly three concise takeaways.",
    "Learning objectives": "Write three measurable learning objectives starting with action verbs.",
    "Translate narration": "Translate the instructor notes faithfully, preserving values, units and equations. Do not invent new information.",
}


def prompt(task, audience, language):
    return f"Write in {language} for {audience}. {TASKS[task]} Ground the response in the supplied slide. Return only the draft for instructor review."
