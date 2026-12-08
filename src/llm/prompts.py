def scene_extraction_prompt(chapter_title, numbered_paragraphs, summary_so_far, ends_chapter):
    """Prompt for the scenes in one window of a chapter.

    `numbered_paragraphs` is a list of (paragraph index, text). The model
    returns paragraph ranges rather than quoting text: small models paraphrase
    when asked to copy, and the exact text is looked up from the book instead.
    """
    # Use a non-f-string template so the JSON braces don't require escaping.
    template = """
You are a scene extraction system for novels. The scenes you find will be used to generate images.

Below is part of the chapter "<<TITLE>>". Each paragraph starts with its number, like [P12].

STORY SO FAR IN THIS CHAPTER:
<<SUMMARY>>

TASK:
Find every important, visually depictable scene in the text. A scene is a continuous passage showing one moment in one place: characters doing something a reader would want to picture.
- Return as many scenes as the text really contains. If nothing visual happens, return an empty list. Do not invent or pad scenes.
- For each scene give the first and last paragraph numbers it covers, using only numbers that appear in the text.
- Focus on action and appearance, not thoughts or dialogue alone.
- Describe the scene in your own words. Do not copy sentences from the text.
- Include only characters present in the scene. Leave any trait you cannot tell from the text as "".
- <<CONTINUES_RULE>>
- Also write "summary": two to four sentences summarizing the chapter so far, including this text.

Output ONLY valid JSON in exactly this format, with no explanation:

{
  "summary": "",
  "scenes": [
    {
      "start_paragraph": 0,
      "end_paragraph": 0,
      "continues_after": false,
      "characters": [
        {
          "name": "",
          "static_traits": {
            "age": "",
            "gender": "",
            "body_type": "",
            "face": "",
            "hair": "",
            "facial_hair": "",
            "skin_tone": ""
          },
          "dynamic_traits": {
            "emotion": "",
            "pose": "",
            "action": ""
          }
        }
      ],
      "setting": {
        "location": "",
        "time": "",
        "lighting": ""
      },
      "action": "",
      "objects": [],
      "mood": "",
      "composition": ""
    }
  ]
}

TEXT:
<<TEXT>>
"""
    if ends_chapter:
        continues_rule = 'This text ends the chapter, so set "continues_after" to false for every scene.'
    else:
        continues_rule = (
            'The chapter continues after this text. Set "continues_after" to true only for a scene '
            "that is still going on at the last paragraph shown."
        )
    text = "\n\n".join(f"[P{index}] {paragraph}" for index, paragraph in numbered_paragraphs)

    return (
        template.replace("<<TITLE>>", chapter_title)
        .replace("<<SUMMARY>>", summary_so_far or "(This is the start of the chapter.)")
        .replace("<<CONTINUES_RULE>>", continues_rule)
        .replace("<<TEXT>>", text)
    )
