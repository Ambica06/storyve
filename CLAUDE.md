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
| `/` (root) | **Python dataset-generation pipeline.** Offline tooling that runs public-domain books through a local LLM to extract "scenes" (characters, setting, action). The output is training/prototyping data for the planned AI image-generation feature. |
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

`main.py` processes every `.txt` file in `data/raw_books/`. For each book:

1. `clean_gutenberg_text` (`src/preprocessing/cleaner.py`) strips Project Gutenberg boilerplate outside the `*** START OF` / `*** END OF` markers and normalizes whitespace.
2. `split_into_chunks` (`src/preprocessing/chunker.py`) splits the text into ~300-word chunks.
3. Each chunk goes through `scene_extraction_prompt` (`src/llm/prompts.py`) to `call_llm` (`src/llm/client.py`). `call_llm` posts to Ollama and parses the JSON response; if the model wraps the JSON in prose, it falls back to the first `{...}` block.
4. `is_valid_scene` (`src/validation/validator.py`) requires non-empty `action`, `characters` and `setting`.
5. `enrich_scene_characters` tracks characters across chunks in `data/dataset/introduced_characters.jsonl`. A character's `static_traits` (age, body type, hair, etc.) are captured once, on first appearance, and reused afterwards; this is what keeps character descriptions consistent across generated scenes. `dynamic_traits` (emotion, pose, action) are re-extracted every time.
6. Valid records are appended to `data/dataset/dataset.jsonl`.

### EPUB chapter extraction (`src/ingestion/epub_chapters.py`)

`extract_chapters(epub_path)` returns a list of `Chapter`s (`index`, `title`, `href`, `depth`, `text`) in reading order, using only the standard library.
- Chapters come from the EPUB 3 nav document, falling back to the EPUB 2 NCX, and then to one chapter per spine document.
- Several chapters in one file are split at their `#fragment` anchors.
- Front matter before the first TOC entry, non-linear spine items, scripts, styles and image alt text are excluded.
- Each paragraph is whitespace-collapsed (non-breaking spaces become normal spaces), and paragraphs are joined by a blank line.

It is standalone: `main.py` and `process_book` still read Gutenberg `.txt` files and don't call it yet.

### Checkpointing and resumability

Progress is checkpointed per book in `data/checkpoints/<book_id>.json` (`last_completed_chunk_index`) after every chunk, so `python main.py` can be interrupted and rerun without reprocessing completed chunks or losing `introduced_characters` state. Books can be long, and runs are expected to be interrupted and resumed.

- ALWAYS keep the write-to-`.tmp`-then-`rename` pattern for checkpoint and character-tracking writes, so an interruption can't corrupt them.
- ALWAYS keep the per-chunk checkpoint cadence.
- `data/` holds inputs and generated output. Don't hand-edit `dataset.jsonl`, `introduced_characters.jsonl` or checkpoints, and don't commit large generated data without asking.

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
