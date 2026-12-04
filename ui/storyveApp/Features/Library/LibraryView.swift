import SwiftUI
import SwiftData
import UniformTypeIdentifiers

struct LibraryView: View {
    
    @Environment(\.modelContext)
    private var modelContext
    
    @Query(sort: \Book.createdAt, order: .reverse)
    private var books: [Book]
    
    @State private var showingImporter = false
    @State private var importErrorMessage: String?
    @State private var bookPendingDeletion: Book?
    @State private var showingDeleteError = false
    
    let columns = [
        GridItem(.flexible()),
        GridItem(.flexible())
    ]
    
    var body: some View {
        ZStack {
            
            Color.black
                .ignoresSafeArea()
            
            if books.isEmpty {
                
                emptyState
                
            } else {
                
                ScrollView {
                    
                    LazyVGrid(
                        columns: columns,
                        spacing: 28
                    ) {
                        
                        ForEach(books) { book in
                            NavigationLink {
                                ReaderView(book: book)
                            } label: {
                                BookCard(book: book)
                            }
                            .contextMenu {
                                Button(role: .destructive) {
                                    bookPendingDeletion = book
                                } label: {
                                    Label("Delete", systemImage: "trash")
                                }
                            }
                        }
                    }
                    .padding()
                }
            }
            
            importButton
        }
        .fileImporter(
            isPresented: $showingImporter,
            allowedContentTypes: [.epub]
        ) { result in

            handleImport(result)
        }
        .alert(
            "Couldn't Import Book",
            isPresented: Binding(
                get: { importErrorMessage != nil },
                set: { isPresented in
                    if !isPresented { importErrorMessage = nil }
                }
            )
        ) {
            Button("OK", role: .cancel) {}
        } message: {
            Text(importErrorMessage ?? "")
        }
        // An alert rather than a confirmationDialog: on iOS 26 the dialog shows as
        // a popover anchored to the book, which hides its Cancel button.
        .alert(
            "Delete \"\(bookPendingDeletion?.title ?? "")\"?",
            isPresented: Binding(
                get: { bookPendingDeletion != nil },
                set: { isPresented in
                    if !isPresented { bookPendingDeletion = nil }
                }
            ),
            presenting: bookPendingDeletion
        ) { book in
            Button("Cancel", role: .cancel) {}
            Button("Delete", role: .destructive) {
                delete(book)
            }
        } message: { _ in
            Text("The book, its reading position and its bookmarks will be removed from this device.")
        }
        .alert("Couldn't Delete Book", isPresented: $showingDeleteError) {
            Button("OK", role: .cancel) {}
        } message: {
            Text("Please try again.")
        }
    }
    
    // MARK: - Empty State
    
    private var emptyState: some View {
        
        VStack(spacing: 18) {
            
            Image(systemName: "books.vertical.fill")
                .font(.system(size: 60))
                .foregroundStyle(.white.opacity(0.7))
            
            Text("Your library is empty")
                .font(.title2.bold())
                .foregroundStyle(.white)
            
            Text("Import your first EPUB to begin.")
                .foregroundStyle(.gray)
        }
    }
    
    // MARK: - Import Button
    
    private var importButton: some View {
        
        VStack {
            
            Spacer()
            
            HStack {
                
                Spacer()
                
                Button {
                    showingImporter = true
                } label: {
                    
                    Image(systemName: "plus")
                        .font(.title2.bold())
                        .foregroundStyle(.black)
                        .frame(width: 62, height: 62)
                        .background(Color.white)
                        .clipShape(Circle())
                        .shadow(radius: 10)
                }
                .padding()
            }
        }
    }
    
    // MARK: - Handle Import
    
    private func handleImport(
        _ result: Result<URL, Error>
    ) {
        
        Task {
            
            do {
                
                let selectedFile = try result.get()
                
                let didAccess =
                    selectedFile.startAccessingSecurityScopedResource()
                
                defer {
                    if didAccess {
                        selectedFile.stopAccessingSecurityScopedResource()
                    }
                }
                
                let metadata =
                    try await EPUBService.shared.importEPUB(
                        from: selectedFile
                    )
                
                let book = Book(
                    title: metadata.title,
                    author: metadata.author,
                    epubPath: metadata.epubPath,
                    coverPath: metadata.coverPath
                )
                
                modelContext.insert(book)

                do {
                    try modelContext.save()
                } catch {
                    modelContext.delete(book)
                    try? EPUBService.shared.deleteBookFiles(epubPath: metadata.epubPath)
                    throw error
                }
                
            } catch {
                print("Import failed:", error)
                importErrorMessage = "This file may not be a valid EPUB. Please try a different book."
            }
        }
    }

    // MARK: - Delete Book

    private func delete(_ book: Book) {
        let bookId = book.id
        let epubPath = book.epubPath

        do {
            try modelContext.delete(model: Bookmark.self, where: #Predicate { $0.bookId == bookId })
            modelContext.delete(book)
            try modelContext.save()
        } catch {
            print("Delete failed:", error)
            modelContext.rollback()
            showingDeleteError = true
            return
        }

        // Files go only after the save succeeds, so a failed save never leaves
        // a Book pointing at missing files. Leftover files are harmless.
        do {
            try EPUBService.shared.deleteBookFiles(epubPath: epubPath)
        } catch {
            print("Failed to delete files for \(epubPath):", error)
        }
    }
}
