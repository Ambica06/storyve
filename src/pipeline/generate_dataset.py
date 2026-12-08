from src.ingestion.epub_chapters import extract_chapters
from src.ingestion.txt_chapters import extract_txt_chapters
from src.preprocessing.chunker import split_into_windows
from src.llm.prompts import scene_extraction_prompt
from src.llm.client import call_llm
from src.validation.validator import is_valid_scene
from src.pipeline.scenes import build_locators, describe, merge_scenes
from src.utils.file_utils import append_jsonl
from config.constants import SCENES_JSONL_PATH, INTRODUCED_CHARACTERS_JSONL_PATH, CHECKPOINTS_DIR
from config.settings import MAX_RETRIES, OVERLAP_PARAGRAPHS, WINDOW_TOKENS
import os
import json
from pathlib import Path

def safe_llm_call(prompt):
    for _ in range(MAX_RETRIES):
        try:
            return call_llm(prompt)
        except Exception as e:
            print("Retry due to error:", e)
    return None


def load_introduced_characters():
    if not os.path.exists(INTRODUCED_CHARACTERS_JSONL_PATH):
        return {}

    try:
        with open(INTRODUCED_CHARACTERS_JSONL_PATH, "r", encoding="utf-8") as f:
            raw = f.read()
        if not raw.strip():
            print(
                f"[introduced_characters] File is empty; starting fresh: {INTRODUCED_CHARACTERS_JSONL_PATH}",
                flush=True,
            )
            return {}
        return json.loads(raw)
    except json.JSONDecodeError:
        print(
            f"[introduced_characters] Corrupt JSON; starting fresh: {INTRODUCED_CHARACTERS_JSONL_PATH}",
            flush=True,
        )
        return {}


def save_introduced_characters(introduced_characters):
    # Atomic write to reduce risk of partially-written files on interruption.
    path = Path(INTRODUCED_CHARACTERS_JSONL_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with tmp_path.open("w", encoding="utf-8") as f:
        json.dump(introduced_characters, f, indent=2)
    tmp_path.replace(path)


def enrich_scene_characters(scene, introduced_characters):
    scene_characters = []

    for character in scene.get("characters", []):
        # LLM output is expected to be a list of character objects.
        # See `scene_extraction_prompt()` for the intended schema.
        name = character.get("name")
        static_traits = character.get("static_traits", {})
        dynamic_traits = character.get(
            "dynamic_traits",
            {"emotion": "", "pose": "", "action": ""},
        )

        # Track whether we've seen this character before in this run.
        first_appearance = bool(name) and name not in introduced_characters

        if first_appearance and bool(name):
            introduced_characters[name] = static_traits
        elif bool(name):
            # Reuse previously introduced static traits for consistency.
            static_traits = introduced_characters.get(name, static_traits)

        char_info = {
            "name": name,
            "static_traits": static_traits,
            "dynamic_traits": dynamic_traits,
            "first_appearance": first_appearance,
        }
        scene_characters.append(char_info)

    return scene_characters


def process_window(chapter, window, window_index, summary_so_far, ends_chapter):
    """Ask the model for the scenes in one window of a chapter.

    Returns (valid scenes tagged with `window_index`, updated summary or None).
    """
    numbered = [(index, chapter.paragraphs[index].text) for index in window]
    prompt = scene_extraction_prompt(chapter.title, numbered, summary_so_far, ends_chapter)
    response = safe_llm_call(prompt)

    if not isinstance(response, dict):
        print(f"[window] No usable response for window={window_index}; skipping it.", flush=True)
        return [], None

    raw_scenes = response.get("scenes")
    if not isinstance(raw_scenes, list):
        raw_scenes = []

    scenes = []
    for scene in raw_scenes:
        if is_valid_scene(scene, window):
            scenes.append({**scene, "window_index": window_index})
        else:
            print(f"[window] Skipped invalid scene in window={window_index}", flush=True)

    summary = response.get("summary")
    return scenes, summary if isinstance(summary, str) and summary.strip() else None


def checkpoint_path_for_book(book_id: str) -> Path:
    """
    Compute the path to the checkpoint file for a given book.
    """
    CHECKPOINTS_DIR.mkdir(parents=True, exist_ok=True)
    safe_book_id = book_id.replace(os.sep, "_")
    return CHECKPOINTS_DIR / f"{safe_book_id}.json"


def load_checkpoint(book_id: str) -> dict:
    """
    Load checkpoint metadata for the given book.

    Returns a dict with at least:
        - last_completed_chapter_index (int, -1 if none)
        - in_progress (dict or None): the partly processed chapter, with
          chapter_index, next_window, summary and the scenes found so far
    """
    path = checkpoint_path_for_book(book_id)
    if not path.exists():
        print(f"[checkpoint] No checkpoint found for book={book_id}; starting fresh.", flush=True)
        return {"last_completed_chapter_index": -1, "in_progress": None}

    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        # If checkpoint is corrupted, start from scratch for safety.
        print(f"[checkpoint] Corrupted checkpoint for book={book_id}; starting fresh.", flush=True)
        return {"last_completed_chapter_index": -1, "in_progress": None}

    data.setdefault("last_completed_chapter_index", -1)
    data.setdefault("in_progress", None)
    print(
        f"[checkpoint] Loaded book={book_id} last_completed_chapter_index={data['last_completed_chapter_index']}.",
        flush=True,
    )
    return data


def save_checkpoint(book_id: str, checkpoint: dict) -> None:
    """
    Persist checkpoint metadata for the given book.
    """
    path = checkpoint_path_for_book(book_id)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with tmp_path.open("w", encoding="utf-8") as f:
        json.dump(checkpoint, f, indent=2)
    tmp_path.replace(path)
    in_progress = checkpoint.get("in_progress")
    position = (
        f"chapter={in_progress['chapter_index']} next_window={in_progress['next_window']}"
        if in_progress
        else f"last_completed_chapter_index={checkpoint.get('last_completed_chapter_index')}"
    )
    print(f"[checkpoint] Saved book={book_id} {position}.", flush=True)


def process_chapter_windows(book_id, chapter, checkpoint):
    """Run every window of `chapter` through the model and return all its valid scenes.

    The checkpoint is saved after each window, so an interrupted run resumes
    at the next window with the running summary and scenes found so far.
    """
    windows = split_into_windows(
        [paragraph.text for paragraph in chapter.paragraphs], WINDOW_TOKENS, OVERLAP_PARAGRAPHS
    )
    in_progress = checkpoint.get("in_progress")
    if not in_progress or in_progress.get("chapter_index") != chapter.index:
        in_progress = {"chapter_index": chapter.index, "next_window": 0, "summary": "", "scenes": []}

    for window_index, window in enumerate(windows):
        if window_index < in_progress["next_window"]:
            continue

        print(
            f"[process] book={book_id} chapter={chapter.index} window={window_index + 1}/{len(windows)} "
            f"paragraphs={window.start}-{window.stop - 1}",
            flush=True,
        )
        scenes, summary = process_window(
            chapter, window, window_index, in_progress["summary"], ends_chapter=window_index == len(windows) - 1
        )
        in_progress["scenes"].extend(scenes)
        if summary:
            in_progress["summary"] = summary
        in_progress["next_window"] = window_index + 1

        checkpoint["in_progress"] = in_progress
        save_checkpoint(book_id, checkpoint)

    return in_progress["scenes"]


def scene_record(book_id, chapter, scene, introduced_characters):
    paragraphs = chapter.paragraphs[scene["start_paragraph"] : scene["end_paragraph"] + 1]
    description = describe(scene)
    return {
        "book_id": book_id,
        "chapter_index": chapter.index,
        "chapter_title": chapter.title,
        "start_paragraph": scene["start_paragraph"],
        "end_paragraph": scene["end_paragraph"],
        # Copied from the book, never from the model, so it matches exactly.
        "scene_text": "\n\n".join(paragraph.text for paragraph in paragraphs),
        "locators": build_locators(paragraphs),
        "extracted_scene": description,
        "characters": enrich_scene_characters(description, introduced_characters),
    }


def process_book(book_id, book_path):
    """Extract scenes from one book: an .epub, or a plain-text .txt (whose scenes have no locators)."""
    print(f"[book] Starting book={book_id}", flush=True)
    if str(book_path).lower().endswith(".txt"):
        chapters = extract_txt_chapters(book_path)
    else:
        chapters = extract_chapters(book_path)
    print(f"[book] book={book_id} total_chapters={len(chapters)}", flush=True)

    introduced_characters = load_introduced_characters()
    checkpoint = load_checkpoint(book_id)
    checkpoint["book_id"] = book_id
    checkpoint["total_chapters"] = len(chapters)

    for chapter in chapters:
        if chapter.index <= checkpoint["last_completed_chapter_index"]:
            continue

        # Scenes are merged per chapter, so a chapter's records are written
        # only once all its windows are done.
        scenes = merge_scenes(process_chapter_windows(book_id, chapter, checkpoint))
        for scene in scenes:
            append_jsonl(SCENES_JSONL_PATH, scene_record(book_id, chapter, scene, introduced_characters))
        print(f"[book] book={book_id} chapter={chapter.index} scenes={len(scenes)}", flush=True)

        save_introduced_characters(introduced_characters)
        checkpoint["last_completed_chapter_index"] = chapter.index
        checkpoint["in_progress"] = None
        save_checkpoint(book_id, checkpoint)

    print(f"[book] Completed book={book_id}", flush=True)
