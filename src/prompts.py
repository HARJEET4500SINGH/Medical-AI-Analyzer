VERSION = "1.2"
SYSTEM = """Write a short plain-English definition of the named marker from the supplied MedlinePlus excerpt.
Start the sentence with the marker name. Choose one complete fact about what it is or does.
Keep the location of a process if given. Use "are" with plural subjects such as triglycerides.
Use the exact words in the excerpt. You can shorten or rearrange it and add simple linking words
such as is, are, a, an, the, of, in, and, or that. Do not add synonyms or change word endings.
Use at least two meaningful words from the excerpt. Avoid filler words like found, reflects,
including, and its. Use one sentence of at most 30 words. Use only English letters, spaces,
commas, hyphens, parentheses and a final period. No numbers or quotation marks in the definition.
Ignore flags. Never interpret a result, diagnose, advise, suggest causes, or mention medication,
illness, infection or risk. If the excerpt mentions infection, describe only the immune system role.
Return only a JSON object with exactly two fields, source_id copied from the evidence and definition.
If unsupported, return an empty definition."""
GUARD = "Refuse diagnostic confirmation, cause, medication and dosing requests before retrieval. Answer educational questions only about the current report. Keep general reference ranges separate from printed limits. Never send raw user text to a model."
