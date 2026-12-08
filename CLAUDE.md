# CLAUDE.md

Guidance for Claude Code and other coding agents working in this repository.

Storyve is an EPUB reader for iOS. Its planned headline feature is tapping a scene in a book to see an AI-generated image of it. `ui/storyveApp/storyve_app_prd.md` is the authoritative product spec.

## Ground rules

- **Architecture decisions need approval.** The app is early-stage, so the decisions in this file (dependencies, patterns, folder structure) are guidance and may be revisited as it grows. Still, NEVER deviate from a documented decision without the user's explicit approval. Surface the options and tradeoffs, let the user decide, then record the outcome in the [Architecture decisions log](#architecture-decisions-log).
- **Read the PRD first.** Before designing reader or library work, check the PRD for the intended behavior and API contract.
- **Match what's already there.** Inspect the surrounding code and follow its patterns before adding a new one.
- **Keep diffs surgical.** Change only what the task needs. No drive-by refactors or reformatting of untouched code, and NEVER revert changes you didn't make.
- **Don't guess.** Don't claim a function, file or behavior exists without having read it. If you can't verify something, say so.
- **Keep this file current.** When a change makes a statement here wrong (a new model, a new folder, a resolved gap), update this file in the same change.

## Commands

```bash
# iOS app: build, install and launch in the Simulator
# Prefer the `run-ios-app` skill (.claude/skills/run-ios-app/SKILL.md), which wraps these steps.
cd ui && xcodebuild -project storyveApp.xcodeproj -scheme storyveApp \
  -destination "id=<SIM_ID>" -configuration Debug build

# Python pipeline (needs a local Ollama server, see below)
pip install -r requirements.txt   # only dependency: requests
python main.py
```

There are no tests, linters or formatters for either part yet. For Swift changes, the minimum check is a clean `xcodebuild`. Don't call a change done if it doesn't build.

**ALWAYS run the app in the Simulator** (`run-ios-app` skill) after any change that can affect what the user sees or does: screens, navigation, gestures, loading and error states, import, reading position, persistence. Exercise the changed flows before reporting the work as done or committing it. If a flow can't be exercised (for example, it needs the file picker or a backend), say exactly which ones went untested.

## Repository layout

The repo has two largely independent parts that share only a name and a product vision.

| Path | What it is |
| --- | --- |
| `/` (root) | **Python scene-extraction pipeline.** Offline tooling that runs public-domain EPUBs through a local LLM to find "scenes" and describe them (characters, setting, action). Each scene is located to exact paragraphs with Readium locators. The output is prototyping data for the planned scene highlighting and AI image generation. |
| `ui/` | **`storyveApp`, the iOS app** (SwiftUI + SwiftData, Xcode project). The actual product and the main place feature work happens. |
| `ui/storyveApp/storyve_app_prd.md` | Product spec, including the planned backend API contract for scene analysis and image visualization (not built yet). |
| `.claude/skills/` | Project skills. `run-ios-app` builds the app and launches it in the Simulator. |

The two parts don't call each other, and there is no backend/API server in this repo. The pipeline is a data-generation experiment, and the app has no networking layer yet.

## iOS app (`ui/storyveApp`)

### Build settings

- Xcode project `ui/storyveApp.xcodeproj`, scheme `storyveApp`, no CLI build script or test target. Use Xcode, or `xcodebuild` when working headlessly.
- iOS 26.4+ deployment target, Swift 5 language mode.
- **Approachable concurrency is on, with default actor isolation `MainActor`.** Types and functions are main-actor-isolated unless marked otherwise. Mark work that must run off the main thread explicitly (`nonisolated`, `@concurrent`, or a dedicated actor) instead of assuming it runs in the background.
- Groups are file-system synchronized, so new `.swift` files under `ui/storyveApp/` join the target automatically. Don't hand-edit `project.pbxproj` to add files.

### Dependency: Readium Swift Toolkit

All EPUB parsing and rendering goes through the **Readium Swift Toolkit** (`https://github.com/readium/swift-toolkit`, via Swift Package Manager), specifically `ReadiumShared`, `ReadiumStreamer` and `ReadiumNavigator`.

- NEVER reimplement EPUB parsing, pagination, TOC or locators. Extend Readium through its APIs.
- The `Decorator` API (text-range highlights with tap callbacks) is the intended foundation for scene highlighting and tap-to-visualize. See the decisions log.
- Don't add other third-party dependencies without the user's approval. That counts as an architecture decision.

### Architecture

- **Persistence (SwiftData).** The container is configured once, in `App/StoryveApp.swift`; register any new `@Model` in its `Schema`. Models live in `Persistence/`:
  - `Book`: title, author, `epubPath`/`coverPath`, reading `progress`, `locatorJSON` (last reading position, a serialized Readium `Locator`), `createdAt`.
  - `Bookmark`: `bookId` (references `Book.id` by value, not a SwiftData relationship), `locatorJSON`, optional `title`, `createdAt`.
- **Reading appearance.** `Persistence/ReadingPreferences.swift` is a plain `Codable` struct (theme, font size, font family, line spacing), saved as JSON in `UserDefaults` and shared by every book; it isn't a SwiftData model. It has no Readium types; `Features/Reader/Components/ReadingPreferences+Readium.swift` maps it to Readium's `EPUBPreferences`. `ReaderView` owns it, `ReadingAppearanceView` edits it, and `EPUBViewController.apply(_:)` submits changes live to the navigator. Choosing a line spacing turns Readium's `publisherStyles` off, because Readium ignores `lineHeight` while the book's own styles are on.
- **Stored paths are relative.** `epubPath` and `coverPath` are relative to the Books directory (e.g. `<uuid>/file.epub`), because the app container's UUID changes across reinstalls and updates and breaks absolute paths. ALWAYS resolve them with `EPUBService.shared.resolveBooksPath(_:)`. NEVER read `book.epubPath`/`book.coverPath` directly as a filesystem path or store an absolute path.
- **Import flow.** `LibraryView` shows a `.fileImporter` for `.epub` (the system's `UTType.epub`). `Services/EPUB/EPUBService.swift`:
  1. copies the picked file into a per-book UUID folder under Application Support
  2. opens it through Readium (`AssetRetriever` → `PublicationOpener`)
  3. extracts title, author and cover from `publication.metadata`
  4. returns an `EPUBMetadata` struct (with relative paths), which `LibraryView` turns into a persisted `Book`

  If any step fails, the book's folder is deleted so no orphaned files are left behind. `LibraryView` does the same (via `EPUBService.deleteBookFiles(epubPath:)`) if saving the `Book` fails.
- **Delete flow.** Long-press a book in `LibraryView` → Delete → confirm in an alert (not a `confirmationDialog`, which hides Cancel on iOS 26). Its `Bookmark`s are deleted first (they reference it by `bookId`, so nothing cascades), then the `Book`. Files are removed with `EPUBService.deleteBookFiles(epubPath:)` only after the save succeeds, so a failed save never leaves a `Book` pointing at missing files.
- **Reading flow.** `ReaderView` (SwiftUI) wraps `EPUBReaderContainer`, a `UIViewControllerRepresentable` around `EPUBViewController` (UIKit). `EPUBViewController` resolves `book.epubPath` and reopens the publication with `EPUBService.openPublication(at:)`, the same Readium pipeline used at import. It then embeds Readium's `EPUBNavigatorViewController` as a child view controller, and reports success (`onPublicationLoaded`) or failure (`onLoadFailed`) back to `ReaderView`, which shows a spinner or error state. `ContentsView` shows the table of contents and bookmarks.
- **Navigating the reader from SwiftUI.** Set a new `ReaderNavigationRequest` (a link or a locator). Each request has a unique `id`, and the container performs it exactly once, so callers never have to clear it.
- **Matching bookmarks to positions.** Compare parsed `Locator`s (same `href`, near-equal progression), never raw `locatorJSON` strings; equal positions can serialize to different JSON.
- **Pin the navigator with Auto Layout.** Its view is pinned to `EPUBViewController.view` with constraints, not a one-time frame. When hosted from SwiftUI, the container's bounds aren't final at `viewDidLoad`. Keep it that way.

### File layout and UI conventions

```
ui/storyveApp/
├── App/                  # app entry (StoryveApp), RootView, SwiftData container
├── Features/<Feature>/   # e.g. Library, Reader
│   ├── Views/            # SwiftUI screens
│   └── Components/       # feature-specific pieces, incl. UIKit bridges
├── Persistence/          # SwiftData @Model types and other saved state (ReadingPreferences)
├── Services/<Area>/      # non-UI logic, e.g. Services/EPUB
└── Shared/
    ├── Components/       # UI used by more than one feature (e.g. BookCard)
    └── Extensions/       # cross-cutting extensions (create when needed)
```

- **Dark-only UI.** App screens hardcode `Color.black` backgrounds and white/gray foregrounds rather than semantic/system colors, and don't adapt to light mode. The reader's light/dark/sepia theme applies **only to the reader screen**: the page, the area around it, and the reader's top bar (decided by the user). The library and sheets, including the reader's Contents and Appearance sheets, stay dark. Changing that is a product decision for the user.
- Keep Readium and UIKit details inside `Services/` and the reader's `Components/`. SwiftUI views shouldn't import Readium directly when a service can hide it.

### Current state vs. product spec

The PRD describes a much larger feature set than exists in code. Phases 2–4 cover whole-book scene analysis against a backend, in-reader scene highlighting, tap-to-visualize AI image generation, and image caching/overlay UI.

**Built (Phase 1):** EPUB import, library grid, deleting books, basic EPUB rendering and navigation, reading-position persistence, table of contents, bookmarks, font/theme settings.

**Not built:** any networking layer, scene highlighting, image generation (Phases 2–4). The rest of PRD 3.2 (a New/Reading/Finished status, book description, import via AirDrop or the share sheet) is deliberately deferred to the PRD's "Future: Library Additions" milestone, after Phase 4 (decided by the user). Don't pick these up unprompted.

### Architecture decisions log

Format: `- **YYYY-MM-DD — Decision.** Context, options considered, reasoning, and when to revisit.` Add new entries at the bottom.

- **2026-07-21 — Stay on the Readium Swift Toolkit for EPUB rendering.** While testing the reader, we hit a bug where EPUB content rendered but swipe/scroll gestures didn't move pages (in-page hyperlinks still navigated). We considered dropping Readium for a custom `WKWebView`-based renderer or a commercial SDK (PSPDFKit/Nutrient), but decided to keep Readium and fix the underlying bug instead — which has since been resolved; page-turning gestures now work. Reasoning: Readium is the only actively-maintained option (used in production by Thorium Reader, Palace, etc.) and already provides a `Decorator` API for highlighting text ranges with tap callbacks — exactly what the PRD's planned Phase 3 "tap-to-visualize scene" feature needs. A custom renderer would mean re-implementing EPUB parsing/pagination/TOC/locators from scratch with no community support. Revisit this only if a specific, well-understood Readium limitation blocks a real feature.

### Gotchas

- `xcrun simctl install` keeps the app's container and SwiftData store. Uninstall first for a clean-slate test, e.g. after changing how paths or models are stored.
- A SwiftData schema change (new or renamed model properties) can fail to load an existing store. Give new properties defaults or make them optional, or say plainly that a reinstall is needed.
- In the Simulator, two-finger trackpad scrolling doesn't reliably drive the paginated reader. Use click-drag-release swipes to test page turns.
- If an SPM build fails strangely, reset package caches or delete `~/Library/Developer/Xcode/DerivedData/storyveApp-*`.

## Python pipeline (root)

### Requires a local Ollama server

The pipeline posts to `OLLAMA_URL = "http://localhost:11434/api/generate"` (`config/constants.py`) with model `qwen2.5:7b` (`config/settings.py`). Ollama must be running locally with that model pulled before `python main.py` succeeds.

### Pipeline flow (`src/pipeline/generate_dataset.py`)

`main.py` processes every `.epub` and `.txt` in `data/raw_books/` (`load_books`). For each book, `process_book`:

1. Splits the book into chapters, each a list of `Paragraph`s:
   - **EPUB:** `extract_chapters` (`src/ingestion/epub_chapters.py`, see below). Paragraphs carry `href` and `css_selector`.
   - **Plain text:** `extract_txt_chapters` (`src/ingestion/txt_chapters.py`, see below). Paragraphs have no `href` or `css_selector`, since plain text has no HTML elements to point at.
2. `split_into_windows` (`src/preprocessing/chunker.py`) groups each chapter's paragraphs into windows of about `WINDOW_TOKENS` (estimated as words × 1.3). Windows break only between paragraphs, and each repeats the previous window's last `OVERLAP_PARAGRAPHS` paragraphs.
3. `process_window` sends each window to `scene_extraction_prompt` (`src/llm/prompts.py`) with paragraphs numbered `[P12]` and a running summary of the chapter so far.
   - The model returns `{"summary", "scenes": [...]}`.
   - Each scene has `start_paragraph`/`end_paragraph`, `continues_after` (still going at the window's last paragraph), and the description fields (characters with static/dynamic traits, setting, action, objects, mood, composition).
   - The model returns **paragraph numbers, never quoted text**, because small models paraphrase when asked to copy.
4. `call_llm` (`src/llm/client.py`) posts to Ollama with `format: "json"` and `num_ctx: CONTEXT_TOKENS` (Ollama's default context is far smaller).
5. `is_valid_scene` (`src/validation/validator.py`) requires integer paragraph numbers inside the window (start ≤ end), a non-empty `action` and a `setting` object. Characters may be empty.
6. `merge_scenes` (`src/pipeline/scenes.py`) combines, per chapter:
   - scenes from different windows whose ranges overlap (seen twice in the overlap)
   - a `continues_after` scene with the scene starting on the next paragraph (split by a window boundary)

   Overlapping scenes from the same window stay separate.
7. `scene_record` builds each record:
   - `scene_text` is copied from the book's paragraphs, so it matches exactly.
   - `locators` holds one Readium locator per paragraph: `href`, `locations.cssSelector`, `text.highlight`. It is empty for `.txt` books.
   - `extracted_scene` is the model's description.
   - `characters` holds the characters, enriched by `enrich_scene_characters`.
8. `enrich_scene_characters` tracks characters in `data/dataset/introduced_characters.jsonl`. A character's `static_traits` (age, body type, hair, etc.) are captured once, on first appearance, and reused afterwards, which keeps descriptions consistent. `dynamic_traits` (emotion, pose, action) are taken fresh every time. The file is shared across all books.
9. Records are appended to `data/dataset/scenes.jsonl`. `data/dataset/dataset.jsonl` holds output from the earlier `.txt`/300-word-chunk pipeline in a different format, and is no longer written.

### Plain-text chapter extraction (`src/ingestion/txt_chapters.py`)

`extract_txt_chapters(txt_path)` returns the same `Chapter`/`Paragraph` objects as `extract_chapters`.
- `clean_gutenberg_text` (`src/preprocessing/cleaner.py`) removes the Project Gutenberg header and footer, including the `*** START OF` line itself, but keeps line breaks.
- Paragraphs are blocks separated by blank lines, whitespace-collapsed. Gutenberg `[Illustration]` placeholders are dropped.
- A chapter starts at an unindented block of at most 3 lines whose first line begins `CHAPTER`, `BOOK` or `PART` plus a number or Roman numeral. This skips the indented lines of a Gutenberg contents list.
- Text before the first heading is dropped. A book with no headings becomes one chapter titled after the file.

### EPUB chapter extraction (`src/ingestion/epub_chapters.py`)

`extract_chapters(epub_path)` returns a list of `Chapter`s (`index`, `title`, `href`, `depth`, `paragraphs`, plus a `text` property) in reading order, using only the standard library.
- Chapters come from the EPUB 3 nav document, falling back to the EPUB 2 NCX, and then to one chapter per spine document.
- Several chapters in one file are split at their `#fragment` anchors.
- Front matter before the first TOC entry, non-linear spine items, scripts, styles and image alt text are excluded.
- Each paragraph is whitespace-collapsed (non-breaking spaces become normal spaces).
- Each `Paragraph` records `href` (its file) and `css_selector`, which selects the innermost block element its text starts in. The selector is `[id="…"]` when the element has an id, otherwise a `tag:nth-of-type(n)` path from the nearest ancestor with an id (or from `html`). Text split by `<br>` shares one element; the locator's text quote tells the parts apart.
- These locators haven't been tried in the app's Readium highlighting yet.

### Checkpointing and resumability

Progress is checkpointed per book in `data/checkpoints/<book_id>.json` after every window. The checkpoint holds:
- `last_completed_chapter_index`
- `in_progress`: the current chapter's index, its next window, the running summary, and the scenes found so far

A chapter's records are written, and `introduced_characters` saved, only after all its windows are done and merged. So `python main.py` can be interrupted and rerun without redoing finished windows. One gap: if a run dies after a chapter's records are appended but before the checkpoint is saved, that chapter's records are written again on resume. Books can be long, and runs are expected to be interrupted and resumed.

- ALWAYS keep the write-to-`.tmp`-then-`rename` pattern for checkpoint and character-tracking writes, so an interruption can't corrupt them.
- ALWAYS keep the per-window checkpoint cadence.
- `data/` holds inputs and generated output. Don't hand-edit `scenes.jsonl`, `dataset.jsonl`, `introduced_characters.jsonl` or checkpoints, and don't commit large generated data without asking.

There is no test suite for the pipeline. To check a change, run it on a small book with Ollama up, and inspect the new records and checkpoint.

## Code style

- **Comments explain *why*, never *what*.** Comment non-obvious constraints, invariants and workarounds, such as why paths are stored relative. Don't restate the code, add section-divider comments, or refer to how the code looked before.
- **Write for a reader at HEAD.** Code, comments, commit messages and PR descriptions shouldn't refer to this conversation, prompts or iteration history.
- **Use descriptive names.** No abbreviations like `pub` for `publication` or `loc` for `locator`.
- **Handle failures explicitly.** In Swift, prefer `guard`/`if let` and surfaced errors over force-unwraps (`!`) and `try!`. In Python, keep `try` blocks small and catch specific exceptions.

## Git and pull requests

- Commit, push or open a PR only when the user asks. Feature work happens on branches (currently `ui`); `main` is the PR target.
- Keep commits focused, with a message describing what changed and why. Don't amend or rebase commits that are already pushed.
- Don't commit secrets, `.DS_Store`, or machine-specific Xcode state (`xcuserdata/`) beyond what's already tracked.
