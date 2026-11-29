# Školský asistent

Ranný dashboard na ploche: rozvrh z EduPage, kalendár a dôležité e-maily z Outlooku, úlohy.
Všetko beží **lokálne na tvojom PC** (server len na 127.0.0.1), nič sa neposiela von.

## Inštalácia (Windows)
1. Nainštaluj Python 3.10+ (python.org, zaškrtni „Add to PATH“).
2. Dvojklik na `install.bat` – nainštaluje knižnice, vytvorí ikonu na ploche a otvorí `config.json`.
3. Do `config.json` dopíš `subdomain` (časť pred `.edupage.org`), meno a heslo.
4. Outlook musí byť na PC nainštalovaný a prihlásený.
5. Ikona **Skolsky asistent** na ploche → otvorí sa okno. Zavretím okna sa server sám vypne.

## Ladenie
- `python app.py --demo` – ukážkové dáta (bez EduPage a Outlooku).
- `python fetch_data.py` – iba stiahne dáta a vypíše chyby.
- Chyby zdrojov sa ukážu v žltom pásiku v hornej časti dashboardu.

## Poznámky
- EduPage nemá oficiálne API; používa sa neoficiálna knižnica `edupage-api`. Je robená najmä
  pre účty žiakov/rodičov, takže na učiteľskom účte nemusia fungovať všetky sekcie
  (rozvrh, oznámenia, úlohy sa skúšajú samostatne).
- Outlook sa číta cez COM (bez hesla a bez súhlasu admina). Pošta: neprečítané, s vlajkou alebo
  vysokou dôležitosťou za posledné `mail_days` dni. `mail_preview: false` vypne ukážky textu.
- Vlastné úlohy sa ukladajú v prehliadači (Edge) na tomto PC.
- `config.json` obsahuje heslo – nezdieľaj ho (je v `.gitignore`).
