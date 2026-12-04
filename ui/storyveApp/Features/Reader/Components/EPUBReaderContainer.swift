//
//  EPUBReaderContainer.swift
//  storyveApp
//
//  Created by Ambica Bhatia on 11/05/26.
//

import SwiftUI
import SwiftData
import ReadiumShared

/// A one-shot request to move the reader. Each request carries its own `id`, so
/// the container performs it exactly once no matter how often SwiftUI calls
/// `updateUIViewController`, and the caller never has to clear it.
struct ReaderNavigationRequest {
    enum Target {
        case link(ReadiumShared.Link)
        case locator(Locator)
    }

    let id = UUID()
    let target: Target
}

struct EPUBReaderContainer: UIViewControllerRepresentable {
    let book: Book
    let preferences: ReadingPreferences
    let navigationRequest: ReaderNavigationRequest?
    let onPublicationLoaded: (Publication) -> Void
    let onLoadFailed: (Error) -> Void

    @Environment(\.modelContext) private var modelContext

    final class Coordinator {
        var lastHandledRequestID: UUID?
    }

    func makeCoordinator() -> Coordinator {
        Coordinator()
    }

    func makeUIViewController(context: Context) -> EPUBViewController {
        let controller = EPUBViewController(book: book, modelContext: modelContext, preferences: preferences)
        controller.onPublicationLoaded = onPublicationLoaded
        controller.onLoadFailed = onLoadFailed
        return controller
    }

    func updateUIViewController(_ uiViewController: EPUBViewController, context: Context) {
        uiViewController.apply(preferences)

        guard let request = navigationRequest,
              request.id != context.coordinator.lastHandledRequestID
        else { return }

        context.coordinator.lastHandledRequestID = request.id

        switch request.target {
        case .link(let link):
            uiViewController.navigate(to: link)
        case .locator(let locator):
            uiViewController.navigate(to: locator)
        }
    }
}
