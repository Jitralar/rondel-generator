"""Spusť: python main.py   |   python main.py --event config/jina-akce.json"""
import argparse
import json
from pathlib import Path
from renderer import render_event, get_path

def main():
    parser = argparse.ArgumentParser(description="Generátor FB/IG grafik PS Rondel")
    parser.add_argument("--event", default="config/event.json", help="Cesta k JSON akce")
    parser.add_argument("--image", help="Volitelně přepiš fotku z event.json")
    parser.add_argument("--output", default="output", help="Výstupní složka")
    args = parser.parse_args()
    event = json.loads(get_path(args.event).read_text(encoding="utf-8"))
    if args.image:
        event["image_path"] = args.image
    render_event(event, get_path(args.output))

if __name__ == "__main__":
    main()
