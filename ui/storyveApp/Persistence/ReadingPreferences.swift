//
//  ReadingPreferences.swift
//  storyveApp
//

import Foundation

/// App-wide appearance of book text, shared by every book. Applies only to the
/// book's content; the rest of the app stays dark.
struct ReadingPreferences: Codable, Equatable {
    enum Theme: String, Codable, CaseIterable {
        case light, dark, sepia
    }

    enum FontFamily: String, Codable, CaseIterable {
        /// The font the book's own stylesheet asks for.
        case original
        case serif
        case sansSerif
    }

    enum LineSpacing: String, Codable, CaseIterable {
        /// The spacing the book's own stylesheet asks for.
        case original
        case compact
        case normal
        case relaxed
    }

    /// Kept well inside Readium's supported 10%–500%: very large sizes break pagination.
    static let fontSizeRange: ClosedRange<Double> = 0.8...2.0
    static let fontSizeStep = 0.1

    var theme: Theme = .dark
    var fontSize: Double = 1.0
    var fontFamily: FontFamily = .original
    var lineSpacing: LineSpacing = .original
}

extension ReadingPreferences {
    private static let userDefaultsKey = "readingPreferences"

    /// Saved preferences, or the defaults if none are saved or they can't be decoded.
    static func load(from userDefaults: UserDefaults = .standard) -> ReadingPreferences {
        guard let data = userDefaults.data(forKey: userDefaultsKey),
              let preferences = try? JSONDecoder().decode(ReadingPreferences.self, from: data)
        else { return ReadingPreferences() }
        return preferences
    }

    func save(to userDefaults: UserDefaults = .standard) {
        guard let data = try? JSONEncoder().encode(self) else { return }
        userDefaults.set(data, forKey: Self.userDefaultsKey)
    }
}
