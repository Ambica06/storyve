//
//  ReadingPreferences+Readium.swift
//  storyveApp
//

internal import UIKit
import ReadiumNavigator

extension ReadingPreferences {
    /// Readium's page color for the current theme, used to paint everything
    /// around the page so the book fills the screen edge to edge.
    var pageBackgroundColor: UIColor {
        readiumTheme.backgroundColor.uiColor
    }

    var epubPreferences: EPUBPreferences {
        EPUBPreferences(
            fontFamily: readiumFontFamily,
            fontSize: fontSize,
            lineHeight: lineHeight,
            // Readium ignores lineHeight while the book's own styles are on, so
            // picking a spacing turns them off and "Original" keeps them.
            publisherStyles: lineSpacing == .original,
            theme: readiumTheme
        )
    }

    private var readiumTheme: ReadiumNavigator.Theme {
        switch theme {
        case .light: .light
        case .dark: .dark
        case .sepia: .sepia
        }
    }

    private var readiumFontFamily: ReadiumNavigator.FontFamily? {
        switch fontFamily {
        case .original: nil
        case .serif: .iowanOldStyle
        case .sansSerif: .helveticaNeue
        }
    }

    private var lineHeight: Double? {
        switch lineSpacing {
        case .original: nil
        case .compact: 1.2
        case .normal: 1.5
        case .relaxed: 1.8
        }
    }
}
