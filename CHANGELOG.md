# Changelog

## 2.0.0 (2026-12-28)

First public release. The app has been rewritten.

### Added

- Reads several pages per website, contact pages first
- Finds email links, Cloudflare-protected addresses, structured data and text such as `info [at] acme [dot] com`
- Checks by DNS that each mail domain can receive mail
- Shows the source, type and page for every address
- Pages, search, filters and sorting for results
- Settings for pages, link depth, websites at once, delay and timeout
- Filters for role addresses and the website's own domain
- Do-not-contact lists
- Pasted website lists, and automatic detection of the website column
- Export to CSV or JSON, or to a copy of your CSV with the emails added
- Command line version
- New icon and yellow, black and white design
- Privacy notice, acceptable use guidance and user guide

### Changed

- Follows `robots.txt` and waits between requests to the same website
- Identifies itself honestly to websites
- Checks security certificates by default

### Fixed

- Your original CSV is no longer overwritten
- Websites written without `https://` are no longer skipped
- File names such as `logo@2x.png` are no longer reported as emails
