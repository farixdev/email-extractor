# Privacy

Email Extractor runs on your computer. The author receives nothing from it: there is no account, analytics, crash reporting or upload.

## What it connects to

| Connection | Why | What the other side sees |
| --- | --- | --- |
| Websites you list, and any site they redirect to | To read `robots.txt` and public pages | Your IP address and the app's name, version and GitHub link |
| Your DNS service | To find those websites and check that mail domains exist | The domain names, never full email addresses |

Turn off **Check mail domains** (`--no-verify`) to skip the mail domain lookups.

## What it stores

- **Results** stay in memory until you export them. Exported files are plain, unencrypted files that you control.
- **Preferences** (crawl settings and your acceptance of the terms) are saved in your user profile. On Windows that is `HKEY_CURRENT_USER\Software\farixdev\EmailExtractor`. Delete that key to remove them.
- Website lists, do-not-contact lists and results are not saved by the app.

## The people behind the addresses

A named address such as `jane.doe@company.com` is personal data in many countries, even when it is public. If you collect such addresses, you are normally the one responsible for them under the law. See [ACCEPTABLE_USE.md](ACCEPTABLE_USE.md).
