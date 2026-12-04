//
//  EPUBViewController.swift
//  storyveApp
//
//  Created by Ambica Bhatia on 11/05/26.
//

internal import UIKit
import SwiftData
import ReadiumShared
import ReadiumNavigator

final class EPUBViewController: UIViewController {
    private let book: Book
    private let modelContext: ModelContext
    private var navigator: EPUBNavigatorViewController?
    private var preferences: ReadingPreferences

    private(set) var publication: Publication?
    var onPublicationLoaded: ((Publication) -> Void)?
    var onLoadFailed: ((Error) -> Void)?

    init(book: Book, modelContext: ModelContext, preferences: ReadingPreferences) {
        self.book = book
        self.modelContext = modelContext
        self.preferences = preferences
        super.init(nibName: nil, bundle: nil)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = preferences.pageBackgroundColor
        openBook()
    }

    override func viewWillDisappear(_ animated: Bool) {
        super.viewWillDisappear(animated)
        if let locator = navigator?.currentLocation {
            persist(locator)
        }
    }

    private func openBook() {
        Task {
            do {
                let fileURL = EPUBService.shared.resolveBooksPath(book.epubPath)

                let publication = try await EPUBService.shared.openPublication(at: fileURL)

                // An unreadable saved position shouldn't stop the book opening; start from the beginning instead.
                let initialLocation = book.locatorJSON.flatMap { try? Locator(jsonString: $0) }

                let navigator = try EPUBNavigatorViewController(
                    publication: publication,
                    initialLocation: initialLocation,
                    config: .init(preferences: preferences.epubPreferences)
                )
                navigator.delegate = self
                self.navigator = navigator

                addChild(navigator)

                navigator.view.translatesAutoresizingMaskIntoConstraints = false
                view.addSubview(navigator.view)

                NSLayoutConstraint.activate([
                    navigator.view.leadingAnchor.constraint(equalTo: view.leadingAnchor),
                    navigator.view.trailingAnchor.constraint(equalTo: view.trailingAnchor),
                    navigator.view.topAnchor.constraint(equalTo: view.topAnchor),
                    navigator.view.bottomAnchor.constraint(equalTo: view.bottomAnchor)
                ])

                navigator.didMove(toParent: self)

                // Reported only once the navigator exists, so the reader's
                // toolbar can't issue navigation before there's anything to move.
                self.publication = publication
                onPublicationLoaded?(publication)
            } catch {
                print("Failed to open EPUB:", error)
                onLoadFailed?(error)
            }
        }
    }

    /// Applies new appearance settings. Before the navigator exists they're
    /// kept and used when it's created.
    func apply(_ preferences: ReadingPreferences) {
        guard preferences != self.preferences else { return }
        self.preferences = preferences
        view.backgroundColor = preferences.pageBackgroundColor
        navigator?.submitPreferences(preferences.epubPreferences)
    }

    func navigate(to link: Link) {
        Task { [weak self] in
            await self?.navigator?.go(to: link, options: NavigatorGoOptions(animated: false))
        }
    }

    func navigate(to locator: Locator) {
        Task { [weak self] in
            await self?.navigator?.go(to: locator, options: NavigatorGoOptions(animated: false))
        }
    }

    private func persist(_ locator: Locator) {
        book.locatorJSON = locator.jsonString
        book.progress = locator.locations.totalProgression ?? book.progress
        try? modelContext.save()
    }
}

extension EPUBViewController: EPUBNavigatorDelegate {
    func navigator(_ navigator: Navigator, locationDidChange locator: Locator) {
        persist(locator)
    }

    func navigator(_ navigator: Navigator, presentError error: NavigatorError) {
        print("Navigator error:", error)
    }
}
