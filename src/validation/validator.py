def _is_int(value):
    # bool is a subclass of int in Python, but true/false are not paragraph numbers.
    return isinstance(value, int) and not isinstance(value, bool)


def is_valid_scene(scene, paragraph_numbers):
    """Check one scene from the model against the paragraph numbers it was shown.

    Characters may be empty: a place with nobody in it is still a scene.
    """
    if not isinstance(scene, dict):
        return False

    start = scene.get("start_paragraph")
    end = scene.get("end_paragraph")
    if not (_is_int(start) and _is_int(end)):
        return False
    if start > end or start not in paragraph_numbers or end not in paragraph_numbers:
        return False

    action = scene.get("action")
    if not isinstance(action, str) or not action.strip():
        return False
    if not isinstance(scene.get("setting"), dict):
        return False
    if not isinstance(scene.get("characters", []), list):
        return False
    return True
