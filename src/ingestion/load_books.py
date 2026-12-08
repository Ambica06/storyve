import os


def load_books(folder_path):
    """
    Return a list of (book_id, book_path) tuples for every .epub and .txt in `folder_path`.

    book_id is the filename (e.g. 'alice_in_wonderland.epub'), which is stable
    across runs and used for checkpointing.
    """
    books = []
    for file in sorted(os.listdir(folder_path)):
        if file.lower().endswith((".epub", ".txt")):
            books.append((file, os.path.join(folder_path, file)))
    return books
