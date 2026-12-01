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

## Google Kalendár (voliteľné)
Asistent vie všetko dôležité posielať do Google Kalendára, do samostatného kalendára **„Škola – asistent“**
(tvoje ostatné kalendáre sa nemenia). Dostane sa tam:
- termíny a úlohy z e-mailov a EduPage (celodenné udalosti, alebo s časom, ak správa uvádza napr. „o 9.45 hod“),
- stretnutia z Outlooku (zrkadlenie na `calendar_days` dní dopredu, odporúčam 30).

Udalosti sa pri každej obnove aktualizujú; čo už neplatí, sa z kalendára odstráni. Kalendár „Škola – asistent“ si v Google
Kalendári zapni v zozname „Moje kalendáre“ a uvidíš ho spolu s ostatnými, aj v mobile.

### Jednorazové nastavenie (asi 10 minút)
1. Otvor https://console.cloud.google.com a prihlás sa svojím Google účtom. Vytvor **nový projekt** (napr. „Skolsky asistent“).
2. **APIs & Services → Library** → vyhľadaj **Google Calendar API** → **Enable**.
3. **OAuth consent screen** (v novšom menu „Google Auth Platform“): typ **External**, vyplň názov aplikácie a svoj e-mail.
   Pridaj svoj Gmail medzi **Test users**. Potom aplikáciu **Publish / „In production“** – inak sa prihlásenie po 7 dňoch
   odpojí. Google pri prihlásení ukáže upozornenie „neoverená aplikácia“ – je to tvoja vlastná aplikácia, klikni
   **Advanced → Pokračovať**.
4. **Credentials → Create credentials → OAuth client ID** → typ **Desktop app** → **Download JSON**.
   Súbor ulož do priečinka asistenta pod názvom **`gcal_client.json`**.
5. Spusti `python gcal_setup.py`, v prehliadači sa prihlás a povoľ prístup (oprávnenie `calendar.app.created`:
   asistent môže spravovať len kalendár, ktorý sám vytvoril).
6. V `config.json` pridaj `"gcal": { "enabled": true, "calendar_name": "Škola – asistent" }` a spusti asistenta.

Súbory `gcal_client.json`, `gcal_token.json` a `gcal_state.json` sú citlivé a nie sú v gite.

**Súkromie:** do Google Kalendára idú názvy a popisy termínov z tvojich správ (môžu obsahovať mená žiakov či kolegov).
