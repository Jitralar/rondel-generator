# PS Rondel – generátor příspěvků (V1)

Z jedné fotografie a údajů o akci vytvoří **Facebook 1080 × 1080** a **Instagram 1080 × 1350**. Máme skutečné transparentní overlaye (včetně logo PS Rondel a IG prvku *swipe pro více fotek*), nikoli napodobený barevný přechod.

## 1. Zprovoznění

Potřebuješ Python 3.10+ a svůj font Trebuchet MS Bold.

```powershell
cd rondel-generator
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

**Font:** do složky `assets/fonts/` vlož svůj `Trebuchet MS Bold.ttf` (přesně tento název). Není součástí balíčku; pokud ho máš ve Windows, zkopíruj vlastní nainstalovaný font. Do veřejného Git repozitáře font nenahrávej.

**Linux / server:** `python3 -m venv .venv`, `source .venv/bin/activate`, pak `pip install -r requirements.txt`.

## 2. První generování

V `config/event.json` máš připravenou testovací akci a fotografii původně obsaženou v tvém PSD. Spusť:

```powershell
python main.py
```

Výsledky: `output/zapalme-ohne_fb.png` a `output/zapalme-ohne_ig.png`.

## 3. Vlastní akce

Nahraj fotku do `input/photos/` a uprav `config/event.json`:

```json
{
  "date_text": "21. – 23. 3. 2025",
  "event_type": "Výprava",
  "title_1": "ZAPALME",
  "title_2": "OHNĚ",
  "image_path": "input/photos/demo.jpg",
  "focus_x": 0.45,
  "focus_y": 0.32,
  "zoom": 1.0,
  "output_slug": "zapalme-ohne"
}
```

`focus_x`, `focus_y` jsou desetinná čísla **0 až 1** a určují bod, který se renderer pokusí umístit do středu výřezu; `zoom` je **1.0 až 4.0** (1 = minimální ořez bez černých pruhů). Stejné hodnoty se použijí pro oba formáty, ale výřezy se počítají zvlášť. Pokud chceš posunout subjekt výše, obvykle zvyš `focus_y` (střed výřezu jde níže v původní fotce), a naopak. Výřezy jsou omezené rozměrem fotografie.

Spustit lze i s vlastní fotkou bez úpravy JSON:

```powershell
python main.py --image input/photos/moje_fotka.jpg
```

## 4. Textové pozice

`config/templates.json` je nastavené podle konkrétních **PSD vrstev**, které jsi poslal. Při vykreslení pomocí Pillow mají písmena jiné číselné velikosti než nastavení ve Photoshopu; proto je velikost v JSON v **pixelech** (titulek přibližně **113 px**, menší texty **49 px**). Datum je bílé, typ akce je tmavě šedý, titulky bílé. Žádný autosize.

Textové pozice jsou kotvené k hornímu levému rohu **viditelného textu**. Při porovnání s původním PSD mohou zbývat drobné rozdíly v antialiasingu a kerningu (Photoshop × Pillow); doladíš `x`, `y` nebo `size` pro konkrétní pole.

Když text přesáhne do rezervované šířky, skript vypíše varování, ale **nesnižuje velikost fontu**. Dlouhý název rozděl ručně do dvou polí.

## 5. Další fáze

Po odsouhlasení vzhledu připojíme Google Sheets jako datový zdroj. Jeden řádek = jedna akce, včetně odkazu na fotografii, `focus_x`, `focus_y` a `zoom`. Server po vygenerování aktualizuje stav a odkazy na dvě PNG. Pro první test není potřeba vytvářet žádné Google API credentials.

**Poznámka k overlayům:** mají skutečnou průhlednost a jsou vytvořené z tvých exportů. Na některých prohlížečích průhledný gradient vypadá jako barevné pruhy — posuzuj až výsledek složený s fotografií. Neexportuj overlay znovu jako JPG nebo PNG bez alfa kanálu.
