"""Application strings and Qt translations for the selected or system language."""
from functools import lru_cache
import json
from pathlib import Path
from unicodedata import normalize

from PySide6.QtCore import QLibraryInfo, QLocale, Qt, QTranslator


EN = {
    'Jazyk': 'Language',
    'Použiť jazyk systému': 'Use system language',
    'Domov': 'Home',
    'Naposledy upravené': 'Recently edited',
    'Späť k dokumentu': 'Back to document',
    'Vymazať zoznam': 'Clear list',
    'Tu sa zobrazia súbory, ktoré upravíte a uložíte.': 'Files you edit and save will appear here.',
    'Upraviť PDF': 'Edit PDF',
    'Sem presuňte PDF.': 'Drop a PDF here.',
    'Sem presuňte súbory PDF.': 'Drop PDFs here.',
    'Sem presuňte obrázky JPG alebo PNG.': 'Drop JPG or PNG images here.',
    'Sem presuňte prezentáciu PowerPoint.': 'Drop a PowerPoint presentation here.',
    'Priečinok výstupu': 'Output folder',
    'Zmeniť priečinok': 'Change folder',
    'Otvoriť priečinok': 'Open folder',
    'Potiahnutím skopírujete výsledok.': 'Drag to copy the result.',
    'Ďalší súbor': 'Another file',
    'Vybrať súbory': 'Choose files',
    'Späť': 'Back',
    'Hotovo': 'Done',
    'Uložiť ako prehľadávateľné PDF…': 'Save as searchable PDF…',
    'Uložiť PDF': 'Save PDF',
    'Uložiť PDF (Ctrl+S alebo Ctrl+Shift+S)': 'Save PDF (Ctrl+S or Ctrl+Shift+S)',
    'Uložiť zmeny do PDF?': 'Save changes to PDF?',
    'Nahradiť pôvodné PDF?': 'Replace the original PDF?',
    'Nahradiť pôvodný súbor {filename} upraveným PDF?': 'Replace the original file {filename} with the edited PDF?',
    'Pôvodné PDF sa na disku zmenilo. Uložte kópiu alebo súbor znova otvorte.': 'The original PDF changed on disk. Save a copy or reopen the file.',
    'Niektorý rozpoznaný text sa nepodarilo uložiť ako prehľadávateľný text.': 'Some recognized text could not be saved as searchable text.',
    'Pripravujem prehľadávateľné PDF…': 'Preparing searchable PDF…',
    'Zrušiť': 'Cancel',
    'Stranu {page} sa nepodarilo prehľadať. {error}': 'Could not recognize text on page {page}. {error}',
    'Odstrániť vybrané strany': 'Delete selected pages',
    'Presunúť vybrané strany vyššie': 'Move selected pages up',
    'Presunúť vybrané strany nižšie': 'Move selected pages down',
    'Otočiť vybrané strany doľava': 'Rotate selected pages left',
    'Otočiť vybrané strany doprava': 'Rotate selected pages right',
    'Strany boli presunuté. Presun vrátite pomocou Ctrl+Z.': 'Pages moved. Press Ctrl+Z to undo.',
    'Strany boli odstránené. Obnovíte ich pomocou Ctrl+Z.': 'Pages deleted. Press Ctrl+Z to restore them.',
    'Tento dokument obsahuje digitálny podpis. Aplikácia neoveruje jeho platnosť. Uložením upraveného PDF alebo vložením strán sa podpis zneplatní. Chcete pokračovať?': 'This document contains a digital signature. The app does not verify its validity. Saving the edited PDF or inserting pages invalidates the signature. Continue?',
    'Niektoré strany sa nepodarilo prehľadať': 'Some pages could not be searched',
    'Niektoré znaky v náhradnom texte nemožno zobraziť.': 'Some characters in the replacement text cannot be rendered.',
    'Pôvodný text sa nepodarilo bezpečne odstrániť.': 'The original text could not be removed safely.',
    'Presunúť stranu vyššie': 'Move page up',
    'Presunúť stranu nižšie': 'Move page down',
    'Strana bola presunutá. Presun vrátite pomocou Ctrl+Z.': 'Page moved. Press Ctrl+Z to undo.',
    'Text v tomto uhle nemožno upraviť priamo.': 'Text at this angle cannot be edited directly.',
    'Hľadať v dokumente': 'Find in document',
    'Predchádzajúci výsledok': 'Previous match',
    'Ďalší výsledok': 'Next match',
    'Zavrieť hľadanie': 'Close Find',
    'Hľadám…': 'Searching…',
    'Žiadne výsledky': 'No matches',
    'Strana PDF. Kliknutím alebo ťahaním vyberte text na úpravu.': 'PDF page. Click or drag to select text for editing.',
    'Pridať PDF na koniec — kliknite alebo sem pretiahnite PDF': 'Append PDF — click or drop a PDF here',
    'Pridať PDF na koniec dokumentu': 'Append PDF to document',
    'Ponuka aplikácie {name}': '{name} application menu',
    'O aplikácii…': 'About…',
    'Skontrolovať aktualizácie…': 'Check for updates…',
    'Automatická kontrola aktualizácií': 'Automatic update checks',
    'PDF, JPG alebo PNG': 'PDF, JPG or PNG',
    'Automatické aktualizácie': 'Automatic updates',
    'Otvoriť súbor (Ctrl+O)': 'Open file (Ctrl+O)',
    'Uložiť kópiu (Ctrl+S alebo Ctrl+Shift+S)': 'Save a copy (Ctrl+S or Ctrl+Shift+S)',
    'Tlačiť (Ctrl+P)': 'Print (Ctrl+P)',
    'Náhľad tlače': 'Print preview',
    'Tlačiť…': 'Print…',
    'Vybraný rozsah strán nemožno vytlačiť.': 'The selected page range cannot be printed.',
    'Tlačiareň sa nepodarilo spustiť.': 'Could not start the printer.',
    'Systémový tlačový dialóg sa nepodarilo spustiť.': 'Could not start the Windows print dialog.',
    'Systémovú tlač sa nepodarilo dokončiť.': 'Could not complete the Windows print job.',
    'Tlač strany zlyhala.': 'Could not print the page.',
    'Tlač sa nepodarilo dokončiť.': 'Could not finish printing.',
    'Tlačová úloha bola odoslaná.': 'The print job was submitted.',
    'Späť (Ctrl+Z)': 'Undo (Ctrl+Z)',
    'Dopredu (Ctrl+Y)': 'Redo (Ctrl+Y)',
    'Predchádzajúca strana': 'Previous page',
    'Nasledujúca strana': 'Next page',
    'Spravovať strany': 'Manage pages',
    'Duplikovať aktuálnu stranu': 'Duplicate current page',
    'Odstrániť aktuálnu stranu': 'Delete current page',
    'Vložiť PDF za aktuálnu stranu…': 'Insert PDF after current page…',
    'Pridať textové pole': 'Add text box',
    'Vybrať oblasť': 'Select area',
    'Oddialiť (Ctrl+-)': 'Zoom out (Ctrl+-)',
    'Zväčšenie dokumentu': 'Document zoom',
    'Priblížiť (Ctrl++ alebo Ctrl+=)': 'Zoom in (Ctrl++ or Ctrl+=)',
    'Na šírku (Ctrl+0)': 'Fit width (Ctrl+0)',
    'Upraviť text': 'Edit text',
    'Zrušiť výber (Escape)': 'Cancel selection (Escape)',
    'Zväčšený náhľad vybraného textu': 'Magnified preview of selected text',
    'Náhradný text': 'Replacement text',
    'Text na vloženie': 'Text to add',
    'Maximálna veľkosť písma': 'Maximum font size',
    'Písmo': 'Font',
    'Automaticky': 'Automatic',
    'Pôvodné písmo: {font}': 'Original font: {font}',
    'Veľkosť písma': 'Font size',
    'Biely podklad': 'White background',
    'Biely podklad pod nahradeným textom': 'White background behind replacement text',
    'Náhľady strán': 'Page thumbnails',
    'Otvorte PDF alebo obrázok': 'Open a PDF or image',
    'Sem presuňte súbor PDF, JPG alebo PNG.': 'Drop a PDF, JPG or PNG here.',
    'Vybrať súbor': 'Select file',
    'Dokumenty zostávajú v počítači.': 'Your documents stay on this PC.',
    'Akciu sa nepodarilo dokončiť': 'Could not complete the action',
    'Neuložené zmeny': 'Unsaved changes',
    'Uložiť zmeny do novej PDF kópie?': 'Save changes to a new PDF copy?',
    'Otvoriť súbor': 'Open file',
    'Dokumenty (*.pdf *.jpg *.jpeg *.png)': 'Documents (*.pdf *.jpg *.jpeg *.png)',
    'Duplikovať stranu': 'Duplicate page',
    'Odstrániť stranu': 'Delete page',
    'Strana bola odstránená. Obnovíte ju pomocou Ctrl+Z.': 'Page deleted. Press Ctrl+Z to restore it.',
    'Kópia strany bola vložená za pôvodnú stranu.': 'A copy was inserted after the original page.',
    'Vložiť PDF za aktuálnu stranu': 'Insert PDF after current page',
    'Strany z PDF boli vložené. Výsledok uložte ako PDF.': 'PDF pages inserted. Save the result as a PDF.',
    'Kliknutím vložte textové pole alebo ho nakreslite ťahaním myši.': 'Click to insert a text box or drag to draw one.',
    'Kliknite na text, ktorý chcete upraviť.': 'Click the text you want to edit.',
    'Označte oblasť. Presuňte ju, zmeňte jej veľkosť alebo ju odstráňte klávesom Delete.': 'Select an area. Move or resize it, or press Delete to remove it.',
    'Oblasť presuňte, zmeňte jej veľkosť alebo ju odstráňte klávesom Delete.': 'Move or resize the area, or press Delete to remove it.',
    'Oblasť bola upravená. Klávesom Esc sa vrátite k úprave textu.': 'Area updated. Press Esc to return to text editing.',
    'Výber aj aktívny nástroj boli zrušené.': 'Selection and active tool cleared.',
    'Skontrolujte náhľad. Zmeny uložíte cez Ctrl+S.': 'Check the preview. Press Ctrl+S to save.',
    'Výber bol vymazaný. Vymazanie vrátite tlačidlom Späť alebo Ctrl+Z.': 'Selection deleted. Use Undo or Ctrl+Z to restore it.',
    'Posledná zmena bola vrátená späť.': 'Last change undone.',
    'Zmena bola znovu vykonaná.': 'Change redone.',
    'Uložiť novú PDF kópiu': 'Save a new PDF copy',
    'upravene': 'edited',
    'Rozpoznávam text tejto strany pomocou Windows OCR…': 'Recognizing text on this page using Windows OCR…',
    'Kontrolujú sa aktualizácie…': 'Checking for updates…',
    'Sťahuje sa aktualizácia…': 'Downloading update…',
    'Zrušiť': 'Cancel',
    'Je dostupná aktualizácia {version}.': 'Update {version} is available.',
    'Aktualizácie': 'Updates',
    'Nová verzia': 'New version',
    'Aktualizáciu sa nepodarilo overiť alebo stiahnuť. Skontrolujte pripojenie a skúste to znova.': 'The update could not be verified or downloaded. Check your connection and try again.',
    'Použiť aktualizáciu…': 'Apply update…',
    'Aktualizácia je pripravená': 'Update ready',
    'Overuje sa aktualizácia…': 'Verifying update…',
    'Aktualizácia': 'Update',
    'Bezpečnostná politika Windows zablokovala aktualizáciu. Obráťte sa na správcu počítača.': 'A Windows security policy blocked the update. Contact your computer administrator.',
    'Rozpoznávanie textu': 'Text recognition',
    'Počkajte na dokončenie rozpoznávania textu.': 'Wait for text recognition to finish.',
    'Text sa rozpozná automaticky. Môžete tiež pridať textové pole alebo vybrať oblasť.': 'Text recognition starts automatically. You can also add a text box or select an area.',
    'PDF je chránené heslom. Otvorte odomknutú kópiu.': 'The PDF is password protected. Open an unlocked copy.',
    'PDF je poškodené. Skúste ho znova exportovať.': 'The PDF is damaged. Try exporting it again.',
    'Štruktúra PDF bola obnovená. Pred uložením skontrolujte strany.': 'The PDF structure was recovered. Review the pages before saving.',
    'Toto PDF má zakázané úpravy.': 'This PDF does not permit editing.',
    'Digitálne podpísané PDF nie je možné upraviť bez zneplatnenia podpisu.': 'A digitally signed PDF cannot be edited without invalidating its signature.',
    'Digitálne podpísané PDF': 'Digitally signed PDF',
    'Tento dokument obsahuje digitálny podpis. Aplikácia neoveruje jeho platnosť. Uložením kópie alebo vložením strán sa podpis zneplatní. Pôvodný súbor zostane nezmenený. Chcete pokračovať?': 'This document contains a digital signature. The application does not verify its validity. Saving a copy or inserting its pages will invalidate the signature. The original file will remain unchanged. Do you want to continue?',
    'Toto PDF obsahuje digitálny podpis.': 'This PDF contains a digital signature.',
    'Vyberte PDF alebo obrázok vo formáte JPG či PNG.': 'Choose a PDF, JPG or PNG file.',
    'Dokument nemá žiadnu stranu.': 'The document has no pages.',
    'Vyberte platnú stranu.': 'Select a valid page.',
    'Na vloženie ďalších strán vyberte PDF súbor.': 'Choose a PDF file to insert pages.',
    'Označte oblasť vnútri strany.': 'Select an area inside the page.',
    'Zadajte platný text a veľkosť písma.': 'Enter valid text and font size.',
    'Okraj oblasti zasahuje do susedného textu. Označte celý text alebo zmenšite oblasť.': 'The area overlaps neighboring text. Select the entire text or reduce the area.',
    'Text sa nezmestí do oblasti. Zmenšite písmo alebo označte väčšiu oblasť.': 'The text does not fit. Reduce the font size or select a larger area.',
    'Originál sa neprepisuje. Vyberte nový názov PDF.': 'The original cannot be overwritten. Choose a new PDF name.',
    'Tento súbor už existuje. Vyberte nový názov PDF.': 'This file already exists. Choose a new PDF name.',
    'Uložené PDF sa nepodarilo overiť.': 'The saved PDF could not be verified.',
    'Výber už nie je aktuálny. Označte text znova.': 'The selection is no longer current. Select the text again.',
    'Najprv označte text, ktorý chcete vymazať.': 'Select the text you want to delete first.',
    'Predchádzajúcu úpravu už nemožno aktualizovať.': 'The previous edit can no longer be updated.',
    'Strana obsahuje existujúce redakcie. Pred úpravou ich odstráňte alebo použite inú kópiu.': 'This page contains existing redactions. Remove them before editing or use another copy.',
    'Text nad obrázkom sa nedá priamo upraviť. Nový text pridáte nástrojom T.': 'Text over an image can’t be edited directly. Use the T tool to add new text.',
    'Nie je nainštalovaný žiadny jazyk pre Windows OCR. Nainštalujte jazykový balík s rozpoznávaním textu v nastaveniach Windows.': 'No Windows OCR language is installed. Install a language pack with text recognition in Windows settings.',
    'Windows OCR vrátilo neplatný výsledok.': 'Windows OCR returned an invalid result.',
    'Strana {page} z {count}': 'Page {page} of {count}',
    'Strana {page} z {count}. Kliknutím alebo ťahaním vyberte text na úpravu. Kláves Delete vymaže výber.': 'Page {page} of {count}. Click or drag to select text for editing. Press Delete to remove the selection.',
    'Uložené: {filename}': 'Saved: {filename}',
    'Počet rozpoznaných oblastí je {count}. Pred uložením skontrolujte text.': 'Text areas found: {count}. Check the text before saving.',
    'Automatické rozpoznanie textu zlyhalo: {message}': 'Automatic text recognition failed: {message}',
    'Nepodarilo sa spustiť Windows OCR: {error}': 'Could not start Windows OCR: {error}',
    'Windows OCR zlyhalo: {error}': 'Windows OCR failed: {error}',
    'O aplikácii {name}': 'About {name}',
    '<b>{name} {version}</b><p>Editor PDF pre Windows.</p><p>Copyright © 2026 hudakjakub a prispievatelia.<br>GNU AGPL v3. Bez záruky. Program môžete upravovať a ďalej šíriť podľa licencie.</p><p><a href="{url}/tree/{ref}">Zdrojový kód</a> · <a href="{url}/blob/{ref}/LICENSE">Licencia</a></p>': '<b>{name} {version}</b><p>PDF editor for Windows.</p><p>Copyright © 2026 hudakjakub and contributors.<br>GNU AGPL v3. No warranty. You may modify and redistribute this program under the license.</p><p><a href="{url}/tree/{ref}">Source code</a> · <a href="{url}/blob/{ref}/LICENSE">License</a></p>',
    '{name} {version} je aktuálna verzia.': '{name} {version} is up to date.',
    'Je dostupná verzia {version}. Otvoriť stránku vydania?': 'Version {version} is available. Open the release page?',
    'Aktualizovať prenosnú aplikáciu {name} na verziu {version} a reštartovať ju? Súbor EXE sa nahradí na pôvodnom mieste. Pred reštartom budete môcť uložiť rozpracované PDF.': 'Update portable {name} to version {version} and restart? The EXE will be replaced in its current folder. You can save your work before restarting.',
    'Prenosnú aktualizáciu sa nepodarilo spustiť. Skúste ju znova.': 'The portable update could not be started. Try the update again.',
    'Spracovanie dokumentov a súkromie…': 'Document processing and privacy…',
    'Vybraná oblasť pretína text. Označte celý text alebo posuňte okraj výberu.': 'The selection cuts through text. Select the full text or move the edge of the selection.',
    'Nástroje PDF': 'PDF tools',
    'Spojiť PDF': 'Merge PDFs',
    'Rozdeliť PDF': 'Split PDF',
    'Komprimovať PDF': 'Compress PDF',
    'Prevodník PDF': 'PDF Converter',
    'JPG do PDF': 'JPG to PDF',
    'PDF do JPG': 'PDF to JPG',
    'Každá strana sa uloží ako samostatný obrázok JPG.': 'Each page is saved as a separate JPG image.',
    'Potiahnutím zmeňte poradie obrázkov. Každý obrázok bude na samostatnej strane.': 'Drag to reorder the images. Each image gets its own page.',
    'Rozlíšenie': 'Resolution',
    'Obrázky (*.jpg *.jpeg *.png)': 'Images (*.jpg *.jpeg *.png)',
    'Na konverziu vyberte obrázok JPG alebo PNG.': 'Choose a JPG or PNG image to convert.',
    'Vyberte formát': 'Choose a format',
    'Z PDF': 'From PDF',
    'Do PDF': 'To PDF',
    'Zmeniť formát': 'Change format',
    'PDF do PNG': 'PDF to PNG',
    'Každá strana sa uloží ako samostatný obrázok PNG.': 'Each page is saved as a separate PNG image.',
    'PDF do Wordu': 'PDF to Word',
    'PDF do PowerPointu': 'PDF to PowerPoint',
    'PowerPoint do PDF': 'PowerPoint to PDF',
    'Zamknúť PDF': 'Lock PDF',
    'Odomknúť PDF': 'Unlock PDF',
    'Nové heslo': 'New password',
    'Zopakujte heslo': 'Confirm password',
    'Heslá sa nezhodujú.': 'The passwords do not match.',
    'Zadajte heslo k PDF': 'Enter the PDF password',
    'Nesprávne heslo.': 'Incorrect password.',
    'Tento súbor nie je chránený heslom.': 'This file is not password protected.',
    'Vyžaduje sa PowerPoint alebo LibreOffice.': 'Requires PowerPoint or LibreOffice.',
    'Každá strana sa uloží ako obrázok na samostatnej snímke.': 'Each page becomes an image on its own slide.',
    'Text môžete upraviť. Rozloženie sa môže zmeniť.': 'You can edit the text. The layout may change.',
    'Každú stranu uložiť zvlášť': 'Save each page separately',
    'Strany (napr. 1–3, 5)': 'Pages (e.g. 1–3, 5)',
    'Kliknutím na nožnice rozdelíte PDF. Kliknutím na stranu ju vynecháte alebo vrátite.': 'Click the scissors to split the PDF. Click a page to exclude it or bring it back.',
    'Obnoviť': 'Reset',
    'Rozsahy strán': 'Page ranges',
    'Počet súborov: {count}': 'Files: {count}',
    'Rozdeliť za stranou {page}': 'Split after page {page}',
    'Zrušiť rozdelenie za stranou {page}': 'Remove split after page {page}',
    'Vynechať stranu {page}': 'Exclude page {page}',
    'Vrátiť stranu {page}': 'Include page {page}',
    'Vynechaná': 'Excluded',
    'Rozdelenie upravíte v poli Rozsahy strán.': 'Edit this split in the Page ranges field.',
    'Na rozdelenie vyberte PDF s aspoň dvoma stranami.': 'Choose a PDF with at least two pages to split it.',
    'Pridať súbory': 'Add files',
    'Uložené do {path}': 'Saved to {path}',
    'Vyberte aspoň dva súbory PDF.': 'Select at least two PDF files.',
    'Heslo môže mať najviac 40 znakov.': 'Use at most 40 characters for the password.',
    'Spracúvam…': 'Working…',
    'Cieľová veľkosť': 'Target size',
    'Zmenšiť PDF': 'Reduce file size',
    'Bez straty kvality': 'Lossless',
    'Vlastný limit': 'Custom limit',
    'Veľkosť súboru: {size}': 'File size: {size}',
    'PDF je už menšie ako zvolený limit.': 'This PDF is already below the size limit.',
    'Tento limit sa nepodarilo dosiahnuť. Skúste väčšiu veľkosť.': 'We couldn’t make the PDF that small. Try a higher limit.',
    'Obrázky môžu stratiť časť detailov.': 'Images may lose some detail.',
    'Menej ako {size}': 'Under {size}',
    'Pôvodne {before} · Teraz {after}': 'Was {before} · Now {after}',
    'Zmenšiť aj veľké obrázky (150 dpi)': 'Also downsample large images (150 dpi)',
    'Táto operácia vyžaduje heslo vlastníka PDF.': 'This operation requires the PDF owner password.',
    'Súbor sa už nedá viac zmenšiť.': 'This file could not be made smaller.',
    'Odstrániť zo zoznamu': 'Remove from list',
    'Skontrolujte súbor a skúste to znova.': 'Check the file and try again.',
    'Uložiť bez hesla': 'Save without a password',
}


LOCALES = Path(__file__).with_name('locales')
LANGUAGES = {'en', 'sk'} | {path.stem for path in LOCALES.glob('*.json')}
LANGUAGE_SETTING = 'ui/language'
_preference = ''
QT_CATALOGS = {'pt': 'pt_BR', 'zh': 'zh_CN'}

# Qt does not ship a base catalog for these languages. Translate the native
# widget strings used by our dialogs and text fields as well.
QT_WIDGET_STRINGS = {
    'el': {
        'OK': 'Εντάξει', 'Save': 'Αποθήκευση', 'Cancel': 'Ακύρωση', 'Discard': 'Απόρριψη',
        'Yes': 'Ναι', 'No': 'Όχι', 'Open': 'Άνοιγμα', 'Close': 'Κλείσιμο', 'Apply': 'Εφαρμογή',
        'Help': 'Βοήθεια', 'Undo': 'Αναίρεση', 'Redo': 'Επανάληψη', 'Cut': 'Αποκοπή',
        'Copy': 'Αντιγραφή', 'Paste': 'Επικόλληση', 'Delete': 'Διαγραφή', 'Select All': 'Επιλογή όλων',
    },
    'et': {
        'OK': 'OK', 'Save': 'Salvesta', 'Cancel': 'Loobu', 'Discard': 'Hülga',
        'Yes': 'Jah', 'No': 'Ei', 'Open': 'Ava', 'Close': 'Sulge', 'Apply': 'Rakenda',
        'Help': 'Abi', 'Undo': 'Võta tagasi', 'Redo': 'Tee uuesti', 'Cut': 'Lõika',
        'Copy': 'Kopeeri', 'Paste': 'Kleebi', 'Delete': 'Kustuta', 'Select All': 'Vali kõik',
    },
    'ga': {
        'OK': 'Ceart go leor', 'Save': 'Sábháil', 'Cancel': 'Cealaigh', 'Discard': 'Caith amach',
        'Yes': 'Tá', 'No': 'Níl', 'Open': 'Oscail', 'Close': 'Dún', 'Apply': 'Cuir i bhfeidhm',
        'Help': 'Cabhair', 'Undo': 'Cealaigh', 'Redo': 'Athdhéan', 'Cut': 'Gearr',
        'Copy': 'Cóipeáil', 'Paste': 'Greamaigh', 'Delete': 'Scrios', 'Select All': 'Roghnaigh uile',
    },
    'hi': {
        'OK': 'ठीक है', 'Save': 'सहेजें', 'Cancel': 'रद्द करें',
        'Discard': 'बदलाव छोड़ें', 'Yes': 'हाँ', 'No': 'नहीं', 'Open': 'खोलें',
        'Close': 'बंद करें', 'Apply': 'लागू करें', 'Help': 'सहायता',
        'Undo': 'पूर्ववत करें', 'Redo': 'फिर से करें', 'Cut': 'काटें',
        'Copy': 'कॉपी करें', 'Paste': 'पेस्ट करें', 'Delete': 'हटाएँ',
        'Select All': 'सभी चुनें',
    },
    'id': {
        'OK': 'OK', 'Save': 'Simpan', 'Cancel': 'Batal', 'Discard': 'Buang perubahan',
        'Yes': 'Ya', 'No': 'Tidak', 'Open': 'Buka', 'Close': 'Tutup',
        'Apply': 'Terapkan', 'Help': 'Bantuan', 'Undo': 'Urungkan',
        'Redo': 'Ulangi', 'Cut': 'Potong', 'Copy': 'Salin', 'Paste': 'Tempel',
        'Delete': 'Hapus', 'Select All': 'Pilih semua',
    },
    'lt': {
        'OK': 'Gerai', 'Save': 'Išsaugoti', 'Cancel': 'Atšaukti', 'Discard': 'Atmesti',
        'Yes': 'Taip', 'No': 'Ne', 'Open': 'Atverti', 'Close': 'Užverti', 'Apply': 'Taikyti',
        'Help': 'Pagalba', 'Undo': 'Atšaukti veiksmą', 'Redo': 'Pakartoti', 'Cut': 'Iškirpti',
        'Copy': 'Kopijuoti', 'Paste': 'Įklijuoti', 'Delete': 'Pašalinti', 'Select All': 'Pasirinkti viską',
    },
    'mt': {
        'OK': 'OK', 'Save': 'Issejvja', 'Cancel': 'Ikkanċella', 'Discard': 'Armi',
        'Yes': 'Iva', 'No': 'Le', 'Open': 'Iftaħ', 'Close': 'Agħlaq', 'Apply': 'Applika',
        'Help': 'Għajnuna', 'Undo': 'Ħassar l-aħħar azzjoni', 'Redo': 'Erġa’ agħmel', 'Cut': 'Aqta’',
        'Copy': 'Ikkopja', 'Paste': 'Waħħal', 'Delete': 'Ħassar', 'Select All': 'Agħżel kollox',
    },
    'ro': {
        'OK': 'OK', 'Save': 'Salvează', 'Cancel': 'Anulează', 'Discard': 'Renunță',
        'Yes': 'Da', 'No': 'Nu', 'Open': 'Deschide', 'Close': 'Închide', 'Apply': 'Aplică',
        'Help': 'Ajutor', 'Undo': 'Anulează', 'Redo': 'Refă', 'Cut': 'Decupează',
        'Copy': 'Copiază', 'Paste': 'Lipește', 'Delete': 'Șterge', 'Select All': 'Selectează tot',
    },
    'sl': {
        'OK': 'V redu', 'Save': 'Shrani', 'Cancel': 'Prekliči', 'Discard': 'Zavrzi',
        'Yes': 'Da', 'No': 'Ne', 'Open': 'Odpri', 'Close': 'Zapri', 'Apply': 'Uveljavi',
        'Help': 'Pomoč', 'Undo': 'Razveljavi', 'Redo': 'Ponovi', 'Cut': 'Izreži',
        'Copy': 'Kopiraj', 'Paste': 'Prilepi', 'Delete': 'Izbriši', 'Select All': 'Izberi vse',
    },
}


def system_language():
    for locale in QLocale.system().uiLanguages():
        parts = locale.replace('_', '-').lower().split('-')
        code = parts[0]
        if code in LANGUAGES:
            return code
    return 'en'


def language():
    return _preference or system_language()


def saved_language(settings):
    code = settings.value(LANGUAGE_SETTING, '')
    return code if isinstance(code, str) and code in LANGUAGES else ''


def language_names(metrics):
    # Use short endonyms, without regional qualifiers for single-variant translations.
    names = {'en': 'English', 'es': 'Español', 'id': 'Bahasa Indonesia'}
    for code in LANGUAGES:
        if code not in names:
            name = QLocale(code).nativeLanguageName() or code
            names[code] = name[:1].upper() + name[1:]
    # Some Windows installations lack fonts for a script. Keep the entry readable.
    for code, name in names.items():
        if not all(metrics.inFontUcs4(ord(char)) for char in name):
            names[code] = QLocale.languageToString(QLocale(code).language())
    return dict(sorted(names.items(), key=lambda pair: normalize('NFD', pair[1].casefold())))


@lru_cache(maxsize=None)
def catalog(code):
    if code in LANGUAGES and code not in ('en', 'sk'):
        return json.loads((LOCALES / f'{code}.json').read_text(encoding='utf-8'))
    return {}


def _(text):
    code = language()
    if code == 'sk':
        return text
    english = EN.get(text, text)
    return catalog(code).get(english, english)


class QtTranslator(QTranslator):
    def __init__(self, code, parent):
        super().__init__(parent)
        self.strings = QT_WIDGET_STRINGS.get(code, {})

    def isEmpty(self):
        return super().isEmpty() and not self.strings

    def translate(self, context, source_text, disambiguation=None, n=-1):
        translated = super().translate(context, source_text, disambiguation, n)
        if translated:
            return translated
        if context == 'QPlatformTheme':
            translated = super().translate('QDialogButtonBox', source_text, disambiguation, n)
            if translated:
                return translated
        if context in ('QPlatformTheme', 'QDialogButtonBox', 'QWidgetTextControl', 'QLineEdit', 'QTextControl'):
            return self.strings.get(source_text.replace('&', ''))
        return None


def configure_language(application, preference=''):
    global _preference
    _preference = preference if preference in LANGUAGES else ''
    previous = getattr(application, '_qt_translator', None)
    if previous is not None:
        application.removeTranslator(previous)
        previous.deleteLater()
        application._qt_translator = None
    code = language()
    if code != 'en':
        translator = QtTranslator(code, application)
        bundled = Path(__file__).resolve().parent / 'translations'
        system = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
        filename = f'qtbase_{QT_CATALOGS.get(code, code)}'
        if (translator.load(filename, str(bundled)) or translator.load(filename, system)
                or not translator.isEmpty()):
            application.installTranslator(translator)
            application._qt_translator = translator
        else:
            translator.deleteLater()
    application.setLayoutDirection(Qt.LayoutDirection.RightToLeft if code == 'ar' else Qt.LayoutDirection.LeftToRight)
