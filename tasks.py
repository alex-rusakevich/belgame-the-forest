from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
from invoke import run, task
import polib
from datetime import datetime
from dotenv import load_dotenv
from ratelimit import limits, sleep_and_retry
import requests
from tqdm import tqdm

now = datetime.now().strftime("%Y-%m-%d %H:%M%z")

PO_FILE = "translation.po"
TRANSLATION_DIR = Path("lang")
BEL_JSON = TRANSLATION_DIR / "беларуская (Belarusian).json"

PO_FILE_METADATA = {
    "Project-Id-Version": "1.0",
    "Report-Msgid-Bugs-To": "mr.alexander.rusakevich@gmail.com",
    "POT-Creation-Date": now,
    "PO-Revision-Date": now,
    "Last-Translator": "Alexander Rusakevich <mr.alexander.rusakevich@gmail.com>",
    "MIME-Version": "1.0",
    "Content-Type": "text/plain; charset=UTF-8",
    "Content-Transfer-Encoding": "8bit",
    "Language": "be",
}


def fetch_entries(json_file_path: str) -> list[polib.POEntry]:
    entries = []

    with open(json_file_path, "r", encoding="utf-8") as file:
        data = json.load(file)  # type: dict[str, str]

        for msgid, msgstr in data.items():
            entry = polib.POEntry(msgid=msgid, msgstr=msgstr)

            if msgstr:
                entry.flags.append("fuzzy")

            entries.append(entry)

    return entries


def find_by_ctxt(f: polib.POFile, ctxt: str) -> polib.POEntry | None:
    for entry in f:
        if entry.msgctxt == ctxt:
            return entry

    return None


@task
def json_to_po(c):
    entries = fetch_entries(TRANSLATION_DIR / "русский (Russian).json")

    po_file = polib.POFile()
    po_file.metadata = PO_FILE_METADATA

    for entry in entries:
        new_entry = polib.POEntry(msgctxt=entry.msgid, msgid=entry.msgstr)

        if new_entry.msgid:
            new_entry.flags.append("fuzzy")

        po_file.append(new_entry)

    po_file.save(PO_FILE)


@task
def po_to_json(c):
    po_file = polib.pofile(PO_FILE)
    bel_dict = {}

    for entry in po_file:
        bel_dict[entry.msgctxt] = entry.msgstr

    json.dump(bel_dict, open(BEL_JSON, "w"), indent=4)
    print("Generated .json")


@task(pre=[po_to_json])
def install(c):
    load_dotenv()
    game_folder = os.environ.get("GAME_FOLDER")

    if not game_folder:
        game_folder = input("Game folder: ")

    src = BEL_JSON
    dest = Path(game_folder) / "lang"

    shutil.copy2(src, dest)
    print(f"Copied {src} -> {dest}")


@task
def stats(c):
    total_symbol_num = 0
    untr_symbol_num = 0

    for entry in polib.pofile(PO_FILE):
        total_symbol_num += len(entry.msgstr)

        if "fuzzy" in entry.flags:
            untr_symbol_num += len(entry.msgstr)

    tr_symbol_num = total_symbol_num - untr_symbol_num

    print(f"Total symbols: {total_symbol_num}")
    print(
        f"Translated symbols number: {tr_symbol_num} ({tr_symbol_num / total_symbol_num * 100:.2f}%)"
    )
    print(
        f"Untranslated symbols number: {untr_symbol_num} ({untr_symbol_num / total_symbol_num * 100:.2f}%)"
    )


@task(pre=[po_to_json])
def build(c):
    run("iscc setup.iss")


@task
def yandex_translate(c):
    load_dotenv()

    API_KEY = os.environ.get("API_KEY")
    FOLDER_ID = os.environ.get("API_FOLDER_ID")

    if not API_KEY or not FOLDER_ID:
        print("Missing API_KEY or API_FOLDER_ID")
        return

    po_file = polib.pofile(PO_FILE)

    REQUESTS_PER_SEC = 20

    @sleep_and_retry
    @limits(calls=REQUESTS_PER_SEC, period=1)
    def translate_one(entry):
        body = {
            "sourceLanguageCode": "ru",
            "targetLanguageCode": "be",
            "texts": [entry.msgid],
            "folderId": FOLDER_ID,
        }

        headers = {"Authorization": f"Api-Key {API_KEY}"}

        # Use json parameter, not data + json.dumps
        response = requests.post(
            "https://translate.api.cloud.yandex.net/translate/v2/translate",
            json=body,  # This is the fix - use json= instead of data=
            headers=headers,
        )
        response.raise_for_status()

        result = response.json()
        entry.msgstr = result["translations"][0]["text"]
        return entry

    fuzzy_entries = [e for e in po_file if "fuzzy" in e.flags]

    print(f"\nTranslating {len(fuzzy_entries)} fuzzy entries...")

    with ThreadPoolExecutor(max_workers=8) as executor:
        list(
            tqdm(
                executor.map(translate_one, fuzzy_entries),
                total=len(fuzzy_entries),
                desc="Translating",
            )
        )

    po_file.save()
    print("Done!")


@task
def extract_msgstr(c):
    with open("msgstr.txt", "w", encoding="utf8") as f:
        for entry in polib.pofile(PO_FILE):
            f.write(entry.msgstr)
            f.write("\n")


@task
def compare_to_english(c):
    eng = json.load(open("lang/English.json"))
    bel = json.load(open("lang/беларуская (Belarusian).json"))

    for en_key in eng.keys():
        if en_key not in bel.keys():
            print("Missing key:", en_key)

    for bel_key, bel_value in bel.items():
        if bel_key not in eng:
            continue

        if eng[bel_key] != "" and bel_key == "":
            print("Missing value for key", bel_key)
            print("ENG value:", eng[bel_key])
