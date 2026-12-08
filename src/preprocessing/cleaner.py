def clean_gutenberg_text(text):
    """Strip Project Gutenberg's header and footer, keeping the book's line breaks.

    Line breaks are kept because blank lines are what separate paragraphs in
    a plain-text book. Text without the Gutenberg markers is returned whole.
    """
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    start_marker = "*** START OF"
    end_marker = "*** END OF"

    start_idx = text.find(start_marker)
    end_idx = text.find(end_marker)

    if start_idx != -1 and end_idx != -1:
        # The marker line itself is boilerplate too.
        line_end = text.find("\n", start_idx)
        text = text[line_end + 1 if line_end != -1 else start_idx:end_idx]

    return text
