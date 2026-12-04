//
//  ReadingAppearanceView.swift
//  storyveApp
//

import SwiftUI

struct ReadingAppearanceView: View {
    @Binding var preferences: ReadingPreferences

    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            Form {
                Section("Theme") {
                    Picker("Theme", selection: $preferences.theme) {
                        ForEach(ReadingPreferences.Theme.allCases, id: \.self) { theme in
                            Text(theme.title).tag(theme)
                        }
                    }
                    .pickerStyle(.segmented)
                }

                Section("Text Size") {
                    HStack {
                        Button {
                            changeFontSize(by: -ReadingPreferences.fontSizeStep)
                        } label: {
                            Image(systemName: "textformat.size.smaller")
                        }
                        .accessibilityLabel("Decrease text size")
                        .disabled(preferences.fontSize <= ReadingPreferences.fontSizeRange.lowerBound)

                        Spacer()

                        Text(preferences.fontSize, format: .percent.precision(.fractionLength(0)))
                            .monospacedDigit()

                        Spacer()

                        Button {
                            changeFontSize(by: ReadingPreferences.fontSizeStep)
                        } label: {
                            Image(systemName: "textformat.size.larger")
                        }
                        .accessibilityLabel("Increase text size")
                        .disabled(preferences.fontSize >= ReadingPreferences.fontSizeRange.upperBound)
                    }
                    // Without this, a tap anywhere in the row triggers both buttons.
                    .buttonStyle(.borderless)
                }

                Section("Font") {
                    Picker("Font", selection: $preferences.fontFamily) {
                        ForEach(ReadingPreferences.FontFamily.allCases, id: \.self) { family in
                            Text(family.title).tag(family)
                        }
                    }
                    .pickerStyle(.segmented)
                }

                Section("Line Spacing") {
                    Picker("Line Spacing", selection: $preferences.lineSpacing) {
                        ForEach(ReadingPreferences.LineSpacing.allCases, id: \.self) { spacing in
                            Text(spacing.title).tag(spacing)
                        }
                    }
                    .pickerStyle(.segmented)
                }
            }
            .navigationTitle("Appearance")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Done") { dismiss() }
                }
            }
        }
        .preferredColorScheme(.dark)
    }

    private func changeFontSize(by delta: Double) {
        let step = ReadingPreferences.fontSizeStep
        let range = ReadingPreferences.fontSizeRange
        // Snap to the step so repeated taps don't accumulate floating-point drift.
        let snapped = ((preferences.fontSize + delta) / step).rounded() * step
        preferences.fontSize = min(max(snapped, range.lowerBound), range.upperBound)
    }
}

private extension ReadingPreferences.Theme {
    var title: String {
        switch self {
        case .light: "Light"
        case .dark: "Dark"
        case .sepia: "Sepia"
        }
    }
}

private extension ReadingPreferences.FontFamily {
    var title: String {
        switch self {
        case .original: "Original"
        case .serif: "Serif"
        case .sansSerif: "Sans"
        }
    }
}

private extension ReadingPreferences.LineSpacing {
    var title: String {
        switch self {
        case .original: "Original"
        case .compact: "Compact"
        case .normal: "Normal"
        case .relaxed: "Relaxed"
        }
    }
}
