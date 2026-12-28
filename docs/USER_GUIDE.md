# User guide

## Prepare your list

Use a CSV with one website per row and a header row. Columns named `website`, `url`, `domain` or similar are detected. For any other name, choose the column in the app or pass `--column`.

`acme.com` and `https://acme.com/about` both work. Commas, semicolons and tabs are accepted as separators.

## Choose settings

| Setting | When to change it |
| --- | --- |
| Pages per website | Raise it for large sites. Lower it for quick runs |
| Link depth | 0 reads only the address you give |
| Websites at once | Lower it on a slow connection |
| Delay | Raise it to be gentler on small websites |
| Timeout | Raise it if many websites time out |
| Check mail domains | Leave on unless DNS is blocked on your network |
| Role addresses only | Turn on to leave out named people |
| Website's own domain only | Turn on to drop addresses such as gmail.com ones |
| Allow invalid certificates | Only for websites you trust. It resets to off each time you open the app |
| Do-not-contact list | A text file with one email or domain per line. See [the example](../examples/do-not-contact.txt). Load it again each time you open the app |

## Read the results

**Emails** lists each address once per website, with these columns:

- **Type**: *Role* is a shared address such as `info@`. *Personal* is everything else.
- **Source**: how the address was found. *Email link* is the most reliable and *Obfuscated text* the least.
- **Mail domain**: *Valid* domains can receive mail. *Unknown* means DNS did not answer. Invalid domains are left out.
- **Found on**: the page to check, or to cite if someone asks where you got the address.

**Websites** lists the outcome for each website:

| Status | Meaning |
| --- | --- |
| Found | At least one address was kept |
| No emails | Pages were read, but nothing was found or your filters removed it |
| Blocked | `robots.txt` asks automated tools to stay out |
| Failed | The website could not be read. **Detail** gives the reason |
| Stopped | You stopped the run first |

Select a column heading to sort. **Copy** takes the selected rows, or every address in the current search if none are selected. Exports contain all results, whatever the search shows.

## Fix common problems

| Problem | Try this |
| --- | --- |
| Many websites timed out | Raise the timeout and lower websites at once |
| HTTP 403 | The website refuses automated tools. Visit it yourself |
| No emails, but you can see one | It may be added by JavaScript or be an image |
| The file could not be saved | Close it in Excel and export again |
| Security certificate problem | Check the address in your browser before you allow invalid certificates |
