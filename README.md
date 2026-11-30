# Łączenie PDF do druku

Prosty program (Windows, Python) do łączenia pobranych worksheetów PDF
(np. z eslpathway.com) w pliki gotowe do **ręcznego druku dwustronnego**
na drukarce bez dupleksu.

## Co robi

- pokazuje PDF-y z folderu **Pobrane** (najnowsze na górze), z wyszukiwarką,
- klikasz pliki, które chcesz złączyć (☑), i ustawiasz ich kolejność,
- tworzy **2 pliki** w `Pobrane\Do druku`:
  - `…_1_PRZODY.pdf` – strony 1, 3, 5, …
  - `…_2_TYLY.pdf` – strony 2, 4, 6, … (w tej samej kolejności),
- opcjonalnie dokłada pustą stronę po arkuszu o nieparzystej liczbie stron,
  żeby każdy worksheet zaczynał się na nowej kartce,
- prowadzi krok po kroku: drukujesz przody → odwracasz kartki → drukujesz tyły.

## Uruchomienie

Wymagany Python 3 (z tkinter – jest w standardowej instalacji z python.org).

- dwuklik w `Uruchom.bat`, albo
- `python laczenie_pdf.py`

Biblioteka [pypdf](https://github.com/py-pdf/pypdf) (licencja BSD) jest
dołączona w folderze `lib`, więc nic nie trzeba doinstalowywać.

Błędy zapisują się do pliku `blad.log` obok programu.
