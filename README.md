# German Words to Anki

You write German words in a text file.
Run one command.
Cards show a natural example sentence and the target German word on the front.
The back has the word's article, plural, English-readable pronunciation,
short meaning, part of speech, a front example sentence, and additional
paired German/English examples.
Irregular verbs are marked with `*` after the word on the front.

No typing cards by hand.

---

## What you need

- A laptop with Ubuntu
- Internet
- 15 minutes for the first setup

---

## SETUP (do this only once)

### Step 1: Install Anki

1. Go to https://apps.ankiweb.net
2. Download Anki for Linux and install it.
3. Open Anki once to make sure it works.

### Step 2: Add the AnkiConnect helper to Anki

1. In Anki click **Tools** then **Add-ons** then **Get Add-ons**.
2. Type this code: `2055492159`
3. Click OK.
4. Close Anki and open it again.

### Step 3: Get a Groq API key

1. Go to https://console.groq.com/keys
2. Sign in or create a Groq account.
3. Create an API key.
4. Copy the key.

**Keep the key secret.** Store it only in this project's `.env` file, which is
excluded from Git. Never send it to anyone.

### Step 4: Open a terminal in the project folder

Open a terminal and type:

```
cd ~/Desktop/german-anki-agent
```

(Use the real path of the folder where this README is.)

### Step 5: Create the virtual environment and install the tools (one time)

```
sudo apt install python3-full python3-venv
python3 -m venv venv
source venv/bin/activate
pip install groq
```

The `(venv)` prompt confirms the virtual environment is active. These setup
commands are only needed once. The `./run` command activates its Python
environment automatically every time you use the program.

### Step 6: Save your key in `.env`

Open the `.env` file in this folder and put your key on one line. Either format
works:

```
GROQ_API_KEY=PASTE-YOUR-KEY-HERE
ANKI_DECK=German Vocab a2
```

You can also put only the key on that line. Keep `.env` private; Git ignores it.
Set `ANKI_DECK` to the exact Anki deck name where new vocabulary cards should go.
The default is `German Vocab a2`.

Setup is done.

---

## HOW TO USE (every time)

### 1. Write your words in `words.txt`

One word on each line:

```
Tisch
gehen
Apfel
```

You can add your own note after a `|` sign:

```
Tisch | teacher said this is in the exam
Mutter | page 42 in my book
```

Other rules:

- A line starting with `#` is ignored.
- An English hint helps Groq: `Bahnhof - train station`
- Add your own German sentence after ` - ` to use it as the card's front
  context instead of having Groq invent one, for example:
  `klein - Mein Handy ist klein.` The sentence is kept as written and translated
  on the back. For an ambiguous sentence, use `word - context: sentence`.
- Sentences Groq creates are kept at CEFR A1-A2 level; supplied context is
  left as written.
- Only vocabulary entries are processed; headings and explanatory text copied
  from formatted lists are treated as entries too.

### 2. Open Anki

Anki **must be open** when you run the script.

### 3. Run the Anki command

```
./run-anki
```

This uses `words.txt` automatically. To use a different input file for one run,
pass its path: `./run-anki other_words.txt`. You can also run `./run` with no
arguments to use `words.txt`, or `./run other_words.txt` for another file.

### 4. Done

- Your cards are in the Anki deck called **German Vocab a2**.
- All your words are saved in `vocab_backup.tsv` (open it with LibreOffice or any text editor).
- `words.txt` is now empty, ready for your next words.

---

## Review difficult words

With Anki open, run this separate script to list words you rated **Again** or
**Hard** today:

```
./run-difficult
```

The settings are in `.env`, so you can change the total and the share from each
deck without editing the script:

```
DIFFICULT_WORDS_LIMIT=10
DIFFICULT_WORDS_DECKS=DW Nicos Weg A1,German Vocab a2
DIFFICULT_WORDS_PERCENTAGES=20,80
```

Percentages match the deck order and must add up to 100. With these settings,
the script aims for 2 words from **DW Nicos Weg A1** and 8 from **German Vocab a2**.
If one deck has too few difficult words today, the available slots are
redistributed to the other deck. Each result shows its deck.

You can optionally override the `.env` total for one run:

```
./run-difficult --limit 10
```

The script reads review history from AnkiConnect; it does not change your cards
or the backup file. Anki must be open and the AnkiConnect add-on installed.
The output shows only the words, grouped under their deck names.

The launchers are small shell files you can copy and rename for your own
shortcuts. `run-anki` uses `words.txt` by default; `run-difficult` accepts
options such as `--limit 10`.

## Monthly Anki card counts

With Anki open, run this command to see all currently new cards and the
currently scheduled review cards due in the next calendar month, grouped by
deck, plus totals:

```
./run-monthly
```

This report only reads your collection. New-card counts include every card
Anki currently marks as new, regardless of daily new-card limits. Review
counts include review cards already scheduled for next month; they do not
predict reviews that will be created after you study new cards.

## German verb cards

Verb cards use a separate input file, prompt, backup, and Anki deck. Add one
German infinitive per line to `verbs.txt`; an optional German sentence can
follow ` - `, and an optional note can follow `|`.

```
gehen
fahren - Ich fahre heute mit dem Bus.
lernen | class vocabulary
```

With Anki open, run:

```
./run-verbs
```

This adds Basic notes to **German Verbs**, puts the verb forms and translations
on the back, and keeps only the infinitive and German example sentences on the
front. Duplicate infinitives are skipped using `verbs_backup.tsv` and notes
already in that deck. After a successful run, `verbs.txt` is cleared. You can
pass another file or use `--dry-run`:

```
./run-verbs other_verbs.txt
./run-verbs --dry-run
```

The verb backup is separate from `vocab_backup.tsv`; verb cards will not be
added to the **German Vocab a2** deck.

---

## Want to test first?

Add `--dry-run` at the end. It shows the result but saves nothing and clears nothing.
Dry runs do not query Anki, so an entry already in Anki but not in the backup
can still be sent to the AI.

```
./run-anki --dry-run
```

---

## Good to know

- Same word again? No second card is made. Matching ignores capitalization,
  extra spaces, optional `der`/`die`/`das`, and English hints. The program
  also checks existing Basic notes in Anki by the bold vocabulary word, so a
  different generated example sentence will not create another card. The
  Anki check happens before AI generation, and matched words are added to the
  backup so future runs skip them too. Alternate forms that need AI lemmatizing
  may still require an AI call before they can be matched.
- Same word again with a new note? The note is added to the old card.
- Duplicate lines in `words.txt` are merged before processing. If Anki already
  has a card, that word is skipped and saved in the backup; other words continue.
- If something fails, your `words.txt` is **not** cleared. Just run it again.
- Groq can make a mistake sometimes, especially with rare words. Quickly check the card.

---

## Problems and fixes

**"externally-managed-environment"**
The setup environment was not created or activated. Repeat Step 5, including
`source venv/bin/activate` before installing the packages.

**"Set GROQ_API_KEY first"**
The key is missing. Check that `.env` contains your Groq key.

**"Connection refused" or an error about 127.0.0.1:8765**
Anki is not open, or AnkiConnect is not installed. Open Anki and check Step 2.

**Groq request failed**
The script retries temporary API errors. If it still fails, check your internet
connection, Groq API key, and account limits, then run the command again.

If Groq rejects a batch because its response is not valid JSON, the script
automatically splits the batch. If a single entry still fails, the error names
that entry; remove any copied commentary that is not a vocabulary item and retry.

**"429" error**
You used the free limit. Wait a bit and try again, or use fewer words.

**"model not found"**
If Groq reports that `llama-3.3-70b-versatile` is unavailable to your account,
update `MODEL` near the top of `german_to_anki.py` to a model available in your
Groq account.

**Duplicate already in `vocab_backup.tsv`**
The word is skipped before calling the AI or adding a card. If the input line
includes a new note, it is merged into the backup and existing Anki card.

---

## Files in this folder

- `german_to_anki.py` : the program
- `difficult_words.py` : lists today's Again/Hard words from Anki
- `monthly_anki_counts.py` : reports new cards and next month's scheduled reviews
- `run-anki` : launcher for adding words; defaults to `words.txt`
- `run-difficult` : launcher for today's difficult words
- `run-monthly` : launcher for monthly card counts
- `run` : general launcher; defaults to `words.txt` when no file is provided
- `words.txt` : you write new words here
- `vocab_backup.tsv` : a safe copy of all your words (made by the program)
- `venv/` : the tools folder, do not touch it
- `README.md` : this help file
