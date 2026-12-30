# Using Blue Pencil

Open **☰ → Language** on Home or in the editor to change the interface language.
The change takes effect immediately and stays in place the next time you open Blue Pencil.
Choose **Use system language** to follow your Windows language preferences again.
This is the default. If none of your preferred languages are available, Blue Pencil uses English.

The interface supports all 24 official EU languages as well as Arabic,
Chinese (Simplified), Hindi, Indonesian, Japanese, Korean, Russian and Turkish.
OCR uses the languages installed in Windows.

## Home

Drop a PDF or picture on **Edit PDF** on the left to open the editor. Each of the six tools on the right opens in one column with its own file picker and settings. For multiple files, drag the list items into order. **Split PDF** opens the page thumbnails as soon as you pick a PDF.

By default Home saves the result beside the first input file. Click the folder icon to choose another location. Existing files are kept. Once the check mark appears, drag the result to copy it, click **Open folder**, or choose **Another file**. **×** or **Escape** closes the tool.

Click **×** at the top right of the editor toolbar to go Home. The same button in Split PDF, tool options and the built-in print preview leaves that tool without exporting or printing. Your PDF stays open. **Back to document** or **Escape** on Home returns to the same draft. Tools started from Home ask you to pick a file. Tools started in the editor work on the current document.

**Recently edited** shows your open draft first, marked **Unsaved changes**. Click it to continue editing. This entry lasts only for the current session. Save your changes before closing the app. The list also remembers the last ten local PDFs you saved, including new copies. Use **×** to remove one entry or **Clear list** to remove them all. Your files stay on disk.

## Edit a document

1. Open a PDF, JPG or PNG using the open button or by dragging a file into the window. The app asks what to do with unsaved changes before opening another document.
2. Click a text span or drag across the text you want to edit. The preview updates shortly after you stop typing. Choose a font size or use the arrows to change it one point at a time. The size applies immediately to the entire field, even when only part of the text is selected in the side panel. If the text does not fit, the page keeps the last valid version and the panel explains the problem.
3. Press **Delete** on the page to remove the selection. Press **Escape** to cancel the selection or active tool. The selection stays on its original page when you scroll.
4. Click the **T** tool to add a text box. Click once for a default-sized box or drag to choose its size, then start typing. Use the dashed rectangle tool to move, resize or delete an area. Press **Escape** to return to editing the text in its new position.
5. Text on scanned pages and photographs is recognized in the background. Check recognized text before saving.

**Automatic** shows the local font chosen for the selection. Hover over the list to see the name stored in the PDF. Blue Pencil matches that name and style to an installed TrueType font that allows editing and embedding. If it cannot find a match, it uses a similar family. New text boxes and scans start with Segoe UI. Choose another font to change the whole field. The next selection starts on Automatic again. Some scripts and missing characters use fallback fonts.

The left sidebar shows page thumbnails. Click a thumbnail to navigate, or use **Ctrl+click** and **Shift+click** to select multiple pages. Drag selected thumbnails to reorder them. The page management menu offers actions such as rotating, duplicating and deleting pages. Use the **+** card to append another PDF; it remains available even after deleting the last page.

Use **Ctrl+F** to find text across the document. Press **Enter** or **F3** for the next match, **Shift+F3** for the previous match, and **Escape** to close search. The app can also save a searchable PDF with an invisible text layer for scanned pages.

Save with **Ctrl+S** or **Ctrl+Shift+S**. The arrow beside **Save** lets you choose **Save PDF** or **Save as searchable PDF**. You may save a copy or confirm replacing the original PDF. If the original has changed on disk, save a copy or reopen it.

Print with the printer button or **Ctrl+P**. The system print dialog offers a preview and printer settings when the system print component is available; otherwise, the app uses a separate preview and standard print dialog.

Other shortcuts: **Ctrl+O** opens a file, **Ctrl+Z** undoes, **Ctrl+Y** or **Ctrl+Shift+Z** redoes, **Ctrl++** or **Ctrl+=** zooms in, **Ctrl+-** zooms out, and **Ctrl+0** fits the page width.

## PDF tools

Pick a tool on Home or use the menu at the top left of the editor. In the editor, tools use the current pages, including unsaved edits. Unavailable tools appear grey. Split requires at least two pages. Unlock works on the protected original. Outputs always use new names.

- In **PDF Converter**, choose **From PDF** to export to Word, PowerPoint, JPG or PNG. On Home, choose **To PDF** to turn pictures or a PowerPoint presentation into a PDF. All conversions run locally.
- **JPG to PDF** accepts JPG, JPEG and PNG files. Drag the thumbnails into order or use the arrows. Each picture becomes one page.
- **PDF to JPG** and **PDF to PNG** export numbered images into a new folder. Choose 96, 150 or 300 dpi. Large pages are scaled down to stay within 24 megapixels and 10,000 pixels per side.
- **Merge PDFs** lets you drag files into order or move them with the arrow buttons.
- **Split PDF** shows every page of the open document. Click the scissors after a page to start a new file, or click again to remove that cut. Click a page to leave it out or bring it back. Each thumbnail shows its output file number. **Save each page separately** adds every cut and **Reset** starts over. With the grid focused, use the arrow keys to navigate, Space to toggle a cut and Enter to toggle a page. You can also edit **Page ranges** directly. For example, `1–3, 5` creates two PDFs. Repeated or out-of-order ranges can be edited in the field. Choose **Split PDF** and a destination for the new folder, or press Escape to cancel.
- **Compress PDF** shows the current size. Choose a limit such as **Under 2 MB** or use **Custom limit** for a specific number of KB or MB. Blue Pencil first tries to shrink the file without changing the images. If needed, it reduces image quality in steps. Choose **Lossless** to keep image quality unchanged. If the PDF is already below the limit or cannot be made small enough, no new file is saved.
- **Lock PDF** saves a copy that needs a password to open. Keep the password somewhere safe. **Unlock PDF** saves a separate copy without a password. It requires a valid password and the owner's password for restricted documents.
- **PDF to Word** exports editable text and pictures to DOCX. Layout can change. Scans and pages with obscured text may appear as pictures.
- **PDF to PowerPoint** places an image of each page on its own PPTX slide. The text on these slides is part of the image.
- **PowerPoint to PDF** needs Microsoft PowerPoint or LibreOffice installed locally. Use a PPTX file without macros, embedded objects or linked resources.

## Updates

Microsoft Store installations receive updates through the Store.

In the standalone EXE, the application menu contains the current version, a manual update check and a switch for automatic checks. Checks occur on startup and every six hours. When an update is available, the app asks for consent before downloading it, shows progress, and verifies the size and SHA-256 reported by GitHub. Downloads can be cancelled.

You can defer an update. Before restarting, the app offers to save unfinished work. Cancelling that prompt also cancels the update. An update replaces the EXE in its current folder and starts the new version. The folder must be writable. Source runs offer a link to the release page.

If you are using a public release through v0.1.19, download the new portable EXE once to switch to in-place updates.

## Limitations

- Replacement text may use a different font from the original. For text over an image, select and remove the area, then add a text box.
- A covered area uses a single background color and may stand out on a photograph, gradient or pattern.
- OCR depends on the recognition languages installed in Windows. Straighten and crop scans or photographs before importing, and check recognized numbers.
- The app does not recalculate totals or taxes.
- If opening a PDF requires a password, the editor offers to save an unlocked copy. Digitally signed PDFs can be opened or inserted after confirmation. The editor does not verify signatures. Changes invalidate the original signature.
- Use the selection tool for visual edits only. It does not securely redact confidential information.
- Pages with unapplied redaction annotations cannot be edited.
