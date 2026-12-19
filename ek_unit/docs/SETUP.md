# RedLine: run it on your computer

*How it works: [DESIGN.md](DESIGN.md). Database: [DATABASE.md](DATABASE.md).*

**You can run the whole system without a Bolna account, a phone or any cost.** Do part 1 first. Part 2 is only for real calls.

Commands are for macOS and Linux, and run from the `ek_unit` folder. Tested on macOS with Python 3.13. On Windows, use WSL.

## Part 1: simulation (about 5 minutes)

### 1. Install

You need Python 3.13.

```bash
cd ek_unit
python3.13 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

With `uv`:

```bash
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -r requirements.txt
```

### 2. Check that it works

```bash
.venv/bin/python -m pytest -q tests
```

Every test should pass, in about 10 seconds. The tests place no calls.

### 3. Start it

```bash
.venv/bin/python server.py
```

Open <http://localhost:8787>. The terminal should say `real calls: off`.

### 4. Run a case

1. Choose **New request** and keep **Simulation**.
2. Tick **Also simulate the centre staff** to watch it finish by itself in about two minutes. Leave it unticked to play the blood centre yourself.
3. Choose **Start** and watch the steps.

**Playing the blood centre:** when a donor is booked, choose **Open centre page**, press each button in turn. To finish the donation, enter the 4-digit PIN shown on the dashboard under **Donation proof**. Continue to **Unit issued**.

## Part 2: real phone calls

> Only call people who have agreed. Never enter the number of a real blood centre or a stranger. Every call costs Bolna credit: our test calls cost about 6 to 25 each.

### 1. What you need

- A [Bolna](https://www.bolna.ai) account with credit and an API key
- Each phone verified in Bolna (trial accounts can only call verified numbers, two at a time)
- [ngrok](https://ngrok.com/download), signed in, so Bolna can reach your computer

### 2. Add your key

Create a file called `.env` in the folder **above** `ek_unit`:

```
BOLNA_API_KEY=your-key-here
```

Never share or commit this file.

### 3. Open the tunnel

In a second terminal:

```bash
ngrok http 8787
```

Copy the `https://...` address. Only the agents' tools and the centre page can be reached through it. The dashboard stays on your computer.

### 4. Start with calls on

Stop the server with Ctrl+C, then:

```bash
.venv/bin/python server.py --public-url https://YOUR-ADDRESS --allow-calls --call-limit 5
```

This creates or updates the five agents in your Bolna account. The terminal should say `real calls: ON`.

### 5. Choose who gets called

1. Open **People and phones**.
2. For each person who agreed, choose **Real phone**, enter `+91` and ten digits, tick **Agreed** and save. Everyone else stays scripted.
3. Choose **New request**, then **Real calls**, and enter the family's phone.

**If one person plays every role,** add `--max-calls 1` so calls come one at a time.

**To test on one phone** (macOS, with ngrok's log saved where the script looks):

```bash
ngrok http 8787 --log=stdout --log-format=json > data/ngrok.log
# in another terminal:
./real_test.sh donor +91XXXXXXXXXX 2   # only the donor rings you
./real_test.sh full +91XXXXXXXXXX 7    # you play the family, a blood centre and the donor
```

In `full` mode, say the blood group is O positive, or the donor Meera will not be called. Afterwards, `.venv/bin/python call_report.py` scores each call for repeats, stray sounds and reply time.

The last number is the most calls it may place. The script sets aside your current database and starts a fresh one.

### 6. Let families call you (optional)

1. In Bolna, open **My Numbers**, choose **Buy Phone Number**, then **India**. It costs $5 a month from your wallet. The ID check with Vobiz takes about 5 minutes and needs your PAN plus Aadhaar or GST.
2. Start the server as in step 4. It connects the number by itself and prints `Families can call +91...`.

Our agent answers only while the server and ngrok are running.

### 7. When you finish

Stop the server and ngrok with Ctrl+C. Started again without `--allow-calls`, the server cannot place calls.

## Options

| Option | What it does | Default |
|---|---|---|
| `--allow-calls` | Allows real calls. Needs `--public-url` | Off |
| `--public-url` | Your ngrok address | None |
| `--call-limit N` | Most real calls in one run | 20 |
| `--max-calls N` | Calls at the same time | 2 |
| `--pace real` | Real waiting times and quiet hours, not the fast demo ones | `demo` |
| `--port N` | Dashboard port. Point ngrok at the same one | 8787 |
| `--db PATH` | Use another database file | `data/ek.db` |

## Where things are saved

| File | What it is |
|---|---|
| `../.env` | Your Bolna key. **Private** |
| `data/ek.db` | All cases, calls and transcripts. **Private** |
| `data/secrets.json` | Tool secret and centre-page key, made on first start. **Private** |
| `data/agents.json` | IDs of the five agents in your Bolna account |
| `seed/hospitals.json` | Hospital list shipped with the project (OpenStreetMap contributors, ODbL) |

**Sharing the project:** leave out `.env`, `data/` and `.venv/`. Each person uses their own Bolna account and gets their own `data/` folder.

**Starting fresh:** stop the server, then move the database away:

```bash
mkdir -p data/old && mv data/ek.db* data/old/
```

## If something goes wrong

| What you see | What to do |
|---|---|
| `address already in use` | Another copy is running. Stop it, or use `--port 8788` |
| `BOLNA_API_KEY is missing from .env` | Put `.env` in the folder above `ek_unit` |
| `Bolna refused agent ...` | The key is wrong, or `data/agents.json` came from another account. Move that file away and start again |
| `--allow-calls needs --public-url` | Start ngrok and pass its address |
| Call connects, but nothing is saved | ngrok stopped or its address changed. Restart the server with the new address |
| Phone never rings | Check that the number is verified in Bolna, the person is set to **Real phone**, and the request uses **Real calls** |
| "This number asked not to be called" | That person opted out, and the block is permanent. For a test number, start with a fresh database |
| Case says it is waiting for a person | Read the message on the dashboard, then choose **Fixed, carry on** or **Cancel request** |
| Stock shows a saved copy | The government site did not answer. The case continues |
