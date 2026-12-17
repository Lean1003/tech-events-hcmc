# HCMC events: tech, games & cosplay, general (free, runs on GitHub)

Every day at 6:17 (Vietnam time) GitHub runs `scrape.py`, which:

- collects upcoming events in Ho Chi Minh City and sorts them into three pages:
  - **Tech**: Meetup, Luma, allevents, Eventbrite, dev.events, festdiary and the GDG chapters (where **DevFest**, Build with AI and I/O Extended are posted)
    - a **Competitions & hackathons** filter (hackathons, coding challenges, ICPC, Olympic Tin học, CTFs), plus nationwide news about coding competitions, with newly announced ones marked **Registration open**
  - **Games & cosplay**: Valorant, League, TFT and Tốc Chiến tournaments from VNGGames, plus anime, cosplay and Japan festivals from festdiary, allevents, Meetup and Eventbrite
  - **University events** (a 🎓 **University** filter on every page): every GDG on Campus chapter in HCMC (found automatically each run), the event pages of UEH, TDTU, RMIT, UEL, UIT and Fulbright, the newest articles from HCMUS (IT faculty), HCMUTE, IUH, Saigon University, Open University, Hoa Sen, HIU, UFM, HUFLIT, TDMU, EIU and Bình Dương University, news searches for VGU, Bách Khoa, UTH, HUTECH, Văn Lang and Sư phạm (articles it has already checked are remembered in `checked_articles`, so it never reopens them), and student news (job fairs, seminars, contests)
  - **General**: everything else in the next 3 months, such as concerts, festivals, exhibitions, food, sports and social meetups (allevents, festdiary, Luma, Meetup)
- has four pages: `index.html` (start page), `tech.html`, `games.html` and `general.html`
- puts a **trust level** at the bottom of every card, with the reasons:
  - **High:** an official source (GDG, a university, VNGGames, the city government), or an event confirmed by two sites
  - **Medium:** a listing on Meetup, Luma, Eventbrite, dev.events or festdiary
  - **Low:** a copied listing (allevents), or scam-like wording or links (giveaways, airdrops, "việc nhẹ lương cao", bit.ly links)
  - the scoring is the `rate()` function in `scrape.py`, and the **High trust** filter shows only the safest events
- lists the **organizers and partners** on each card (from Meetup and Luma organizer data, GDG chapters, universities, and company names or "A x B" partners in the title; edit the `BRANDS` list to add companies)
- shows every event as a picture card (events with no picture get artwork instead)
- adds launch, deal, esports and cosplay headlines from Google News (each headline links straight to the real article and shows its picture, fading into the page; links and pictures are remembered in `news_cache`)
- splits the General page into sections: festivals & markets, music & shows, arts & exhibitions, ceremonies & galas, business & forums, food & drink, sports & outdoors, kids & family, social & meetups, classes & talks (edit `GENERAL_KINDS` in `scrape.py` to change them)
- updates `docs/events.json` and your website
- optionally messages you the new events on **Telegram**

It costs nothing. Public GitHub repositories get Actions and Pages for free, and it doesn't use Claude.

## Setup (about 10 minutes; easier on a computer)

1. **Create a GitHub account** at github.com if you don't have one.
2. **New repository:** click **+ → New repository**, name it `tech-events-hcmc`, choose **Public**, then **Create repository**.
3. **Upload the files:** click **uploading an existing file** and drag in everything from this folder, *including the `.github` folder*. Then **Commit changes**.
   - If `.github` won't upload (some browsers hide dot-folders), click **Add file → Create new file**, type `.github/workflows/update.yml` as the name, paste in the contents of that file and commit.
4. **Turn on the website:** go to **Settings → Pages → Source: Deploy from a branch**, then choose branch `main` and folder `/docs` and **Save**. A minute later your site is at `https://YOUR-NAME.github.io/tech-events-hcmc/`.
5. **Let the bot save updates:** go to **Settings → Actions → General → Workflow permissions**, choose **Read and write permissions** and **Save**.
6. **Test it now:** go to **Actions → Update HCMC tech events → Run workflow**. After about 2 minutes it should show a green tick.

## Phone alerts on Telegram (optional)

1. In Telegram, message **@BotFather**, send `/newbot` and follow the steps. It gives you a **token**.
2. Send any message to your new bot, then open `https://api.telegram.org/bot<TOKEN>/getUpdates` in a browser and copy the number after `"chat":{"id":`.
3. In GitHub go to **Settings → Secrets and variables → Actions → New repository secret** and add:
   - `TELEGRAM_BOT_TOKEN` = the token
   - `TELEGRAM_CHAT_ID` = the number

You'll get a message whenever new events are found (and a short summary every Monday), like "🗓 3 new HCMC tech events: …".

## Customising

- **Add or remove sources:** edit the lists at the top of `scrape.py` (`HCMC_PAGES`, `ALLEVENTS_PAGES`, `MIXED_PAGES`, `GDG_CHAPTERS`, `GDG_SEARCH`, `UNI_PAGES`, `UNI_DEEP`, `VNG_PAGES`, `NEWS_QUERIES`). Use `UNI_PAGES` for a school page that shows event dates in its list, and `UNI_DEEP` for a news page or `/feed/` whose dates are only inside the articles.
- **Bách Khoa (HCMUT), UTH, VGU, HUTECH, Văn Lang, Sư phạm:** their websites can't be read by a script (they build their news with JavaScript or don't answer requests from outside Vietnam), so they're covered by GDG on Campus chapters and news searches instead.
- **HCMC's new boundaries:** since July 2025 Bình Dương and Bà Rịa–Vũng Tàu are part of HCMC, so events there count as HCMC events.
- **Add an event by hand:** edit `docs/events.json` and copy the shape of an existing entry. `"cat"` is `"tech"`, `"games"` or `"general"`, and `"image"` is an optional picture link. It stays until its date passes.
- **Change the day or time:** edit the `cron` line in `.github/workflows/update.yml`. Times are in UTC (Vietnam is UTC+7): `17 23 * * *` is every day at 6:17 Vietnam time, `0 0 * * 1` is Mondays at 7:00.
- **What goes on which page** is set by the word lists in `scrape.py`: `GAME_RE` (games & cosplay), `TECH_RE` (tech), and `NOT_GAME_RE` (board games, sports and similar, which go to General). Everything else in HCMC goes to General, sorted by `GENERAL_KINDS`. To show General events further ahead, change `GENERAL_HORIZON`.
- **Run it on your PC:** `pip install requests beautifulsoup4 lxml`, then `python scrape.py`, then `python -m http.server 8000 --directory docs` and open http://localhost:8000.

## Good to know

- GitHub pauses scheduled workflows in repositories with no activity for 60 days. The bot commits every week (at least the "updated" date changes), so this shouldn't happen. If GitHub ever emails you about it, click the button in the email to turn the workflow back on.
- Websites change their layouts. If a source stops returning events, the others keep working, and the run log under **Actions** shows which one failed.
- For DevFest specifically, also click **Join** on the GDG Ho Chi Minh City and GDG Cloud HCMC pages at gdg.community.dev. Members get an email when a new event is posted.

## Facebook

Facebook, Instagram and Threads can't be read by a script: Facebook and Instagram send anyone who isn't signed in to a login page, Threads only loads posts with JavaScript in a browser, and their events APIs are closed. Many universities also post their events on their own website (UIT does, for example), and those pages are included. To catch events that are only posted on Facebook, follow the pages you care about (school, faculty, clubs, GDG) and turn on **Notifications → All posts** or **Events** for each one.
