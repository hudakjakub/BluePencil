# Changelog

## 0.1.52

- Enlarge the Save icon on hover like the other toolbar icons. The arrow for save options stays in place.

## 0.1.51

- Choose a language from the menu on Home or in the editor. Blue Pencil switches immediately, remembers your choice and lets you switch back to the Windows setting.

## 0.1.50

- Enlarge the Open file icon and align Save with the other toolbar icons, keeping its dropdown arrow separate.

## 0.1.49

- Slide the document, Split PDF and converter settings in from the right. Return to Home or the previous screen from the left.
- Point the Back to document arrow to the right and respect the system preference for reduced motion.

## 0.1.48

- Use the same menu icon in the editor and on Home. Keep the active file name in the Windows title bar and remove it from the toolbars.
- Show the correct file name when splitting a different PDF while an edited document is open.

## 0.1.47

- Hide compression presets above the size of the selected PDF. Keep custom limits and lossless compression available for small files.

## 0.1.46

- Replace the default save location label with a folder button in Home tools. Show the path only when you choose a different folder.

## 0.1.45

- Center each tool icon and its label together on Home and in PDF Converter, including in maximized windows.

## 0.1.44

- Choose a file size limit in KB or MB when compressing a PDF. Blue Pencil suggests a limit based on the file size and shows the size before and after compression.
- Try lossless compression first. If the file is still too large, reduce image quality in steps while keeping text and links intact. A separate lossless option keeps image quality unchanged.

## 0.1.43

- Keep the app name in the window title and simplify the Home menu.
- Show six tools on Home. Opening one leaves the other column available. Group conversions under From PDF and To PDF.
- Open the page thumbnails as soon as you choose a file in Split PDF.

## 0.1.42

- Keep the dashed border around Edit PDF visible on all four sides at fractional Windows display scales, including while dragging a file.

## 0.1.41

- Drop a document on Edit PDF on the left, or expand a tool on the right to choose files and settings in place.
- Home tools save beside the source by default. Change the output folder before starting or drag the finished file or folder to another location.
- Show progress while a tool runs, followed by a completion check and a link to the output folder.
- Fix a crash when the last recent file was removed and the panel closed before the UI refreshed.

## 0.1.40

- Animate the transition between Home and the open document in both directions. The transition respects reduced motion and ends on the next interaction.

## 0.1.39

- Show the open draft first in Recently edited, even while a text change is still pending. Click it to continue with the same page, selection and undo history.

## 0.1.38

- Choose Word, PowerPoint or an image format in PDF Converter. Convert the open document with its latest edits or select files from Home.
- Arrange JPG and PNG images into a single PDF. Export each PDF page to a separate JPG or PNG with a choice of resolution.

## 0.1.37

- Match the original font automatically or choose an installed font for the entire text field. Keep a single undo step while adjusting the result.
- Preserve spaces, hyphens and column alignment when copying or editing text in common Windows fonts.

## 0.1.36

- Use the top-right × to return Home from the editor, Split PDF, tool options or the built-in print preview. The current PDF and unsaved edits stay open.

## 0.1.35

- Go Home without closing the current document. Return to the same draft with **Back to document** or Escape.
- Reopen recently saved PDFs from Home. Remove a single entry or clear the local list without deleting files.

## 0.1.34

- Split a PDF in a grid of page previews. Click the scissors between pages, leave out individual pages or save one PDF per page.
- Show the output file for each page and keep manual ranges in sync with the preview. Include unsaved edits without changing the original.

## 0.1.33

- Dim unavailable PDF tools as the document changes. Split needs at least two pages. Unlock requires a protected original, and PowerPoint input is available from the welcome screen.

## 0.1.32

- Adjust type one point at a time with the arrows next to the font size. The entire field and the page update immediately.
- Keep the requested size when there is room. If the text would overlap a neighbor or cross the page edge, keep the last valid preview.
- Let Undo and Redo work on the PDF when the text field has no typing history for that action.

## 0.1.31

- Open all eight PDF tools directly from the top-left application menu. Remove the extra button beside zoom.
- Choose between a regular PDF and a searchable PDF from the Save arrow.

## 0.1.30

- Keep the working Word template in the Store package and omit its redundant unpacked copy, which prevented MSIX creation.

## 0.1.29

- Merge PDFs in a chosen order, split files by page or range, and compress PDFs with optional image downsampling.
- Protect a copy with a password or save an unlocked copy with the required password.
- Export editable text to Word and page images to PowerPoint. Convert PPTX files to PDF using a local installation of PowerPoint or LibreOffice.
- Keep adjacent text and image edges intact when moving, resizing or deleting a selection. Improve Arabic and Hindi text shaping, search and copying.
- Put Find, searchable PDF export and document tools on the toolbar. Fit the welcome screen in all 32 languages.
- Register the Store app in Open with for PDF files, improve tile contrast and link to the privacy policy.

## 0.1.28

- Omit the local build path and debugging symbols from the Windows print component in release packages.

## 0.1.27

- Update the Windows executable, launcher, package entry point and project links to use Blue Pencil.
- Refresh the Microsoft Store descriptions and search terms in 32 languages.

## 0.1.26

- Use the Blue Pencil name in the editor, print window and all 32 interface languages.
- Use Blue Pencil – Easy PDF Editor for the Microsoft Store package. Existing settings and update paths are preserved.

## 0.1.25

- Document the GitHub Actions budget, artifact cleanup and release rules for future agents.

## 0.1.24

- Reserve portable builds for manual runs and release tags, and expire temporary build artifacts after one day.

## 0.1.23

- Add all 24 official EU interface languages and eight additional languages, with automatic selection from Windows language preferences.
- Preserve text when moving a selected area on a cropped, rotated PDF page.

## 0.1.22

- Add a Microsoft Store MSIX build and use Store-managed updates for packaged installations.

## 0.1.21

- Use the blue pencil logo and blue theme, with sharper Windows icons and a clearer title-bar logo.
- Simplify the text editor and open it when you drag to select text.
- Keep PDF text selectable and searchable when moving or resizing an area.
- Preserve the original right edge when replacing right-aligned prices and other text.

## 0.1.20

- Publish one portable Windows EXE and update it in place.
- Launch the Python app on Windows with `BluePencil.cmd`.
- Upgrading from v0.1.19 or earlier requires downloading the portable EXE once.

## 0.1.19

- Use the native Windows file dialogs for opening and saving documents.

## 0.1.18

- Document the proposed code signing policy and update privacy information.

## 0.1.17

- Present the project documentation, workflow labels and application screenshot in English.

## 0.1.16

- Integrate the latest PDF and OCR features with printing, update controls, and the reorganized project.

## 0.1.15

- Improve the GitHub project page with an application preview and a clearer CI/CD overview.

## 0.1.14

- Organize application modules, tests and documentation into dedicated folders.
- Refresh the project page and visualize the CI/CD workflow.

## 0.1.13

- Provide document preview in the Windows print dialog when the print host is available.

## 0.1.12

- Add a subtle border around the selected text preview.

## 0.1.11

- Show a navigable document preview before printing.

## 0.1.10

- Print documents with Ctrl+P and the system print dialog.
- Select multiple thumbnails to move, rotate, or delete pages in one undoable step.
- Save a searchable PDF with an invisible OCR layer for scanned pages.
- Replace the original PDF after confirmation, with verification and a check for external changes.
- Open PDFs with recoverable structural errors without changing the original file.
- Show Find in a compact top-right panel.
- Show one insertion marker per thumbnail gap and animate reordered thumbnails.
- Preserve the background by default when replacing text, with a white fill available as an option.
- Slide the text editor in from the right when a text edit is selected.

## 0.1.9

- Ask before downloading updates, show cancellable download progress and restart after installation.
- Explain when Windows security policy blocks the installer.
- Update the PDF engine to MuPDF 1.28.2 with the fix for CVE-2026-3308.
- Preserve replacement characters, vertical text direction, and links on duplicated pages.
- Add undoable page reordering, bounded undo history, and background OCR that survives Undo and Redo.
- Add document Find for text and scans, with one result per wrapped phrase and a notice for incomplete searches.
- Reuse unchanged thumbnails and test actual OCR in the packaged Windows app.

## 0.1.8

- Publish stable download names while retaining a compatible installer for older updaters.

## 0.1.7

- Create a ready-to-type text box with a single click.

## 0.1.6

- Allow signed PDFs after explicit confirmation that saving a copy invalidates signatures.

## 0.1.5

- Display the application in the system UI language where supported.

## 0.1.4

- Add standard keyboard shortcuts for saving and document zoom.

## 0.1.3

- Show move and resize cursors over the selected area and its handles.

## 0.1.2

- Preserve covered content when moving an area again and show the area while dragging.

## 0.1.1

- Allow removing the last page and adding a PDF to an empty document, with undo and redo.
- Replace the cover tool with a selectable, movable and resizable area.
- Preserve hidden PDF layers in previews and show the application version in the status bar.

## 0.1.0

- First public Windows release.
- Local PDF text editing, scanned-document OCR, text boxes and background covers.
- Continuous document scrolling, page thumbnails, page deletion, duplication and PDF insertion.
- Automatic edit previews, undo/redo and safe PDF-copy export.
- Consistent light theme and keyboard shortcuts.
- Portable EXE and per-user installer, built and tested by GitHub Actions.
- Background update checks and verified downloads from GitHub Releases, with saved-work protection before restart.
