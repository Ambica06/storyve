MODEL_NAME = "qwen2.5:7b"

TEMPERATURE = 0.2
MAX_RETRIES = 3
LLM_TIMEOUT_SECONDS = 300

# Ollama's default context window is only a few thousand tokens; set it
# explicitly. qwen2.5:7b supports up to 32k.
CONTEXT_TOKENS = 16384

# Paragraphs sent per model call. Small models choose scenes less well on
# very long inputs, so windows stay well under CONTEXT_TOKENS, leaving room
# for the instructions, the running summary and the JSON answer.
WINDOW_TOKENS = 4000

# Paragraphs repeated at the start of the next window, so a scene that
# crosses a window boundary appears whole in at least one window.
OVERLAP_PARAGRAPHS = 2
