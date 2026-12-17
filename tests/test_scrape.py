import json, os, sys, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import scrape

T = scrape.TODAY
d = lambda n: (T + dt.timedelta(days=n)).isoformat()
dd = lambda n: T + dt.timedelta(days=n)

HTML = f"""<html><script type="application/ld+json">
[{{"@type":"Event","name":"AI Builders Meetup","startDate":"{d(5)}T19:00:00+07:00",
  "image":["https://images.lumacdn.com/cover.jpg"],
  "location":{{"@type":"Place","name":"GEEK Hub","address":{{"addressLocality":"Ho Chi Minh City"}}}},"url":"/e/1"}},
 {{"@type":"Event","name":"Hanoi Only Event AI","startDate":"{d(5)}T19:00:00+07:00",
  "location":{{"name":"Hoan Kiem","address":{{"addressLocality":"Hanoi"}}}}}},
 {{"@type":"Event","name":"Old Event","startDate":"{d(-3)}"}},
 {{"@type":"Event","name":"Saigon Language Exchange","startDate":"{d(4)}","location":{{"name":"Tay Son Coffee"}},
   "image":"/images/fallbacks/redesign/group-cover-3-square.webp"}},
 {{"@type":"Event","name":"VALORANT Watch Party Saigon","startDate":"{d(6)}","location":{{"name":"Quận 1"}}}},
 {{"@type":"Event","name":"Boardgame Night - D10","startDate":"{d(6)}","location":{{"name":"Quận 10"}}}},
 {{"@graph":[{{"@type":["Event","BusinessEvent"],"name":"DevFest HCMC 2027 Summit","startDate":"{d(20)}T01:00:00Z",
  "endDate":"{d(20)}T10:00:00Z","location":{{"name":"Quận 1"}}}}]}}]
</script><script type="application/ld+json">{{broken</script></html>"""

def by_title(ev):
    return {e["title"]: e for e in ev}

def test_parse_scoped():
    ev = by_title(scrape.events_from_html(HTML, "https://www.meetup.com/x", True))
    assert set(ev) == {"AI Builders Meetup", "VALORANT Watch Party Saigon", "DevFest HCMC 2027 Summit",
                       "Saigon Language Exchange", "Boardgame Night - D10", "Old Event"}  # past ones are dropped in merge()
    assert ev["Saigon Language Exchange"]["cat"] == "general" and ev["Boardgame Night - D10"]["type"] == "social"
    m = ev["AI Builders Meetup"]
    assert m["time"] == "19:00" and m["url"] == "https://www.meetup.com/e/1"
    assert m["cat"] == "tech" and m["type"] == "meetup" and m["image"] == "https://images.lumacdn.com/cover.jpg"
    assert ev["DevFest HCMC 2027 Summit"]["type"] == "conference" and ev["DevFest HCMC 2027 Summit"]["time"] == "08:00"
    v = ev["VALORANT Watch Party Saigon"]
    assert v["cat"] == "games" and v["type"] == "esports"

def test_unscoped_needs_hcmc_venue():
    ev = by_title(scrape.events_from_html(HTML, "https://x.com", False))
    assert "Hanoi Only Event AI" not in ev and "AI Builders Meetup" in ev

def test_force_and_fallback_image():
    ev = by_title(scrape.events_from_html(HTML, "https://x.com", True, "tech"))
    assert "Saigon Language Exchange" in ev and "image" not in ev["Saigon Language Exchange"]

def test_classify():
    c = scrape.classify
    assert c("OTAKU YEAR END FESTIVAL 2026") == ("games", "cosplay")
    assert c("Giải đấu Đại Chiến Chảo Vàng TFT") == ("games", "esports")
    assert c("Japan Vietnam Style Expo 2027 anime") == ("games", "cosplay")
    assert c("Codex Hackathon: Ho Chi Minh City") == ("tech", "competition")
    assert c("Cuộc thi lập trình Code War 2027") == ("tech", "competition")
    assert c("Olympic Tin học Sinh viên Việt Nam 2027") == ("tech", "competition")
    assert c("ICPC Asia Ho Chi Minh City Regional") == ("tech", "competition")
    assert c("Saigon CTF 2027 - Capture The Flag") == ("tech", "competition")
    assert c("AI Coding Challenge for Students") == ("tech", "competition")
    assert c("Python Workshop for Beginners") == ("tech", "workshop")
    assert c("30-Day Fitness Challenge")[0] == "general"
    assert c("Boardgame Night") == ("general", "social")
    assert c("Mundo Lingo Saigon")[0] == "general"
    assert c("Friday English Speaking Social Meetup", "fun games and chat") == ("general", "social")
    assert c("Make It Happen Networking", allow_general=False) == (None, None)
    assert c("Lễ hội Trái cây Nam Bộ", "ứng dụng công nghệ", strict=True) == ("general", "festival")
    assert c("Coatings Expo Vietnam 2027 — Triển lãm công nghệ sơn", strict=True)[0] == "general"
    assert c("Concert Jack – Tuấn Tour 2027") == ("general", "music")
    assert c("Saigon Night Run 2027") == ("general", "sports")
    assert c("Triển lãm Van Gogh & Claude Monet")[0] in ("general",)
    assert c("Vietnam ICTComm 2027 — Triển lãm Viễn thông", strict=True)[0] == "tech"
    assert c("Beyond Festival 2027 by Hobby Horizon", "Cosplay Hub, Artist Alley", strict=True)[0] == "games"

ALLEV = f"""<ul><li class="event-card event-card-link" data-link="https://allevents.in/hcm/otaku/1" data-name="OTAKU YEAR END FESTIVAL 2026">
<div class="banner-cont" style="background:url(https://cdn-ip.allevents.in/s/abc.avif);background-size:cover;"></div>
<div class="date"> {dd(9).strftime('%a, %d %b, %Y')} - 08:00 AM </div>
<div class="location">Trung tâm Triển lãm Quốc tế SKY EXPO VIỆT NAM</div></li>
<li class="event-card" data-link="https://allevents.in/x/2" data-name="Ballet Nutcracker"><div class="date">{dd(3).strftime('%a, %d %b, %Y')}</div></li>
<li class="event-card" data-link="https://allevents.in/x/4" data-name="Far Future Gala"><div class="date">{dd(150).strftime('%a, %d %b, %Y')}</div></li>
<li class="event-card" data-link="https://allevents.in/x/3" data-name="AI Summit Hanoi"><div class="date">{dd(3).strftime('%a, %d %b, %Y')}</div><div class="location">Hà Nội</div></li></ul>"""

def test_allevents():
    ev = scrape.allevents(ALLEV, "https://allevents.in/ho-chi-minh-city/anime")
    assert [x["title"] for x in ev] == ["OTAKU YEAR END FESTIVAL 2026", "Ballet Nutcracker", "Far Future Gala"]
    assert ev[1]["cat"] == "general" and ev[1]["type"] == "arts"
    _, new = scrape.merge([], ev)
    assert "Far Future Gala" not in [x["title"] for x in new]  # general: next 90 days only
    e = ev[0]
    assert e["start"] == d(9) and e["time"] == "08:00" and e["cat"] == "games" and e["type"] == "cosplay"
    assert e["image"] == "https://cdn-ip.allevents.in/s/abc.webp"

VNG = f"""<a href="//community.vnggames.com/tournament/tft/27-12-2026-tp-ho-chi-minh-x.html">
<img src="https://cdn.vng/x.jpg">15/12/2026 [{dd(10).strftime('%d/%m/%Y')} | TP. HỒ CHÍ MINH] SIX COFFEE - STAR GAMING CHÍNH THỨC MỞ ĐĂNG KÝ GIẢI ĐẤU</a>
<a href="//community.vnggames.com/tournament/tft/19-12-2026-ha-noi-y.html">[{dd(2).strftime('%d/%m/%Y')} | HÀ NỘI] OEG GIẢI ĐẤU</a>"""

def test_vnggames(monkeypatch):
    monkeypatch.setattr(scrape, "get", lambda u: "")
    ev = scrape.vnggames(VNG, "https://community.vnggames.com/")
    assert len(ev) == 1
    e = ev[0]
    assert e["start"] == d(10) and e["title"].startswith("TFT: Six Coffee - Star Gaming Giải Đấu"), e["title"]
    assert e["cat"] == "games"
    assert e["image"] == "https://cdn.vng/x.jpg" and e["url"].startswith("https://community.vnggames.com/tournament/")

def test_vng_full_title(monkeypatch):
    page = '<meta property="og:title" content="Cộng đồng VNGGames:[20/12/2026 | TP. HỒ CHÍ MINH] SIX COFFEE - STAR GAMING CHÍNH THỨC MỞ ĐĂNG KÝ GIẢI ĐẤU ĐẠI CHIẾN CHẢO VÀNG"/>'
    monkeypatch.setattr(scrape, "get", lambda u: page)
    scrape._VNG_CACHE.clear()
    h = '<a href="//community.vnggames.com/tournament/tft/20-12-2026-tp-ho-chi-minh-g.html">[20/12/2026 | TP. HỒ CHÍ MINH] GALAXY ESPORTS CENTER CHÍNH T</a>'
    e = scrape.vnggames(h, "https://community.vnggames.com/")[0]
    assert e["title"] == "TFT: Six Coffee - Star Gaming Giải Đấu Đại Chiến Chảo Vàng", e["title"]

def test_dedupe():
    a = {"id": "a", "title": "TFT: Sgaming chính thức m", "url": "https://community.vnggames.com/t/1"}
    b = {"id": "b", "title": "TFT: Sgaming giải đấu đại chiến chảo vàng", "url": "https://community.vnggames.com/t/1"}
    assert [e["title"] for e in scrape.dedupe([a, b])] == [b["title"]]

def test_merge():
    old = [{"title": "Keep me", "start": d(3), "type": "meetup", "added": "2020-01-01"},
           {"title": "Gone", "start": d(-2), "type": "meetup"},
           {"title": "Weekly run", "start": "", "type": "recurring"}]
    fresh = scrape.events_from_html(HTML, "https://www.meetup.com/x", True)
    fresh.append({"title": "Keep me", "start": d(3), "type": "meetup", "image": "https://x/i.jpg"})
    ev, new = scrape.merge(old, fresh)
    t = [e["title"] for e in ev]
    assert "Gone" not in t and "Keep me" in t and "Weekly run" in t and "Old Event" not in t
    assert t.count("Keep me") == 1
    assert len(new) == 5 and all(e["added"] == T.isoformat() for e in new)
    k = next(e for e in ev if e["title"] == "Keep me")
    assert k["added"] == "2020-01-01" and k["image"] == "https://x/i.jpg" and k["cat"] == "tech"

def test_seed_json_valid():
    with open(scrape.DATA, encoding="utf-8") as f:
        data = json.load(f)
    assert data["events"] and all(e.get("cat") in ("tech", "games", "general") for e in data["events"])

def test_tidy_venue():
    assert scrape.tidy_venue("Ho Chi Minh City, , Ho Chi Minh City, Ho Chi Minh City") == "Ho Chi Minh City"
    assert scrape.tidy_venue("The Joi Factory, The Joi Factory, Thành phố Hồ Chí Minh") == "The Joi Factory, Thành phố Hồ Chí Minh"


def test_uni_date():
    u = scrape.uni_date
    assert u("Hội thảo 21/12/2026 tại UEH") == dt.date(2026, 12, 21)
    assert u("Information Day 17 Jan 2027") == dt.date(2027, 1, 17)
    assert u("Open day 17 - 18 Jan 2027") == dt.date(2027, 1, 17)
    assert u("diễn ra vào ngày 5 tháng 3 năm 2027") == dt.date(2027, 3, 5)
    assert u("không có ngày") is None

def test_university(monkeypatch):
    html = f"""<div class="item"><span>{dd(4).strftime('%d/%m/%Y')}</span>
      <a href="/su-kien/hoi-thao-ai-trong-giao-duc">[Sắp diễn ra] Hội thảo AI trong giáo dục đại học</a><img src="/img/a.jpg"></div>
      <div class="item"><span>{dd(-20).strftime('%d/%m/%Y')}</span><a href="/su-kien/le-tot-nghiep-cu">Lễ tốt nghiệp đợt tháng 11 đã diễn ra</a></div>
      <div class="item"><span>{dd(3).strftime('%d/%m/%Y')}</span><a href="/trang-chu-khac-hoan-toan">Trang chủ của trường đại học</a></div>
      <div class="item"><span>{dd(9).strftime('%d/%m/%Y')}</span><a href="/su-kien/ngay-hoi-viec-lam">Ngày hội việc làm sinh viên 2027</a></div>"""
    ev = scrape.university(html, "https://www.ueh.edu.vn/su-kien", "UEH", r"/su-kien/")
    t = {e["title"]: e for e in ev}
    assert set(t) == {"Hội thảo AI trong giáo dục đại học", "Ngày hội việc làm sinh viên 2027"}
    a = t["Hội thảo AI trong giáo dục đại học"]
    assert a["cat"] == "tech" and a["campus"] == "UEH" and a["start"] == d(4)
    assert a["image"] == "https://www.ueh.edu.vn/img/a.jpg" and a["url"] == "https://www.ueh.edu.vn/su-kien/hoi-thao-ai-trong-giao-duc"
    assert t["Ngày hội việc làm sinh viên 2027"]["cat"] == "general"

def test_campus_of():
    assert scrape.campus_of("https://gdg.community.dev/gdg-on-campus-university-of-information-technology-ho-chi-minh-city-vietnam/") == "University Of Information Technology"
    assert scrape.campus_of("https://gdg.community.dev/gdg-ho-chi-minh-city/") == ""


def test_orgs():
    assert scrape.org_names({"@type": "Organization", "name": "🍜 Lounge Asia | Asian Socials"}) == ["Lounge Asia | Asian Socials"]
    assert scrape.org_names({"name": "Lịch Lễ Hội Việt Nam"}) == []
    assert scrape.title_orgs("Nghiên Connect #7 x MEXC Foundation: Hackathon không khó!") == ["MEXC", "Nghiên Connect #7", "MEXC Foundation"]
    assert scrape.merge_orgs(["MEXC"], ["Nghiên Connect #7", "MEXC Foundation"]) == ["MEXC", "Nghiên Connect #7"]
    assert "Google" in scrape.title_orgs("Build with AI by Google Developer Groups")
    assert scrape.gdg_name("https://gdg.community.dev/gdg-cloud-hcmc/") == "GDG Cloud HCMC"

def test_trust():
    r = lambda **k: scrape.rate({"id": "x-2027-01-01", "title": "Event", "url": "https://a.com/e", **k})[0]
    assert r(source="GDG") == "high"
    assert r(source="meetup.com") == "medium"
    assert r(source="meetup.com", orgs=["AI Saigon"]) == "medium"
    assert r(source="meetup.com", orgs=["AI Saigon"], seen_on=["meetup.com", "luma.com"]) == "high"
    assert r(source="UEH", campus="UEH") == "high"
    assert r(source="allevents.in") == "low"
    assert r(source="allevents.in", seen_on=["allevents.in", "luma.com"]) == "medium"
    assert r(source="GDG", title="Free iPhone giveaway") == "low"
    assert r(source="luma.com", title="Crypto AIRDROP giveaway night") == "low"
    assert r(source="luma.com", url="https://bit.ly/xyz") == "low"
    assert scrape.rate({"id": "pango-summit-2026", "title": "Pango Summit", "url": "https://a.com", "source": "allevents.in"})[0] == "medium"

def test_dedupe_tracks_sites():
    a = {"id": "e-1", "title": "AI Night", "url": "https://luma.com/a", "source": "luma.com", "orgs": ["AI Saigon"]}
    b = {"id": "e-1", "title": "AI Night", "url": "https://meetup.com/b", "source": "meetup.com"}
    (e,) = scrape.dedupe([a, b])
    assert e["also_on"] == ["meetup.com"] and e["orgs"] == ["AI Saigon"]
    ev, new = scrape.merge([], [dict(e, start=d(3))])
    assert ev[0]["seen_on"] == ["luma.com", "meetup.com"]


def test_uit_posted_dates():
    post = T.strftime('%d-%m-%Y')
    html = f"""<div><span>{post}</span><a href="/bai-viet/seapp"><img alt="x"></a>
      <a href="/bai-viet/seapp">Triển lãm ứng dụng SEAPP 2026 của Khoa Công nghệ Phần mềm UIT</a>
      <p>tổ chức triển lãm lúc 9h30 ngày {dd(1).strftime('%d/%m/%Y')} tại Tầng 7, Tòa nhà E</p></div>
      <div><span>{post}</span><a href="/bai-viet/sting">Sting Gaming Arena tại UIT: sự kiện gaming miễn phí cho sinh viên ngày {dd(1).strftime('%d/%m/%Y')}</a></div>
      <div><span>{post}</span><a href="/bai-viet/chuc-mung">Chúc mừng nhóm sinh viên UIT đạt giải Ba tại cuộc thi Khởi nghiệp</a></div>
      <div><span>{post}</span><a href="/bai-viet/research-day-poster">Cung cấp dịch vụ in ấn Poster cho sự kiện Research Day 2026</a></div>
      <div><span>{post}</span><a href="/bai-viet/hoi-thao-khong-ngay">Hội thảo chuyển đổi số trong giáo dục đại học</a></div>"""
    ev = {e["title"]: e for e in scrape.university(html, "https://www.uit.edu.vn/tin-tuc-su-kien", "UIT", r"uit\.edu\.vn/bai-viet/", "posted")}
    assert set(ev) == {"Triển lãm ứng dụng SEAPP 2026 của Khoa Công nghệ Phần mềm UIT",
                       "Sting Gaming Arena tại UIT: sự kiện gaming miễn phí cho sinh viên ngày " + dd(1).strftime('%d/%m/%Y')}, set(ev)
    assert all(e["start"] == d(1) for e in ev.values())
    sting = next(e for t, e in ev.items() if t.startswith("Sting"))
    assert sting["cat"] == "games" and "Sting" in scrape.title_orgs(sting["title"])


def test_deep_reader(monkeypatch):
    listing = f"""<body class="mega-menu-main_navigation"><div class="menuMb:mt-[120px]"><nav><a href="/tin-tuc/gioi-thieu-ve-khoa-cntt-cua-truong">Giới thiệu về Khoa Công nghệ Thông tin của trường</a></nav>
      <a href="/tin-tuc/d/hoi-thao-ai-va-du-lieu-lon-2027">Hội thảo Trí tuệ nhân tạo và Dữ liệu lớn 2027 cho sinh viên</a>
      <a href="/tin-tuc/d/chuc-mung-sinh-vien-dat-giai-olympic">Chúc mừng sinh viên đạt giải Olympic Tin học toàn quốc</a></div>"""
    article = f"""<html><head><title>Khoa Công Nghệ Thông Tin - Trường ĐH KHTN</title>
      <meta property="og:title" content="Khoa Công Nghệ Thông Tin - Trường ĐH KHTN"></head>
      <body><article>Ngày đăng: {T.strftime('%d/%m/%Y')}. Hội thảo diễn ra vào ngày {dd(6).strftime('%d/%m/%Y')} tại cơ sở Nguyễn Văn Cừ.</article></body></html>"""
    opened = []
    monkeypatch.setattr(scrape, "get", lambda u: (opened.append(u), article)[1])
    checked = set()
    ev = scrape.university_deep(listing, "https://www.fit.hcmus.edu.vn/", "HCMUS (FIT)", r"fit\.hcmus\.edu\.vn/tin-tuc/", checked)
    assert [e["title"] for e in ev] == ["Hội thảo Trí tuệ nhân tạo và Dữ liệu lớn 2027 cho sinh viên"]
    assert ev[0]["start"] == d(6) and ev[0]["cat"] == "tech" and ev[0]["campus"] == "HCMUS (FIT)"
    assert len(opened) == 1                      # the congrats post and the menu link were never opened
    assert scrape.university_deep(listing, "https://www.fit.hcmus.edu.vn/", "HCMUS (FIT)", r"fit\.hcmus\.edu\.vn/tin-tuc/", checked) == []
    assert len(opened) == 1                      # already-read articles are skipped next run


def test_merged_hcmc_and_us_dates():
    assert scrape.city_ok("Vietnamese-German University, Thủ Dầu Một, Bình Dương", False)
    assert scrape.city_ok("Bãi Sau, Vũng Tàu", False)
    assert not scrape.city_ok("Hồ Gươm, Hà Nội", True)
    assert scrape.uni_date("Commencement 2027 June 7, 2027, 06:00") == dt.date(2027, 6, 7)
    html = f"""<a href="/events/sensing-photography-vietnam">Sensing Photography: Vietnam &amp; Global Photography {dd(5).strftime('%B')} {dd(5).day}, {dd(5).year}, 18:00</a>"""
    (e,) = scrape.university(html, "https://fulbright.edu.vn/events/", "Fulbright University", r"fulbright\.edu\.vn/events/[a-z0-9-]{8,}")
    assert e["title"] == "Sensing Photography: Vietnam & Global Photography" and e["time"] == "18:00" and e["start"] == d(5)


def test_article_posting_date_is_not_event(monkeypatch):
    news = f"""<html><head><meta property="og:title" content="Sinh viên ra mắt mô hình robot mới">
      <meta property="article:published_time" content="{d(0)}T08:00:00+07:00"></head>
      <body><article>Ngày {T.strftime('%d/%m/%Y')}, sinh viên đã giới thiệu robot.</article></body></html>"""
    event = news.replace("đã giới thiệu robot.", f"đã giới thiệu robot. Triển lãm diễn ra vào ngày {dd(4).strftime('%d/%m/%Y')}.")
    monkeypatch.setattr(scrape, "get", lambda u: news)
    assert scrape.article_event("https://x.edu.vn/a", "X", set()) is None
    monkeypatch.setattr(scrape, "get", lambda u: event)
    e = scrape.article_event("https://x.edu.vn/b", "X", set())
    assert e and e["start"] == d(4)
    assert scrape.NOT_EVENT_RE.search("Bệnh viện Đại học Quốc tế Hồng Bàng làm việc cùng Bệnh viện")
    assert scrape.NOT_EVENT_RE.search("25 sinh viên HIU được chọn nhận học bổng 1 tỉ đồng")


def test_general_kinds():
    c = scrape.classify
    assert c("Gala vinh danh WeYoung Awards 2026") == ("general", "ceremony")
    assert c("Vietnam Investment Forum 2027 - TP HCM") == ("general", "business")
    assert c("Hội hoa Xuân Tao Đàn lần thứ 47 — 2027") == ("general", "festival")
    assert c("Ha Giang Ultra Trail") == ("general", "sports")
    assert c("WINTER CAMP 2026 (DISTRICT 2 & 7)") == ("general", "family")
    assert c("NO COVER Vol.27 @ MOONEY'S SAIGON") == ("general", "music")
    assert not scrape.city_ok("Làng Hương Nha, xã Tam Thanh, Phú Thọ", False)
    assert scrape.city_ok("Nhà thi đấu Phú Thọ, Quận 11", False)

def test_news_pictures(monkeypatch):
    calls = []
    monkeypatch.setattr(scrape, "gnews_real_url", lambda u: (calls.append(u), "https://vnexpress.net/a")[1])
    monkeypatch.setattr(scrape, "og_image", lambda u: "https://img/a.jpg")
    items = [{"url": "https://news.google.com/rss/articles/ABC"}]
    cache = {}
    scrape.news_pictures(items, cache)
    assert items[0]["link"] == "https://vnexpress.net/a" and items[0]["image"] == "https://img/a.jpg"
    scrape.news_pictures([{"url": "https://news.google.com/rss/articles/ABC"}], cache)
    assert len(calls) == 1   # cached next run
