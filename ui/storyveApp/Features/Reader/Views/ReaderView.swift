//
//  ReaderView.swift
//  storyveApp
//
//  Created by Ambica Bhatia on 11/05/26.
//

import SwiftUI
import SwiftData
import ReadiumShared

struct ReaderView: View {
    let book: Book

    @Environment(\.modelContext) private var modelContext
    @Query private var bookmarks: [Bookmark]

    @State private var publication: Publication?
    @State private var loadFailed = false
    @State private var navigationRequest: ReaderNavigationRequest?
    @State private var showingContents = false

    init(book: Book) {
        self.book = book
        let bookId = book.id
        _bookmarks = Query(filter: #Predicate<Bookmark> { $0.bookId == bookId })
    }

    private var currentBookmark: Bookmark? {
        guard let current = book.locatorJSON.flatMap({ try? Locator(jsonString: $0) }) else { return nil }
        return bookmarks.first { bookmark in
            guard let saved = try? Locator(jsonString: bookmark.locatorJSON) else { return false }
            return isSamePosition(saved, current)
        }
    }

    var body: some View {
        ZStack {
            Color.black
                .ignoresSafeArea()

            EPUBReaderContainer(
                book: book,
                navigationRequest: navigationRequest,
                onPublicationLoaded: { publication = $0 },
                onLoadFailed: { _ in loadFailed = true }
            )

            if loadFailed {
                ContentUnavailableView(
                    "Couldn't Open Book",
                    systemImage: "exclamationmark.triangle",
                    description: Text("This book's file may be missing or damaged.")
                )
                .environment(\.colorScheme, .dark)
            } else if publication == nil {
                ProgressView()
                    .tint(.white)
            }
        }
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            if publication != nil {
                ToolbarItem(placement: .topBarTrailing) {
                    Button {
                        showingContents = true
                    } label: {
                        Image(systemName: "list.bullet")
                    }
                }
                ToolbarItem(placement: .topBarTrailing) {
                    Button {
                        toggleBookmark()
                    } label: {
                        Image(systemName: currentBookmark != nil ? "bookmark.fill" : "bookmark")
                    }
                    .disabled(book.locatorJSON == nil)
                }
            }
        }
        .sheet(isPresented: $showingContents) {
            if let publication {
                ContentsView(book: book, publication: publication) { link in
                    navigationRequest = ReaderNavigationRequest(target: .link(link))
                    showingContents = false
                } onSelectLocator: { locator in
                    navigationRequest = ReaderNavigationRequest(target: .locator(locator))
                    showingContents = false
                }
            }
        }
    }

    /// Compares positions rather than serialized JSON: re-serializing a locator
    /// can reorder keys or add fields, so equal positions don't always produce
    /// equal strings.
    private func isSamePosition(_ lhs: Locator, _ rhs: Locator) -> Bool {
        guard lhs.href == rhs.href else { return false }
        switch (lhs.locations.progression, rhs.locations.progression) {
        case let (lhsProgression?, rhsProgression?):
            return abs(lhsProgression - rhsProgression) < 0.0001
        case (nil, nil):
            return true
        default:
            return false
        }
    }

    private func toggleBookmark() {
        guard let locatorJSON = book.locatorJSON else { return }
        if let existing = currentBookmark {
            modelContext.delete(existing)
        } else {
            let title = (try? Locator(jsonString: locatorJSON))?.title
            modelContext.insert(Bookmark(bookId: book.id, locatorJSON: locatorJSON, title: title))
        }
        try? modelContext.save()
    }
}
