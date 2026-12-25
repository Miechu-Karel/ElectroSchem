"""Structured, bilingual offline user manual."""
from html import escape
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTextBrowser, QVBoxLayout


class ManualDialog(QDialog):
    def __init__(self, language="en", parent=None):
        super().__init__(parent)
        pl=language=="pl"
        def t(en,polish): return polish if pl else en
        from app.ui.main_window import APP_VERSION
        self.setWindowTitle(t(f"ElectroSchem {APP_VERSION} Usage Instructions",f"ElectroSchem {APP_VERSION} — Instrukcja obsługi")); self.resize(760,640)
        layout=QVBoxLayout(self); self.browser=QTextBrowser()
        shortcuts=[
            ("S","Select","Zaznaczanie"),("D","Draw wire","Rysuj połączenia"),
            ("X","Delete tool","Narzędzie usuwania"),
            ("Del","Delete selection","Usuń zaznaczenie"),("R","Rotate component","Obróć element"),
            ("Ctrl+Z","Undo","Cofnij"),("Ctrl+Y / Ctrl+Shift+Z","Redo","Ponów"),
            ("Ctrl+S","Save locally","Zapisz lokalnie"),("Ctrl+Shift+S","Save as","Zapisz jako"),
            ("Alt+S","Save to default location (local or cloud)","Zapisz w domyślnym miejscu (lokalnie lub w chmurze)"),
            ("Ctrl+N","New project","Nowy projekt"),("Ctrl+O","Open project","Otwórz projekt"),
            ("Alt+O","Open from default location (local or cloud)","Otwórz z domyślnego miejsca (lokalnie lub w chmurze)"),
            ("Ctrl+D","Duplicate selection","Duplikuj zaznaczenie"),
            ("Ctrl+X","Cut selection","Wytnij zaznaczenie"),("Ctrl+C","Copy selection","Kopiuj zaznaczenie"),
            ("Ctrl+V","Paste at cursor","Wklej przy kursorze"),
            ("H","Selected object information","Informacje o zaznaczonym obiekcie"),
            ("F5","Simulation sandbox","Sandbox symulacji")]
        html="<h1>"+escape(self.windowTitle())+"</h1><h2>"+t("Keyboard shortcuts","Skróty klawiszowe")+"</h2>"
        html+="<table width='100%' cellspacing='0' cellpadding='6' border='1'><tr><th>"+t("Shortcut","Skrót")+"</th><th>"+t("Action","Działanie")+"</th></tr>"
        html+="".join("<tr><td><b>"+escape(key)+"</b></td><td>"+escape(t(en,polish))+"</td></tr>" for key,en,polish in shortcuts)+"</table>"
        sections=[
            ("Adding components","Dodawanie elementów",[
                ("Press Ctrl+A, release, then A to open all categories.","Naciśnij Ctrl+A, puść klawisze, a potem A, aby otworzyć wszystkie kategorie."),
                ("After Ctrl+A: E = electronics, S = sensors, I = ICs, C = custom components, M = microcontrollers, F = favorites, P = cables/connectors, K = measuring tools, T = interactive objects.","Po Ctrl+A: E = elementy elektroniczne, S = czujniki, I = układy scalone, C = własne elementy, M = mikrokontrolery, F = ulubione, P = kable i złącza, K = narzędzia pomiarowe, T = elementy interaktywne."),
                ("The library sidebar ends with Measurement tools and Interactive components. Measurement instruments open directly; Cables and connectors is grouped into USB ports, Gold pins, Cables and Terminals. Other connector types remain at the category root.","Na dole paska biblioteki znajdują się Narzędzia pomiarowe i Elementy interaktywne. Przyrządy pomiarowe otwierają się bez podkategorii pośredniej, a Kable i złącza dzielą się na Porty USB, Goldpiny, Kable i Terminale. Pozostałe typy złączy pozostają w głównej liście kategorii."),
                ("Shift+A, then S adds a sheet.","Shift+A, a potem S dodaje arkusz.")]),
            ("Mouse and selection","Mysz i zaznaczanie",[
                ("Left-click selects an object. Double-click opens its properties.","LPM wybiera obiekt. Dwuklik otwiera właściwości."),
                ("Hold the middle mouse button to pan the view.","Przytrzymaj kółko myszy, aby przesuwać widok."),
                ("Drag with the right button to select a rectangle. Right-click cancels a wire in progress.","Przeciągnij PPM, aby zaznaczyć prostokątem. PPM anuluje rysowane połączenie."),
                ("Drag a selected object to move the whole group, including free wire nodes. Duplicates are offset by one grid square.","Przeciągnij zaznaczony obiekt, aby przesunąć całą grupę, także wolne węzły przewodów. Duplikat jest przesunięty o kratkę.")]),
            ("Wire editing","Edycja przewodów",[
                ("The wire-color tool is only a visual aid. Choose a color when activating it; clicking a wire colors its unbranched connected run. It stops at a component pin or a junction with multiple possible wire continuations.","Narzędzie kolorowania przewodów służy wyłącznie czytelności. Przy jego włączaniu wybierz kolor; kliknięcie przewodu koloruje połączony, nierozgałęziony odcinek. Kolorowanie zatrzymuje się na pinie elementu albo w węźle z kilkoma możliwymi dalszymi przewodami."),
                ("Every cable endpoint that is not attached to a component pin or another wire has a visible node marker. A two-wire bend does not get an extra junction dot.","Każdy koniec przewodu, który nie jest podłączony do pinu elementu ani innego przewodu, ma widoczny węzeł. Zwykłe zagięcie z dwoma przewodami nie dostaje dodatkowej kropki rozgałęzienia.")]),
            ("Sheets and project information","Arkusze i dane projektu",[
                ("Double-click the title, author or sheet name in the drawing table to edit directly. Enter confirms; Shift+Enter adds a line.","Dwuklik tytułu, autora lub nazwy arkusza w tabliczce uruchamia edycję. Enter zatwierdza, Shift+Enter dodaje linię."),
                ("Double-click a sheet tab to rename or delete it. Undo restores deleted sheets.","Dwuklik zakładki arkusza pozwala zmienić nazwę lub usunąć arkusz. Cofnij przywraca usunięty arkusz."),
                ("Components and wires stay inside the drawing area; comments may also be placed in margins.","Elementy i przewody muszą być w obszarze rysowania. Komentarze można umieszczać także na marginesach."),
                ("Save as and export suggest the current project title as the filename.","Zapisz jako i eksport proponują nazwę pliku zgodną z tytułem projektu.")]),
            ("Simulation","Symulacja",[
                ("Settings offers light/dark themes and Gentle, Medium or Strong fault effects. Strong is the default. Gentle or Medium is recommended for people with photosensitive epilepsy. Esc cancels effects and sound.","Ustawienia pozwalają wybrać motyw jasny/ciemny oraz efekty awarii Delikatny, Średni lub Mocny. Domyślny jest Mocny. Dla osób z epilepsją światłoczułą zalecany jest tryb Delikatny lub Średni. Esc przerywa efekty i dźwięk."),
                ("The window mode applies to the editor and simulator. Maximized is the default. Exported drawings always use a light background.","Tryb okna dotyczy edytora i symulatora. Domyślnie okna są zmaksymalizowane. Eksportowane rysunki zawsze mają jasne tło."),
                ("Set electrical values in properties before starting. Remember values saves defaults for new components across sessions.","Przed startem ustaw wartości we właściwościach. Zapamiętaj wartości zapisuje ustawienia nowych elementów pomiędzy sesjami."),
                ("F5 opens a separate sandbox. Reload from editor imports schematic changes; Reset restarts the sandbox copy.","F5 otwiera osobny sandbox. Pobierz z edytora wczytuje zmiany schematu, a Resetuj rozpoczyna symulację kopii od nowa."),
                ("100% time scale targets real time; 50% makes one simulated second last two real seconds if the computer keeps up.","Skala 100% oznacza docelowy czas rzeczywisty. Przy 50% sekunda symulacji trwa dwie sekundy rzeczywiste, jeśli komputer nadąża."),
                ("Click Input or switches to change state. Run after a fault resumes healthy circuits.","Kliknij Input lub przełącznik, aby zmienić stan. Uruchom po awarii wznawia sprawne obwody."),
                ("Choose Gentle for a silent damage indication. Avoid Strong flashes and sound with photosensitivity or hearing sensitivity.","Wybierz Delikatny, aby awarie były sygnalizowane bez dźwięku. Unikaj mocnych błysków i dźwięku przy nadwrażliwości na światło lub słuch.")]),
            ("Board code","Kod mikrokontrolerów",[
                ("Creating code opens a Save dialog for filename and location. It suggests the component/project-ID filename in the default code folder. Cancel creates nothing; existing code opens directly.","Tworzenie kodu otwiera okno zapisu z wyborem nazwy i lokalizacji. Podpowiada nazwę z ID komponentu i projektu w domyślnym folderze kodów. Anulowanie niczego nie tworzy; istniejący kod otwiera się bezpośrednio."),
                ("Properties > Create and Assign Code creates an Arduino Uno/Nano .ino sketch or Python board code in the default code folder selected in Settings. Edit Code opens the assigned file. Assign Existing Code links a file without copying it; Detach Code removes the link, not the file. Reload from editor compiles .ino locally and imports code changes.","Właściwości > Utwórz i Przypisz Kod tworzy szkic .ino Arduino Uno/Nano lub kod Pythona płytki w domyślnym folderze kodów wybranym w ustawieniach. Edytuj Kod otwiera przypisany plik. Przypisz Istniejący Kod wskazuje plik bez kopiowania; Odłącz Kod usuwa powiązanie, nie plik. Pobierz z edytora kompiluje .ino lokalnie i wczytuje zmiany kodu."),
                ("Python supports GPIO, RPLCD and smbus LCD writes, functions and local helper modules, not an entire OS or every Python library. Firmware also supports HEX for Uno/Nano and UF2 for Pico.","Python obsługuje GPIO, zapis do LCD przez RPLCD i smbus, funkcje i lokalne moduły pomocnicze, nie cały system ani każdą bibliotekę Pythona. Firmware przyjmuje także HEX dla Uno/Nano i UF2 dla Pico."),
                ("Device camera preview starts only after session consent. Stop revokes consent and releases the camera; no microphone, recording or transfer is enabled.","Podgląd kamery urządzenia uruchamia się tylko po zgodzie w sesji. Zatrzymaj cofa zgodę i zwalnia kamerę; mikrofon, nagrywanie i wysyłanie obrazu nie są włączane."),
                ("Restart loads the assigned program from the beginning. Start/Pause controls execution. Full limitations: docs/SIMULATION.md.","Restart wczytuje przypisany program od początku. Start i Pauza sterują wykonaniem. Pełne ograniczenia: docs/SIMULATION.md.")])]
        sections.append(("AI assistant", "Asystent AI", [
            ("Choose Gemini or OpenAI in Settings and enter the corresponding API key. API access/billing is separate from a ChatGPT subscription. Keys are protected locally and not stored in ELS.", "Wybierz Gemini lub OpenAI w ustawieniach i podaj odpowiedni klucz API. API i jego rozliczenia są oddzielne od abonamentu ChatGPT. Klucze są chronione lokalnie i nie trafiają do ELS."),
            ("The assistant can answer questions and explain concepts. Circuit drawing and the editor terminal are hidden in this release. Cloud requests require consent and may incur API fees; local AI requires a running local model. Settings includes a local-AI setup guide.", "Asystent odpowiada na pytania i wyjaśnia zagadnienia. Rysowanie schematów i terminal edytora są ukryte w tym wydaniu. Zapytania do chmury wymagają zgody i mogą powodować opłaty API; lokalne AI wymaga uruchomionego modelu. Ustawienia zawierają poradnik konfiguracji lokalnego AI."),
            ("C selects the comment tool; Ctrl+C still copies. Tact switches and keypad keys stay closed while held. Move the mouse over PIR to activate it. Drag the joystick knob with LMB; hold RMB or SW for HIGH, release for LOW. Physical active-LOW mode is optional.", "C wybiera narzędzie komentarza; Ctrl+C nadal kopiuje. Przyciski tact i klawisze keypada są zwarte podczas przytrzymywania. Przesuń mysz nad PIR, aby go uruchomić. Gałkę pada przeciągaj LPM; przytrzymaj PPM lub SW, aby uzyskać HIGH, puść dla LOW. Fizyczny tryb aktywny LOW jest opcjonalny."),
            ("Enable the Raspberry Pi console in properties, then click the Pi to show/hide simulated Python output. It is not a Raspberry Pi OS shell.", "Włącz konsolę Raspberry Pi we właściwościach i klikaj Pi, aby pokazać lub ukryć wyjście symulowanego Pythona. To nie powłoka Raspberry Pi OS.")]))
        sections.append(("Cloud projects", "Projekty w chmurze", [
            ("In Settings > Cloud, select a provider to see its matching setup guide directly below the fields. The guide explains required credentials, folder format, account permissions and the provider sign-in step. Select No cloud to disable cloud access and keep projects local.", "W Ustawienia > Chmura wybierz dostawcę, aby zobaczyć pasującą do niego instrukcję pod polami. Zawiera wymagane dane, format folderu, uprawnienia i sposób logowania. Wybierz Brak chmury, aby wyłączyć chmurę i pracować lokalnie."),
            ("After connecting, Alt+O and Alt+S use the selected default location; Ctrl+O and Ctrl+S always use local files. Only ELS files are listed, and the configured folder must already exist. Cloud credentials stay local and are never included in a project.", "Po połączeniu Alt+O i Alt+S używają wybranego domyślnego miejsca, a Ctrl+O i Ctrl+S zawsze obsługują pliki lokalne. Wyświetlane są tylko pliki ELS; wskazany folder musi już istnieć. Dane logowania pozostają lokalnie i nigdy nie trafiają do projektu."),
            ("When GitHub is selected, the configured branch is pulled at startup if it can fast-forward. Every successful project save creates a commit; Push and Pull remain manual from the File > GitHub menu.", "Po wybraniu GitHuba aplikacja przy uruchomieniu pobiera skonfigurowaną gałąź, jeśli można ją szybko przewinąć. Każdy udany zapis projektu tworzy commit; Push i Pull uruchamia się ręcznie z menu Plik > GitHub.")]))
        for en,polish,items in sections:
            html+="<h2>"+t(en,polish)+"</h2><ul>"+"".join("<li>"+escape(t(a,b))+"</li>" for a,b in items)+"</ul>"
        from app.ui.local_ai_guide import guide_html
        html += guide_html(language)
        self.browser.setOpenExternalLinks(True)
        self.browser.setHtml(html); layout.addWidget(self.browser)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText(t("Close","Zamknij"))
        buttons.rejected.connect(self.reject); layout.addWidget(buttons)
