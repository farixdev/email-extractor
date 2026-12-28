# LinkedIn posts

Attach `demo.mp4` to the first post. LinkedIn plays it muted, and the captions carry the story. Put the GitHub link in the post or the first comment.

## 1. Launch

You have 40 supplier websites in a spreadsheet and need a contact email for each one.

That usually means 40 tabs and a lot of copy and paste.

I built Email Extractor to do it for you, and it is now free and open source.

You give it a CSV of websites. It reads the public pages, contact pages first, and gives you back:

→ the emails each website publishes
→ the page each one came from
→ whether the domain can receive mail

It runs on your own computer. No account, no tracking, no upload.

It also follows robots.txt, supports do-not-contact lists and has a role-addresses-only mode for info@ and sales@ style contacts. Public data still deserves respect, so please use it lawfully.

Code and guide: https://github.com/farixdev/email-extractor

What would you want it to do next?

#OpenSource #Python #Automation

## 2. How it works

Finding emails on a website sounds like one line of regex. It isn't.

The first version of my Email Extractor was exactly that. Here is what it got wrong:

1. It read only the homepage. Emails usually live on the contact page.
2. It could mistake logo@2x.png for an email address.
3. It missed "info [at] company [dot] com" and Cloudflare-protected addresses.
4. It skipped any website written without https://.
5. It wrote over your original file.

Version 2 fixes all five. It also checks by DNS that each domain can receive mail, and shows the page every address came from.

It is free and open source: https://github.com/farixdev/email-extractor

What is a "simple" problem that surprised you?

#Python #SoftwareEngineering #OpenSource

## 3. Responsible use

"It's public, so I can use it" is not how privacy law works.

A work email with someone's name in it can be personal data under GDPR, even when it is on a public website.

So when I built Email Extractor, I put some limits in the tool itself:

→ robots.txt is always followed. There is no switch to turn it off
→ it identifies itself honestly to every website
→ a do-not-contact list keeps opt-outs out of your results
→ one checkbox leaves out named people and keeps info@ style addresses

The rest is up to the person using it: have a lawful reason, say who you are and honour opt-outs.

Free and open source: https://github.com/farixdev/email-extractor

How does your team handle opt-outs?

#Privacy #GDPR #OpenSource
