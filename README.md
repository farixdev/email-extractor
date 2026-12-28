<p align="center">
  <img src="email_extractor/assets/icon.png" width="96" alt="Email Extractor icon">
</p>
<h1 align="center">Email Extractor</h1>
<p align="center">Give it a list of websites. Get back the contact emails they publish.</p>
<p align="center">Made for you by <a href="https://github.com/farixdev">@farisdev</a></p>

![Email Extractor finding emails from a CSV of websites](docs/demo.gif)

Email Extractor is a free, open source desktop app and command line tool. It reads the public pages of each website, starting with contact pages, and lists every address with the page it came from. It runs on your computer and sends your data to nobody.

## What it does

- **Reads your CSV** and detects the website column, or takes a pasted list
- **Crawls several pages per website**, contact pages first
- **Finds addresses plain searches miss**: email links, Cloudflare-protected addresses, structured data and text such as `info [at] acme [dot] com`
- **Removes false matches** such as `logo@2x.png`, placeholders and invalid domain endings
- **Checks mail domains** by DNS and drops those that cannot receive mail
- **Pages, searches, filters and sorts** the results
- **Exports** to CSV or JSON, or to a copy of your CSV with the emails added
- **Follows `robots.txt`**, waits between requests and supports do-not-contact lists

## Install

You need Python 3.10 or later.

```
git clone https://github.com/farixdev/email-extractor.git
cd email-extractor
pip install -r requirements.txt
python emailExtractor.py
```

To build a Windows app that runs without Python:

```
pip install pyinstaller
pyinstaller emailExtractor.spec --distpath release --workpath release/work
```

The app is then in `release/EmailExtractor`. Share the whole folder, not only the `.exe`.

## Use the app

1. Select **Open CSV** or **Paste list**.
2. Adjust the settings if you need to.
3. Select **Find emails**. You can stop at any time and keep what was found.
4. Select **Export emails**, or **Export original CSV + emails**.

![The results table](docs/screenshot.png)

The [user guide](docs/USER_GUIDE.md) explains each setting, the results and common problems.

## Use the command line

```
python -m email_extractor examples/websites.csv -o emails.csv
python -m email_extractor acme.com,example.org -o emails.json
python -m email_extractor suppliers.csv --merge --role-only --exclude do-not-contact.txt -o suppliers-with-emails.csv
```

| Option | Default | Meaning |
| --- | --- | --- |
| `-o`, `--output` | `emails.csv` | Result file, `.csv` or `.json`. An existing file is replaced |
| `-c`, `--column` | detected | CSV column that holds the websites |
| `--merge` | off | Write your original CSV with the emails added |
| `--max-pages` | 8 | Pages read per website (1 to 100) |
| `--depth` | 2 | Link hops from the start page (0 to 5) |
| `--workers` | 8 | Websites read at the same time (1 to 32) |
| `--delay` | 0.5 | Seconds between requests to one website (0.2 to 60) |
| `--timeout` | 10 | Seconds to wait for a response (2 to 120) |
| `--exclude` | none | Text file of emails and domains to leave out |
| `--role-only` | off | Keep only shared addresses such as `info@` and `sales@` |
| `--same-domain` | off | Keep only addresses on the website's own domain |
| `--no-verify` | off | Skip the DNS check of mail domains |
| `--allow-bad-certs` | off | Read websites with invalid certificates. Less safe |

## Use it from Python

```python
from email_extractor.core import Settings, run_batch

results = run_batch(["https://www.w3.org"], Settings(max_pages=5, role_only=True))
for site in results.values():
    for found in site.emails:
        print(found.email, found.page)
```

## Limits

- It reads the HTML a website sends. Addresses that appear only after JavaScript runs, or inside images and PDFs, are not found.
- **Valid** means the domain can receive mail. It does not prove that the mailbox exists.
- Some websites block automated tools. Email Extractor does not try to get around that.

## Privacy and lawful use

Public does not mean free to use for anything. You are responsible for following the laws and website terms that apply to you. Do not use this tool for spam, phishing, harassment or selling personal data.

Read [PRIVACY.md](PRIVACY.md) and [ACCEPTABLE_USE.md](ACCEPTABLE_USE.md) before your first run.

## Contribute

Issues and pull requests are welcome. Run the tests before you send a change:

```
pip install pytest
python -m pytest
```

Please do not post real people's email addresses in issues.

## License

[MIT](LICENSE). Made for you by [@farisdev](https://github.com/farixdev).
