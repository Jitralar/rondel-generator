# PS Rondel – generátor pro příspěvky 

Z jedné fotografie a údajů o akci vytvoří **Facebook 1080 × 1080** a **Instagram 1080 × 1350** pro Pionýrskou skupinu Rondel.

## 1. Zprovoznění

Nutnost mít nainstalováno Python 3.10+ a font Trebuchet MS Bold.

```powershell
cd rondel-generator
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

**Font:** do složky `assets/fonts/` vložte `Trebuchet MS Bold.ttf` (přesně tento název). Není součástí balíčku; 

**Linux / server:** `python3 -m venv .venv`, `source .venv/bin/activate`, a pak `pip install -r requirements.txt`.

## 2. První generování

### Ruční generování
Generuje se z `event.json`
```powershell
python main.py
```
### Google genertování
Nutné nastavit na Google Drive
```powershell
python google_sync.py --run
```

<img width="1213" height="620" alt="Snímek obrazovky pořízený 2026-10-24 05-20-32" src="https://github.com/user-attachments/assets/0641fb98-e36c-42c7-b9a9-01518ddd6b25" />
