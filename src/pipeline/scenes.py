"""Turning raw per-window scenes into final, located scenes for a chapter."""

# Keys the pipeline adds to a scene, as opposed to the model's description of it.
RANGE_KEYS = ("start_paragraph", "end_paragraph", "continues_after", "window_index")


def merge_scenes(scenes):
    """Merge scenes found more than once, or split, by overlapping windows.

    `scenes` are the valid scenes of one chapter, each tagged with the
    `window_index` it came from. Two scenes are merged when:
    - they come from different windows and their paragraph ranges overlap
      (the same scene seen again in the overlap), or
    - the earlier one has `continues_after` and the later one starts on the
      very next paragraph (one scene cut by a window boundary).
    Overlapping scenes from the same window are kept apart: the model chose
    to describe them separately.
    """
    ordered = sorted(scenes, key=lambda scene: (scene["start_paragraph"], scene["end_paragraph"]))
    merged = []

    for scene in ordered:
        if merged:
            previous = merged[-1]
            overlaps = (
                scene["window_index"] != previous["window_index"]
                and scene["start_paragraph"] <= previous["end_paragraph"]
            )
            continues = (
                previous.get("continues_after")
                and scene["start_paragraph"] == previous["end_paragraph"] + 1
            )
            if overlaps or continues:
                merged[-1] = _combine(previous, scene)
                continue
        merged.append(scene)

    return merged


def _combine(first, second):
    """One scene spanning both ranges, described by whichever covered more of it."""
    def length(scene):
        return scene["end_paragraph"] - scene["start_paragraph"]

    combined = dict(first if length(first) >= length(second) else second)
    combined["start_paragraph"] = min(first["start_paragraph"], second["start_paragraph"])
    later = first if first["end_paragraph"] >= second["end_paragraph"] else second
    combined["end_paragraph"] = later["end_paragraph"]
    combined["continues_after"] = later.get("continues_after", False)
    combined["window_index"] = later["window_index"]
    return combined


def describe(scene):
    """The model's description of the scene, without the pipeline's range keys."""
    return {key: value for key, value in scene.items() if key not in RANGE_KEYS}


def build_locators(paragraphs):
    """Readium locators (as JSON-ready dicts) for a scene's paragraphs, one per paragraph.

    Readium resolves `locations.cssSelector` to the element and then finds
    `text.highlight` inside it, which pins down the exact range even when
    several paragraphs share one element (text split by <br>). Paragraphs
    from plain-text books have no element to point at and get no locator.
    """
    return [
        {
            "href": paragraph.href,
            "type": "application/xhtml+xml",
            "locations": {"cssSelector": paragraph.css_selector},
            "text": {"highlight": paragraph.text},
        }
        for paragraph in paragraphs
        if paragraph.href is not None
    ]
