#!/usr/bin/env python3
"""Weekly HCMC events updater: tech, games/esports/cosplay and general events.

Collects upcoming events in Ho Chi Minh City from public event pages
(Meetup, Luma, allevents, Eventbrite, dev.events, festdiary, GDG chapters,
VNGGames tournaments), sorts them into three pages (Tech / Games & cosplay / General),
grabs a picture for each, adds related news headlines from Google News,
writes docs/events.json and optionally sends the new ones to Telegram.

Runs on GitHub Actions or your own PC for free. No Claude or paid API needed.
"""
import json, os, re, sys, time, unicodedata, datetime as dt
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "docs", "events.json")
TZ = dt.timezone(dt.timedelta(hours=7))  # Asia/Ho_Chi_Minh
TODAY = dt.datetime.now(TZ).date()
HORIZON = TODAY + dt.timedelta(days=200)
GENERAL_HORIZON = TODAY + dt.timedelta(days=90)  # general events: next 3 months only
# A normal browser identity: some sites (allevents) refuse plain scripts.
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
      "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
      "Accept-Language": "en-US,en;q=0.9,vi;q=0.8"}

# ---------------------------------------------------------------- sources --
# Add or remove lines freely. A source that fails is skipped; the rest run.

# Pages that only list HCMC events (events naming another city are dropped).
HCMC_PAGES = [
    "https://www.meetup.com/find/vn--thanh-pho-ho-chi-minh/?categoryId=546",
    "https://www.meetup.com/find/?location=vn--thanh-pho-ho-chi-minh&source=EVENTS&keywords=tech",
    "https://www.meetup.com/find/?location=vn--thanh-pho-ho-chi-minh&source=EVENTS&keywords=AI",
    "https://www.meetup.com/find/?location=vn--thanh-pho-ho-chi-minh&source=EVENTS&keywords=gaming",
    "https://www.meetup.com/find/?location=vn--thanh-pho-ho-chi-minh&source=EVENTS&keywords=anime",
    "https://www.meetup.com/find/vn--thanh-pho-ho-chi-minh/",
    "https://luma.com/ho-chi-minh-city",
    "https://www.eventbrite.com/d/vietnam--ho-chi-minh-city/technology--events/",
    "https://www.eventbrite.com/d/vietnam--ho-chi-minh-city/gaming/",
    "https://www.eventbrite.com/d/vietnam--ho-chi-minh-city/cosplay/",
]
# allevents.in category pages for HCMC (they use their own card layout).
ALLEVENTS_PAGES = [
    "https://allevents.in/ho-chi-minh-city/technology",
    "https://allevents.in/ho-chi-minh-city/business",
    "https://allevents.in/ho-chi-minh-city/gaming",
    "https://allevents.in/ho-chi-minh-city/anime",
    # general events
    "https://allevents.in/ho-chi-minh-city/all",
    "https://allevents.in/ho-chi-minh-city/music",
    "https://allevents.in/ho-chi-minh-city/festivals",
    "https://allevents.in/ho-chi-minh-city/art",
    "https://allevents.in/ho-chi-minh-city/food-drinks",
    "https://allevents.in/ho-chi-minh-city/workshops",
    "https://allevents.in/ho-chi-minh-city/sports",
    "https://allevents.in/ho-chi-minh-city/parties",
]
# Pages that mix in other cities or online events: only HCMC venues are kept.
MIXED_PAGES = [
    "https://dev.events/meetups/AS/VN/Ho_Chi_Minh_City/tech",
    "https://dev.events/AS/VN/Ho_Chi_Minh_City/tech",
    "https://festdiary.com/vi/vietnam/",
]
# Google Developer Groups chapters (DevFest, Build with AI, I/O Extended...).
GDG_CHAPTERS = [
    "https://gdg.community.dev/gdg-ho-chi-minh-city/",
    "https://gdg.community.dev/gdg-cloud-hcmc/",
    "https://gdg.community.dev/gdg-on-campus-fpt-university-ho-chi-minh-city-vietnam/",
    "https://gdg.community.dev/gdg-on-campus-vnu-hcm-university-of-science-ho-chi-minh-city-vietnam/",
    "https://gdg.community.dev/gdg-on-campus-ho-chi-minh-city-university-of-technology-vnuhcm-ho-chi-minh-city/",
]
# The GDG directory is searched every run, so new HCMC chapters (incl. every
# "GDG on Campus" university chapter) are picked up automatically.
GDG_SEARCH = ["Ho Chi Minh", "HCMC", "HCM", "Binh Duong", "Vung Tau"]

# University event pages: (page, school, which links are events).
# Only items dated today or later are kept, so past news on these pages is ignored.
UNI_PAGES = [
    ("https://www.ueh.edu.vn/su-kien", "UEH", r"/su-kien/"),
    ("https://tdtu.edu.vn/su-kien", "TDTU", r"/su-kien/"),
    ("https://www.rmit.edu.vn/events", "RMIT", r"/events/"),
    ("https://www.uel.edu.vn/su-kien", "UEL", r"uel\.edu\.vn/[a-z0-9-]{15,}"),
    ("https://fulbright.edu.vn/events/", "Fulbright University", r"fulbright\.edu\.vn/events/[a-z0-9-]{8,}"),
    # UIT's dates on cards are posting dates, so only dates written in the text count ("posted")
    ("https://www.uit.edu.vn/tin-tuc-su-kien", "UIT", r"uit\.edu\.vn/bai-viet/", "posted"),
]
# Schools whose lists show no event dates: the bot opens their newest articles
# (only ones it hasn't read before) and looks for "ngày …" / "Thời gian: …" in the text.
# A page ending in /feed/ is read as an RSS news feed.
UNI_DEEP = [
    ("https://www.fit.hcmus.edu.vn/", "HCMUS (FIT)", r"fit\.hcmus\.edu\.vn/tin-tuc/"),
    ("https://hcmute.edu.vn/bai-viet/danh-muc/su-kien", "HCMUTE", r"hcmute\.edu\.vn/bai-viet/"),
    ("https://iuh.edu.vn/", "IUH", r"iuh\.edu\.vn/vi/(su-kien|tin-tuc)/"),
    ("https://sgu.edu.vn/feed/", "SGU", r"sgu\.edu\.vn/"),
    ("https://ou.edu.vn/feed/", "Open University", r"ou\.edu\.vn/"),
    ("https://www.hoasen.edu.vn/feed/", "Hoa Sen University", r"hoasen\.edu\.vn/"),
    ("https://hiu.vn/tin-tuc/", "HIU (Hồng Bàng)", r"hiu\.vn/tin-tuc/"),
    ("https://ufm.edu.vn/", "UFM", r"ufm\.edu\.vn/.+\.html"),
    ("https://huflit.edu.vn/tin-tuc/", "HUFLIT", r"huflit\.edu\.vn/"),
    ("https://tdmu.edu.vn/tin-tuc", "TDMU", r"tdmu\.edu\.vn/tin-tuc/"),
    ("https://eiu.edu.vn/tin-tuc/", "EIU", r"eiu\.edu\.vn/"),
    ("https://bdu.edu.vn/tin-tuc", "Bình Dương University", r"bdu\.edu\.vn/"),
]
NOT_EVENT_RE = re.compile(r"chúc mừng|đạt giải|giành giải|thông báo (kết quả|tuyển)|cung cấp dịch vụ|mời chào giá|"
                          r"báo giá|tuyển dụng (giảng viên|viên chức|nhân sự)|kết quả|vinh danh|đã diễn ra|tổng kết|"
                          r"thông báo (nộp|v/v|về việc|lịch|đăng ký học)|gia hạn|học phí|học phần|lịch thi|"
                          r"học bổng|xét tốt nghiệp|nghỉ tết|nghỉ lễ|lịch công tác|lịch tuần|làm việc (cùng|với)|ký kết|"
                          r"tiếp đón|tiếp và làm việc|thăm và làm việc|lịch tuyển sinh|thông tin tuyển sinh|điểm chuẩn|"
                          r"phương án tuyển sinh|bản tin|cáo phó|tuyển dụng", re.I)
EVENT_DATE = re.compile(r"(?:ngày|vào|lúc[^,.]{0,15}ngày|diễn ra[^,.]{0,20}|thời gian\s*:[^\n]{0,25}?|on)\s+(\d{1,2}[/.-]\d{1,2}[/.-]20\d\d|\d{1,2}\s+tháng\s+\d{1,2}(?:\s+năm\s+20\d\d)?|\d{1,2}/\d{1,2}\b)", re.I)

# VNGGames community: Valorant, League, TFT, Tốc Chiến tournaments & offline events.
VNG_PAGES = [
    "https://community.vnggames.com/",
    "https://community.vnggames.com/game/tournament/val.html",
    "https://community.vnggames.com/game/tournament/lol.html",
    "https://community.vnggames.com/game/tournament/tft.html",
]
# Google News searches: launches, tech fairs and deals, plus esports/cosplay news.
# (search, page): page None = decide from the headline's words.
NEWS_QUERIES = [
    ("sự kiện công nghệ TP.HCM", None),
    ("ra mắt sản phẩm công nghệ TP.HCM", None),
    ("khuyến mãi điện thoại laptop TP.HCM", None),
    ("giải đấu Valorant Liên Minh TP.HCM", None),
    ("lễ hội cosplay anime TP.HCM", None),
    ("lễ hội sự kiện cuối tuần TP.HCM", "general"),
    ("ngày hội việc làm sinh viên TP.HCM", "campus"),
    ("hội thảo sinh viên đại học TP.HCM", "campus"),
    ("cuộc thi sinh viên TP.HCM 2027", "campus"),
    ("Đại học Khoa học Tự nhiên TP.HCM sinh viên sự kiện", "campus"),
    ("Đại học Bách khoa TP.HCM sinh viên sự kiện", "campus"),
    ("Đại học Giao thông vận tải TP.HCM sinh viên", "campus"),
    ("HCMUTE sinh viên sự kiện", "campus"),
    ("Đại học Việt Đức VGU sinh viên", "campus"),
    ("HUTECH sinh viên sự kiện", "campus"),
    ("Đại học Văn Lang sinh viên sự kiện", "campus"),
    ("Đại học Sư phạm TP.HCM sinh viên", "campus"),
    ("Đại học Kinh tế TP.HCM UEH sinh viên sự kiện", "campus"),
    ("cuộc thi lập trình 2027", "tech"),
    ("hackathon Việt Nam", "tech"),
    ("Olympic Tin học sinh viên ICPC", "tech"),
]
EVENT_WORDS_RE = re.compile(r"lễ hội|sự kiện|festival|concert|hòa nhạc|liveshow|triển lãm|hội chợ|"
                            r"countdown|bắn pháo hoa|phố đi bộ|chợ phiên|giải chạy|marathon", re.I)

# ------------------------------------------------------------ word lists --
HCMC_RE = re.compile(r"h[oồ]\s*ch[ií]\s*minh|\bhcm|tp\.?\s*hcm|s[aà]i\s*g[oò]n|th[uủ]\s*đ[uứ]c|thu duc|"
                     r"quận\s*\d|district\s*\d|sky expo|secc|(nhà thi đấu|sân vận động|svđ)\s+phú thọ|bình thạnh|tân bình|gò vấp|phú nhuận|"
                     # since July 2025 these are part of HCMC too
                     r"b[iì]nh\s*d[uư][oơ]ng|binh duong|thủ dầu một|thu dau mot|dĩ an|di an|thuận an|thuan an|"
                     r"bến cát|ben cat|tân uyên|vũng tàu|vung tau|bà rịa|ba ria|côn đảo|con dao", re.I)
OTHER_CITY_RE = re.compile(r"h[aà]\s*n[oộ]i|\bhanoi|đ[aà]\s*n[aẵ]ng|da nang|h[aả]i ph[oò]ng|c[aầ]n th[oơ]|"
                           r"nha trang|hu[eế]\b|đà lạt|da lat|(tỉnh|xã|đền hùng)[^,]{0,30}phú thọ|phú thọ$|hà giang|ha giang|mèo vạc|"
                           r"lào cai|sa ?pa|ninh bình|ninh binh|hạ long|ha long|quảng ninh|nghệ an|thanh hóa|"
                           r"quy nhơn|quy nhon|phú quốc|phu quoc|tây ninh|đồng nai|long an|tiền giang|bến tre|"
                           r"singapore|bangkok|kuala lumpur|"
                           r"jakarta|manila|tokyo|seoul|london|berlin", re.I)
TECH_RE = re.compile(
    r"\b(ai|a\.i\.|tech|dev|devs|developers?|code|coding|coder|software|engineer\w*|data|cloud|aws|azure|"
    r"gcp|google|startups?|founders?|product (manager|management|people)|hackathon|hack|web3|blockchain|crypto|defi|ux|ui|"
    r"ux designers?|ui designers?|scrum|agile|python|javascript|js|react|java|golang|rust|devops|security|cyber|"
    r"robot\w*|iot|saas|fintech|ecommerce|shopify|digital|llms?|gpt|claude (ai|code)|anthropic|openai|agents?|automation|"
    r"no-code|nocode|maker|semiconductor|chip|innovation|machine learning|ml|vibe|devfest|gdg|gdgoc|"
    r"wtm|io extended|electronics|smartphone|laptop|gadget|ict|edtech|edutech|fintech|proptech|e-?sports)\b|công nghệ|lập trình|khởi nghiệp|"
    r"chuyển đổi số|dữ liệu|trí tuệ nhân tạo|phần mềm|kỹ thuật số|đổi mới sáng tạo|"
    r"cuộc thi lập trình|thi lập trình|olympic tin học|tin học trẻ|icpc|capture the flag|\bctf\b|"
    r"competitive programming|code ?war|coding (challenge|contest|battle|competition)", re.I)
GAME_RE = re.compile(
    r"valorant|\bvct\b|league of legends|liên minh|\blmht\b|\blol\b|\btft\b|đấu trường chân lý|"
    r"tốc chiến|wild rift|liên quân|arena of valor|\baov\b|pubg|free fire|mobile legends|\bmlbb\b|"
    r"dota|counter[- ]?strike|\bcs2\b|genshin|honkai|star rail|pokemon|pokémon|yu-?gi-?oh|\btcg\b|"
    r"e-?sports?|thể thao điện tử|game thủ|gamers?|gaming|video ?games?|\bgame\b|playleague|"
    r"watch party|cosplay|anime|manga|otaku|wibu|comic|vtuber|j-?pop|fandom|hobby|gundam|figure|"
    r"japan.{0,20}(expo|festival|style)|lễ hội nhật|nhật bản.{0,15}lễ hội|playstation|nintendo|xbox|"
    r"steam|arcade|retro game|fighting game|tekken|street fighter", re.I)
# Words strong enough to trust even when they only appear in an event's description.
STRONG_GAME_RE = re.compile(r"valorant|league of legends|liên minh huyền thoại|\blmht\b|đấu trường chân lý|"
                            r"tốc chiến|liên quân|e-?sports|thể thao điện tử|cosplay|anime|manga|otaku|vtuber", re.I)
STRONG_TECH_RE = re.compile(r"\b(developers?|software|programming|coding|hackathon|machine learning|"
                            r"artificial intelligence|data science|cloud computing|blockchain|web3|startups?|"
                            r"ai|ict|robotics?|smart (city|factory|tech)|semiconductor|telecom\w*|edu ?tech|"
                            r"fintech|cyber ?security|devfest|gdg|icpc|ctf|olympiad)\b|lập trình|olympic tin học|trí tuệ nhân tạo|"
                            r"chuyển đổi số|viễn thông|khởi nghiệp|bán dẫn", re.I)
NOT_GAME_RE = re.compile(r"board ?games?|boardgame|mahjong|chess|cờ vua|bida|billiard|pickle ?ball|"
                         r"badminton|cầu lông|bóng đá|football|golf", re.I)
TECH_KINDS = [
    ("competition", r"hackathon|challenge|contest|competition|olympiad|olympic|icpc|\bctf\b|"
                    r"capture the flag|cuộc thi|thi lập trình|code ?war|coding battle|game jam|"
                    r"datathon|ideathon|cup\b|championship|giải thưởng|tranh tài"),
    ("promo", r"sale|khuyến mãi|khuyen mai|ưu đãi|deal|giảm giá|ra mắt|launch|mega|shopping"),
    ("workshop", r"workshop|hands-on|codelab|bootcamp|thực hành|study jam|masterclass|"
                 r"training|khóa học|khoá học|course"),
    ("conference", r"summit|conference|devfest|expo|triển lãm|hội nghị|hội thảo|forum|festival|"
                   r"day 20\d\d|extended|build with ai"),
]
GAME_KINDS = [
    ("cosplay", r"cosplay|anime|manga|otaku|wibu|comic|vtuber|j-?pop|fandom|hobby|gundam|japan|nhật"),
    ("esports", r"giải đấu|tournament|cup|league|championship|vô địch|chung kết|finals?|vct|vcs|"
                r"showmatch|watch party|đại chiến|thi đấu|qualifier"),
]
GENERAL_KINDS = [
    ("ceremony", r"gala|awards?\b|lễ trao giải|trao giải|vinh danh|tôn vinh|lễ kỷ niệm|kỷ niệm|tri ân|"
                 r"tưởng niệm|lễ khai mạc|lễ tốt nghiệp|commencement|graduation|convocation|húy nhật|lễ giỗ"),
    ("business", r"forum|diễn đàn|summit|investment|đầu tư|kinh tế|business|doanh nghiệp|banking|ngân hàng|"
                 r"financ\w*|tài chính|management|quản trị|real estate|bất động sản|immigration|startup|"
                 r"entrepreneur|khởi nghiệp|trade show|hội chợ thương mại|b2b|hortex|connect\b"),
    ("music", r"concert|live ?show|liveshow|live music|\blive\b|session|house night|techno|showcase|"
              r"fan ?con|\bshow\b|battle|vol\.?\s*\d|open decks|presents|rock|metal|văn nghệ|"
              r"fan ?meeting|fanmeet|hip ?hop|r&b|rave|hòa nhạc|nhạc|music|dj\b|band|acoustic|jazz|"
              r"rap|edm|tour|show diễn|orchestra|giao hưởng|recital|piano|opera"),
    ("festival", r"festival|lễ hội|fest\b|countdown|tết|noel|christmas|giáng sinh|new year|năm mới|"
                 r"hội hoa|hội xuân|\bxuân\b|vía|thần tài|làng nghề|đặc sản|ngày hội|hội \w+ 20\d\d|"
                 r"carnival|hội chợ|fair|market|chợ|bazaar|expo|triển lãm quốc tế"),
    ("arts", r"exhibition|triển lãm|art|nghệ thuật|gallery|theatre|theater|kịch|ballet|dance|múa|"
             r"film|phim|cinema|museum|bảo tàng|photography|nhiếp ảnh|poetry|comedy|hài|stand-?up"),
    ("food", r"food|ẩm thực|wine|rượu vang|beer|bia|cocktail|dinner|brunch|buffet|tasting|coffee|cà phê|"
             r"wagyu|\băn\b|bếp|"
             r"bbq|cooking|nấu ăn|bakery"),
    ("family", r"camp\b|winter camp|summer camp|kids?\b|children|trẻ em|thiếu nhi|family|gia đình|"
               r"mầm non|học sinh"),
    ("sports", r"adventure|trip\b|trekking|road ?trip|trail|ultra|waterfall|thác|national park|vườn quốc gia|"
               r"village|hilltop|hiking|day tour|đi bộ|walk(ing)?\b|outdoor|run\b|running|marathon|giải chạy|yoga|pickle ?ball|badminton|cầu lông|football|bóng đá|"
               r"fitness|gym|cycling|đạp xe|swim|bơi|tennis|golf|hiking|trekking|camping|boxing|"
               r"martial|võ|fencing|climbing|race"),
    ("social", r"meetup|exchange|language|networking|club|speed dating|board ?games?|boardgame|"
               r"opening|anniversary|gathering|circle|singles|シングル|mundo lingo|agora|"
               r"mahjong|chess|book|social|friends|hangout|party|tiệc|mingle|community"),
    ("learning", r"eco-?printing|diy|craft|thủ công|information day|info ?session|open day|tư vấn tuyển sinh|workshop|bootcamp|class|course|khóa học|khoá học|talk|seminar|hội thảo|lớp|học|training|"
                 r"masterclass|webinar|tọa đàm"),
]
GENERIC_IMG = re.compile(r"/fallbacks?/|og-image\.jpg$|default|placeholder|logo", re.I)


# --------------------------------------------------------------- helpers --
def get(url):
    try:
        r = requests.get(url, headers=UA, timeout=25)
        r.raise_for_status()
        if "charset" not in r.headers.get("content-type", "").lower():
            r.encoding = "utf-8"   # festdiary etc. send no charset
        return r.text
    except Exception as e:  # one bad source must never stop the run
        print(f"  ! {url}: {str(e)[:120]}", file=sys.stderr)
        return ""


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def to_date(v):
    if not v:
        return None
    try:
        d = dt.datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        return (d.astimezone(TZ) if d.tzinfo else d).date()
    except ValueError:
        m = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(v))
        return dt.date(*map(int, m.groups())) if m else None


def to_time(v):
    try:
        d = dt.datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        if d.tzinfo:
            d = d.astimezone(TZ)
        return "" if (d.hour, d.minute) == (0, 0) else d.strftime("%H:%M")
    except (ValueError, TypeError):
        return ""


def walk(node):
    """Yield every dict inside a JSON-LD blob."""
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from walk(v)


def place_text(loc):
    if isinstance(loc, list):
        return " ".join(place_text(l) for l in loc)
    if isinstance(loc, str):
        return loc
    if not isinstance(loc, dict):
        return ""
    parts = [loc.get("name", "")]
    a = loc.get("address")
    if isinstance(a, dict):
        parts += [a.get("streetAddress", ""), a.get("addressLocality", ""), a.get("addressRegion", "")]
    elif isinstance(a, str):
        parts.append(a)
    if loc.get("@type") == "VirtualLocation":
        parts.append("Online")
    return ", ".join(p for p in parts if p)


def pick_image(img, base):
    """First usable picture URL from a JSON-LD image field."""
    if isinstance(img, list):
        for i in img:
            u = pick_image(i, base)
            if u:
                return u
        return ""
    if isinstance(img, dict):
        img = img.get("url") or img.get("contentUrl") or ""
    if not isinstance(img, str) or not img.strip():
        return ""
    u = urljoin(base, img.strip())
    if not u.startswith("http") or GENERIC_IMG.search(u):
        return ""
    return u


def classify(title, blurb="", online=False, force=None, strict=False, allow_general=True):
    """Return (category, kind), or (None, None) if the event isn't tech or games.
    Titles decide; a description only counts when it has a strong keyword.
    strict=True (general festival calendars): tech needs a strong word in the title.
    Anything that is neither tech nor games becomes 'general' (unless allow_general=False)."""
    if force == "tech":
        cat = "tech"
    elif force == "games":
        cat = "games"
    elif NOT_GAME_RE.search(title) and not STRONG_GAME_RE.search(title):
        cat = "tech" if STRONG_TECH_RE.search(title) else None
    elif GAME_RE.search(title) or STRONG_GAME_RE.search(blurb):
        cat = "games"
    elif STRONG_TECH_RE.search(title) or (not strict and (TECH_RE.search(title) or STRONG_TECH_RE.search(blurb))):
        cat = "tech"
    else:
        cat = None
    if not cat:
        if not allow_general:
            return None, None
        for k, pat in GENERAL_KINDS:
            if re.search(pat, title, re.I):
                return "general", k
        return "general", "other"
    if cat == "games":
        for k, pat in GAME_KINDS:
            if re.search(pat, title, re.I):
                return cat, k
        return cat, "gaming"
    if online:
        return cat, "online"
    for k, pat in TECH_KINDS:
        if re.search(pat, title, re.I):
            return cat, k
    return cat, "meetup"


def source_name(url):
    return re.sub(r"^(www|community)\.", "", urlparse(url).netloc)


def city_ok(venue, assume_hcmc):
    if HCMC_RE.search(venue):
        return True
    return assume_hcmc and not OTHER_CITY_RE.search(venue)


def tidy_venue(v):
    """'GEEK Hub, GEEK Hub, Ho Chi Minh City, , Ho Chi Minh City' -> 'GEEK Hub, Ho Chi Minh City'."""
    out, seen = [], set()
    for part in re.split(r"\s*,\s*", v or ""):
        k = norm(part)
        if k and k not in seen and not any(k in s_ for s_ in seen):
            seen.add(k)
            out.append(part.strip())
    return ", ".join(out)


def make(title, start, end, time_, venue, url, image, cat, kind, source):
    venue = tidy_venue(venue)
    e = {"id": norm(title)[:60] + "-" + start.isoformat(),
         "title": re.sub(r"\s+", " ", title).strip()[:160],
         "start": start.isoformat()}
    if end and end > start:
        e["end"] = end.isoformat()
    e.update({"time": time_, "venue": venue[:120] or "Ho Chi Minh City", "cat": cat, "type": kind,
              "url": url, "source": source})
    if image:
        e["image"] = image
    return e


# --------------------------------------------------------------- parsers --
def events_from_html(html, page_url, assume_hcmc, force=None, strict=False):
    """Events from schema.org JSON-LD (Meetup, Luma, Eventbrite, dev.events, festdiary, GDG)."""
    out = []
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            blob = json.loads(tag.string or tag.get_text() or "null")
        except (json.JSONDecodeError, TypeError):
            continue
        for d in walk(blob):
            t = d.get("@type")
            types = t if isinstance(t, list) else [t]
            if not any(isinstance(x, str) and x.endswith("Event") for x in types):
                continue
            title = (d.get("name") or "").strip()
            start = to_date(d.get("startDate"))
            if not title or not start:
                continue
            venue = place_text(d.get("location")).strip(", ")
            mode = str(d.get("eventAttendanceMode", ""))
            online = ("Online" in mode and "Mixed" not in mode) or venue == "Online"
            if online:
                if not assume_hcmc:
                    continue
                venue = "Online"
            elif not city_ok(venue, assume_hcmc):
                continue
            cat, kind = classify(title, str(d.get("description") or "")[:600], online, force, strict)
            if not cat or (cat == "general" and online):
                continue
            url = d.get("url") or page_url
            if isinstance(url, list):
                url = url[0]
            e = make(title, start, to_date(d.get("endDate")), to_time(d.get("startDate")),
                     venue, urljoin(page_url, str(url)), pick_image(d.get("image"), page_url),
                     cat, kind, source_name(page_url))
            orgs = org_names(d.get("organizer")) + org_names(d.get("sponsor"))
            if orgs:
                e["orgs"] = orgs
            out.append(e)
    return out


def allevents(html, page_url):
    """allevents.in event cards."""
    out = []
    soup = BeautifulSoup(html, "html.parser")
    for li in soup.select("li.event-card"):
        # the heading keeps Vietnamese accents; data-name sometimes loses them
        h = li.select_one(".title h3") or li.select_one(".title a") or li.select_one("h3")
        title = (h.get_text(" ", strip=True) if h else "") or (li.get("data-name") or "")
        title = re.sub(r"\s+", " ", title).strip()
        url = li.get("data-link") or ""
        dtxt = li.select_one(".date")
        dtxt = re.sub(r"\s+", " ", dtxt.get_text(" ", strip=True)) if dtxt else ""
        m = re.search(r"(\d{1,2}) (\w{3}),? (\d{4})(?: - (\d{1,2}:\d{2} [AP]M))?", dtxt)
        if not (title and url and m):
            continue
        try:
            start = dt.datetime.strptime(f"{m[1]} {m[2]} {m[3]}", "%d %b %Y").date()
        except ValueError:
            continue
        tm = dt.datetime.strptime(m[4], "%I:%M %p").strftime("%H:%M") if m[4] else ""
        loc = li.select_one(".location")
        venue = loc.get_text(" ", strip=True) if loc else ""
        if venue and not city_ok(venue, True):
            continue
        cat, kind = classify(title)
        if not cat:
            continue
        img = ""
        banner = li.select_one("[style*='url(']")
        if banner:
            mm = re.search(r"url\(([^)]+)\)", banner["style"])
            if mm:
                img = mm[1].strip("'\" ").replace(".avif", ".webp")
        out.append(make(title, start, None, tm, venue, url, pick_image(img, page_url), cat, kind,
                        "allevents.in"))
    return out


_VNG_CACHE = {}


def _vng_title(url):
    """Full post title from the tournament page (list pages cut titles short)."""
    if url not in _VNG_CACHE:
        h = get(url)
        m = re.search(r'property=["\']og:title["\'][^>]*content=["\']([^"\']+)', h) or \
            re.search(r"<title>([^<]+)</title>", h)
        t = BeautifulSoup(m[1], "html.parser").get_text().strip() if m else ""
        t = re.sub(r"^Cộng đồng VNGGames\s*:\s*", "", t)
        _VNG_CACHE[url] = t[t.index("["):] if "[" in t else t
    return _VNG_CACHE[url]


def vnggames(html, page_url):
    """VNGGames community: '[27/12/2026 | TP. HỒ CHÍ MINH] ... GIẢI ĐẤU ...' tournament posts."""
    out = []
    soup = BeautifulSoup(html, "html.parser")
    for a in soup.find_all("a", href=re.compile(r"/tournament/|/news/")):
        href = urljoin("https://community.vnggames.com", a["href"])
        text = a.get_text(" ", strip=True)
        m = re.search(r"\[(\d{2})/(\d{2})/(\d{4})\s*\|\s*([^\]]+)\]\s*(.+)", text)
        if not m or not HCMC_RE.search(m[4]):
            continue
        try:
            start = dt.date(int(m[3]), int(m[2]), int(m[1]))
        except ValueError:
            continue
        full = _vng_title(href)
        if full:
            mm = re.search(r"\]\s*(.+)", full)
            m5 = mm[1] if mm else full
        else:
            m5 = m[5]
        game = {"tft": "TFT", "val": "Valorant", "lol": "LMHT", "wr": "Tốc Chiến",
                "pubgm": "PUBG Mobile"}.get((re.search(r"/(?:tournament|news)/(\w+)/", href) or [0, ""])[1], "")
        title = re.sub(r"\s*(chính thức\s*)?(mở đăng ký\s*)", " ", m5, flags=re.I)
        title = re.sub(r"\s+", " ", title).strip(" -–:").title()
        if game and game.lower() not in title.lower():
            title = f"{game}: {title}"
        img = a.find("img")
        img = (img.get("src") or img.get("data-src") or "") if img else ""
        e = make(title, start, None, "", "TP. Hồ Chí Minh (see post)", href,
                 pick_image(img, page_url), "games", "esports", "VNGGames")
        e["orgs"] = ["VNGGames"]
        out.append(e)
    return out


def dedupe(events):
    """Same link listed twice (e.g. a cut-off title on one page): keep the longest title."""
    best, sources, orgs = {}, {}, {}
    for e in events:
        k = e["url"] if "vnggames" in e["url"] else e["id"]
        sources.setdefault(k, set()).add(e.get("source", ""))
        orgs[k] = merge_orgs(orgs.get(k), e.get("orgs"))
        if k not in best or len(e["title"]) > len(best[k]["title"]):
            best[k] = e
    for k, e in best.items():
        if len(sources[k]) > 1:
            e["also_on"] = sorted(sources[k] - {e.get("source", "")})
        if orgs[k]:
            e["orgs"] = orgs[k]
    return list(best.values())


UNI_DATE = re.compile(
    r"\b(?P<d>\d{1,2})[/.-](?P<m>\d{1,2})[/.-](?P<y>20\d\d)\b"
    r"|\b(?P<d2>\d{1,2})(?:\s*[-–]\s*\d{1,2})?\s+(?P<mon>Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\w*,?\s+(?P<y2>20\d\d)"
    r"|\b(?P<mon4>Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\w*\.?\s+(?P<d4>\d{1,2}),?\s+(?P<y4>20\d\d)"
    r"|ngày\s+(?P<d3>\d{1,2})\s*(?:tháng\s+|/)(?P<m3>\d{1,2})(?:\s*(?:năm\s+|/)(?P<y3>20\d\d))?", re.I)
MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}


def uni_date(text):
    """First date in a piece of text, or None."""
    for m in UNI_DATE.finditer(text or ""):
        try:
            if m["d"]:
                return dt.date(int(m["y"]), int(m["m"]), int(m["d"]))
            if m["d2"]:
                return dt.date(int(m["y2"]), MONTHS[m["mon"][:3].lower()], int(m["d2"]))
            if m["d4"]:
                return dt.date(int(m["y4"]), MONTHS[m["mon4"][:3].lower()], int(m["d4"]))
            y = int(m["y3"]) if m["y3"] else TODAY.year
            d = dt.date(y, int(m["m3"]), int(m["d3"]))
            if not m["y3"] and d < TODAY - dt.timedelta(days=60):
                d = d.replace(year=y + 1)   # "ngày 5/1" seen in December = next January
            return d
        except ValueError:
            continue
    return None


def event_date(text):
    """A date written as part of a sentence ('lúc 9h30 ngày 18/12/2026'), not a posting date."""
    m = EVENT_DATE.search(text or "")
    return uni_date("ngày " + m[1]) if m else None


def article_event(url, school, checked, hint=""):
    """Open a news article and return an event if its text names an upcoming date."""
    checked.add(url)
    html = get(url)
    if not html:
        return None
    soup = BeautifulSoup(html, "html.parser")
    og = soup.find("meta", property="og:title")
    h1 = soup.find("h1")
    title = (og.get("content") if og else "") or (h1.get_text(" ", strip=True) if h1 else "")
    title = re.sub(r"\s+", " ", title).strip(" -–|")
    title = re.split(r"\s+[|–-]\s+(?=[^|–-]*(?:Trường|Đại học|University|ĐH|HCMUS|HCMUTE|UTH)[^|–-]*$)", title)[0]
    if len(hint) >= 20 and (len(title) < 20 or norm(title) in norm(soup.title.get_text() if soup.title else "")
                            and not norm(hint)[:20] in norm(title)):
        title = hint   # the page's own title is just the site name
    if re.match(r"^(khoa|trường|faculty|đại học)\b.{0,60}$", title, re.I) and len(hint) >= 20:
        title = hint
    if len(title) < 15 or NOT_EVENT_RE.search(title):
        return None
    for t in soup(["script", "style", "nav", "header", "footer"]):
        t.decompose()
    pub = soup.find("meta", property="article:published_time") or soup.find(itemprop="datePublished")
    pub = to_date((pub.get("content") or pub.get("datetime") or "") if pub else "")
    main = soup.find("article") or soup.find("main") or soup.body or soup
    text = main.get_text(" ", strip=True)[:4000]
    start = uni_date(title)
    if not start or start < TODAY:
        start = None
        for m in EVENT_DATE.finditer(text):
            d = uni_date("ngày " + m[1])
            # a news story's first line ("Ngày 17/12, …") is when it was written, not an event
            if not d or d < TODAY or d == pub or (pub is None and d == TODAY and m.start() < 200):
                continue
            start = d
            break
    if not start or start > TODAY + dt.timedelta(days=120):
        return None
    cat, kind = classify(title)
    img = soup.find("meta", property="og:image")
    e = make(title, start, None, "", school, url, pick_image(img.get("content") if img else "", url), cat, kind, school)
    e["campus"], e["orgs"] = school, [school]
    return e


def feed_links(xml):
    """Article links from an RSS feed."""
    soup = BeautifulSoup(xml, "xml")
    return [(i.link.get_text(strip=True), i.title.get_text(strip=True) if i.title else "")
            for i in soup.find_all("item") if i.link]


def university_deep(html, page_url, school, link_pat, checked, limit=15):
    """For school news pages without event dates: read the newest articles themselves."""
    out, links, hints = [], [], {}
    if "<rss" in html[:500] or "<feed" in html[:500]:
        for link, title in feed_links(html):
            if re.search(link_pat, link):
                links.append(link)
                hints[link] = title
        html = ""
    soup = BeautifulSoup(html, "html.parser")
    menu_cls = re.compile(r"^([\w]+-)*(menu|navbar|nav)(-[\w]+)*$", re.I)
    for t in soup.select("nav, aside, footer") + soup.find_all(
            lambda tag: tag.name not in ("html", "body", "main", "article")
            and (any(menu_cls.match(c) for c in tag.get("class", [])) or menu_cls.match(tag.get("id") or ""))):
        if not t.decomposed:
            t.decompose()
    for t in soup.find_all("header"):
        if t.find("nav") or t.find(class_=re.compile("menu")):
            t.decompose()
    for a in soup.find_all("a", href=True):
        href = urljoin(page_url, a["href"]).split("#")[0]
        slug = href.rstrip("/").rsplit("/", 1)[-1]
        text = a.get_text(" ", strip=True)
        if not text and a.find("img"):
            text = a.find("img").get("alt") or ""
        if (re.search(link_pat, href) and slug.count("-") >= 4 and len(text) >= 25
                and not re.search(r"/(category|tag|page|danh-muc|chuyen-muc)/", href)):
            if href not in links:
                links.append(href)
            if len(text) > len(hints.get(href, "")):
                hints[href] = re.sub(r"\s+", " ", text).strip()
    for href in [h for h in links if h not in checked][:limit]:
        title_hint = href.rsplit("/", 1)[-1]
        if NOT_EVENT_RE.search(title_hint.replace("-", " ") + " " + hints.get(href, "")):
            checked.add(href)
            continue
        e = article_event(href, school, checked, hints.get(href, ""))
        if e:
            out.append(e)
    return out


def university(html, page_url, school, link_pat, mode=""):
    """Upcoming items on a university events page (a date in the title, else on its card)."""
    out, seen = [], set()
    soup = BeautifulSoup(html, "html.parser")
    for a in soup.find_all("a", href=True):
        href = urljoin(page_url, a["href"])
        title = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
        if len(title) < 20 or href in seen or not re.search(link_pat, href) or NOT_EVENT_RE.search(title):
            continue
        card = a
        for _ in range(4):
            if card.parent is None:
                break
            card = card.parent
            if uni_date(card.get_text(" ", strip=True)):
                break
        text = card.get_text(" ", strip=True)
        start = uni_date(title) or event_date(text) or (None if mode == "posted" else uni_date(text))
        if not start or start < TODAY or start > TODAY + dt.timedelta(days=120):
            continue
        seen.add(href)
        tm = re.search(r"20\d\d,?\s+(\d{1,2}:\d{2})", title)
        title = re.sub(r"\s*\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\w*\.?\s+\d{1,2},?\s+20\d\d(,?\s+\d{1,2}:\d{2})?\s*$", "", title)
        title = re.sub(r"^(\[[^\]]{0,30}\]\s*|Sự kiện\s+)", "", title)
        cat, kind = classify(title)
        img = card.find("img")
        img = (img.get("data-src") or img.get("src") or "") if img else ""
        e = make(title, start, None, tm[1] if tm and tm[1] != "00:00" else "", school, href,
                 pick_image(img, page_url), cat, kind, school)
        e["campus"] = school
        e["orgs"] = [school]
        out.append(e)
    return out


def gdg_chapters():
    """Every GDG chapter in HCMC from the GDG directory, plus the fixed list."""
    found = list(GDG_CHAPTERS)
    for q in GDG_SEARCH:
        try:
            r = requests.get("https://gdg.community.dev/api/search/chapter/",
                             params={"q": q, "page_size": 200}, headers=UA, timeout=25)
            for c in r.json().get("results", []):
                url, title = c.get("url") or "", c.get("title") or ""
                if url and HCMC_RE.search(title) and url not in found:
                    found.append(url)
        except Exception as e:
            print(f"  ! GDG search {q}: {str(e)[:80]}", file=sys.stderr)
    return found


def campus_of(chapter_url):
    """'gdg-on-campus-university-of-information-technology-ho-chi-minh-city-vietnam' -> 'University Of Information Technology'."""
    m = re.search(r"gdg-on-campus-(.+?)(?:-ho-chi-minh.*|-hcm.*)?/?$", chapter_url)
    return m[1].replace("-", " ").title().replace("Vnu Hcm ", "VNU-HCM ").replace("Vnuhcm", "VNU-HCM") if m else ""


def gdg_name(chapter_url):
    """'.../gdg-cloud-hcmc/' -> 'GDG Cloud HCMC'; campus chapters -> 'GDG on Campus <school>'."""
    school = campus_of(chapter_url)
    if school:
        return f"GDG on Campus {school}"
    slug = chapter_url.rstrip("/").rsplit("/", 1)[-1]
    return "GDG " + slug.removeprefix("gdg-").replace("-", " ").title().replace("Hcmc", "HCMC")


def gdg_events(chapter_url):
    html = get(chapter_url)
    if not html:
        return []
    found = events_from_html(html, chapter_url, True, "tech")
    links = sorted(set(re.findall(r'href="(/events/details/[^"#?]+)"', html)))
    for path in links[:12]:
        url = urljoin("https://gdg.community.dev", path)
        for e in events_from_html(get(url), url, True, "tech"):
            e["url"], e["source"] = url, "GDG"
            if re.search(r"devfest|build with ai|extended", e["title"], re.I):
                e["type"] = "conference"
            found.append(e)
    school = campus_of(chapter_url)
    chapter = gdg_name(chapter_url)
    for e in found:
        if school:
            e["campus"] = school
        e["orgs"] = [chapter] + [o for o in e.get("orgs", []) if o != chapter]
    return found


def og_image(url):
    html = get(url)
    m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)', html) or \
        re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image', html)
    return pick_image(m[1], url) if m else ""


def gnews_real_url(url):
    """Google News RSS links hide the real article: ask Google for it (no extra library needed)."""
    m = re.search(r"news\.google\.com/(?:rss/)?(?:articles|read)/([^?/]+)", url)
    if not m:
        return url
    art = m[1]
    try:
        page = requests.get(f"https://news.google.com/rss/articles/{art}?hl=vi&gl=VN&ceid=VN:vi",
                            headers=UA, timeout=20).text
        sg = re.search(r'data-n-a-sg="([^"]+)"', page)
        ts = re.search(r'data-n-a-ts="([^"]+)"', page)
        if not (sg and ts):
            return ""
        ctx = [["X", "X", ["X", "X"], None, None, 1, 1, "US:en", None, 1, None, None, None, None, None, 0, 1],
               "X", "X", 1, [1, 1, 1], 1, 1, None, 0, 0, None, 0]
        inner = ["garturlreq", ctx, art, int(ts[1]) if ts[1].isdigit() else ts[1], sg[1]]
        body = "f.req=" + quote_plus(json.dumps([[["Fbv4je", json.dumps(inner, separators=(",", ":")), None, "1"]]],
                                                 separators=(",", ":")))
        r = requests.post("https://news.google.com/_/DotsSplashUi/data/batchexecute", data=body, timeout=20,
                          headers={**UA, "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"})
        m2 = re.search(r'garturlres\\",\\"(https?://[^\\"]+)', r.text)
        return m2[1] if m2 else ""
    except Exception as e:
        print(f"  ! google news link: {str(e)[:80]}", file=sys.stderr)
        return ""


def news_pictures(items, cache, limit=40):
    """Give each headline the real article link and its picture (remembered between runs)."""
    done = 0
    for n in items:
        c = cache.get(n["url"])
        if c is None and done < limit:
            done += 1
            real = gnews_real_url(n["url"])
            c = cache[n["url"]] = {"real": real, "image": og_image(real) if real else ""}
        if c:
            if c.get("real"):
                n["link"] = c["real"]
            if c.get("image"):
                n["image"] = c["image"]


def news():
    items, seen = [], set()
    cutoff = TODAY - dt.timedelta(days=14)
    for i, (q, page) in enumerate(NEWS_QUERIES):
        if i:
            time.sleep(8)  # Google News rate-limits quick bursts
        rss = get(f"https://news.google.com/rss/search?q={quote_plus(q)}&hl=vi&gl=VN&ceid=VN:vi")
        if not rss:
            continue
        for it in BeautifulSoup(rss, "xml").find_all("item")[:15]:
            title = it.title.get_text(strip=True) if it.title else ""
            link = it.link.get_text(strip=True) if it.link else ""
            try:
                day = parsedate_to_datetime(it.pubDate.get_text()).astimezone(TZ).date()
            except Exception:
                continue
            key = norm(title)[:50]
            if not title or day < cutoff or key in seen:
                continue
            if page == "general":
                cat = "general" if EVENT_WORDS_RE.search(title) else None
            elif page == "campus":  # student events: keep headlines that announce something
                if not re.search(r"sinh viên|student|đại học|university|trường", title, re.I) or \
                        not re.search(TECH_KINDS[0][1] + r"|" + EVENT_WORDS_RE.pattern +
                                      r"|ngày hội|việc làm|tuyển dụng|hội thảo|workshop|tọa đàm|talkshow|"
                                      r"diễn đàn|career|job fair", title, re.I):
                    cat = None
                else:
                    cat = classify(title)[0] or "general"
            elif page == "tech":  # competition searches: keep headlines about contests
                cat = "tech" if re.search(TECH_KINDS[0][1], title, re.I) else None
            else:
                cat, _ = classify(title, allow_general=False)
            if not cat:
                continue
            seen.add(key)
            src = it.source.get_text(strip=True) if it.source else ""
            item = {"title": title, "url": link, "date": day.isoformat(), "source": src, "cat": cat}
            if page == "campus":
                item["campus"] = True
            if cat == "tech" and re.search(TECH_KINDS[0][1], title, re.I):
                item["kind"] = "competition"
                if re.search(r"phát động|mở đăng ký|đăng ký|khởi động|ra mắt cuộc thi|registration|"
                             r"apply now|call for|open for", title, re.I):
                    item["open"] = True
            items.append(item)
    items.sort(key=lambda x: x["date"], reverse=True)
    return items[:60]


# ------------------------------------------------- organizers and trust --
GENERIC_ORGS = re.compile(r"^(lịch lễ hội việt nam|festdiary|allevents|meetup|luma|eventbrite|dev\.events)$", re.I)
BRANDS = ["Google", "Microsoft", "AWS", "Amazon Web Services", "Meta", "NVIDIA", "Intel", "AMD", "Apple",
          "Samsung", "OpenAI", "Anthropic", "IBM", "Oracle", "Cisco", "Shopify", "Notion", "GitHub", "Figma",
          "Canva", "Atlassian", "Cloudflare", "Alibaba Cloud", "Tencent", "Huawei", "Xiaomi", "Sony", "LG",
          "TikTok", "Grab", "Shopee", "Lazada", "Tiki", "MoMo", "ZaloPay", "VNPay", "VNG", "VNGGames", "Zalo",
          "FPT", "Viettel", "VNPT", "VinAI", "Vingroup", "VinFast", "Techcombank", "VPBank", "MB Bank",
          "Vietcombank", "KMS Technology", "NashTech", "Bosch", "Riot Games", "Garena", "Binance", "MEXC",
          "OKX", "Bybit", "Coinbase", "Unilever", "Heineken", "Thế Giới Di Động", "CellphoneS", "Phong Vũ",
          "Di Động Việt", "FPT Shop", "Sting", "Pepsi", "Coca-Cola", "Red Bull", "RMIT", "UEH", "TDTU", "HCMUTE", "UEL", "UIT", "HCMUS", "Saigon Hi-Tech Park",
          "NIC", "SECC", "JICA", "KOTRA", "British Council", "Goethe-Institut", "Institut français", "AmCham",
          "EuroCham"]
BRAND_RE = re.compile(r"(?<![\w-])(" + "|".join(re.escape(b) for b in sorted(BRANDS, key=len, reverse=True)) + r")(?![\w-])")
PARTNER_RE = re.compile(r"\s+[x×]\s+")


def org_names(v):
    """Names from a JSON-LD organizer/sponsor field (dict, list or string)."""
    if isinstance(v, list):
        return [n for x in v for n in org_names(x)]
    if isinstance(v, dict):
        v = v.get("name") or ""
    if not isinstance(v, str):
        return []
    v = re.sub(r"[\U0001F000-\U0001FFFF\u2600-\u27BF]", "", v)  # drop emoji
    v = re.sub(r"\s+", " ", v).strip(" |-–")
    return [v[:60]] if v and not GENERIC_ORGS.match(v) else []


def title_orgs(title):
    """Companies named in a title, and partners written as 'A x B'."""
    found = BRAND_RE.findall(title)
    parts = PARTNER_RE.split(re.split(r"[:|–]| - ", title)[0])
    if len(parts) > 1:
        for i, part in enumerate(parts):
            words = part.split()
            words = words[-4:] if i == 0 else words[:4]
            name = " ".join(w for w in words if w[:1].isupper() or w[:1] in "#0123456789").strip()
            if 2 <= len(name) <= 40:
                found.append(name)
    return found


def merge_orgs(*lists):
    out, seen = [], set()
    for lst in lists:
        for o in lst or []:
            k = norm(o)
            if k and k not in seen and not any(k in s_ or s_ in k for s_ in seen):
                seen.add(k)
                out.append(o)
    return out[:5]


OFFICIAL = re.compile(r"^(gdg|vnggames|ueh|tdtu|rmit|hcmute|uel|hello vietnam|.*\.gov\.vn)", re.I)
ACCOUNTABLE = re.compile(r"luma|meetup|eventbrite|dev\.events|festdiary|vietbest|createwith|di động việt", re.I)
SCAM_RE = re.compile(r"airdrop|giveaway|free (iphone|money|crypto)|nhận quà miễn phí|kiếm tiền|thu nhập thụ động|"
                     r"passive income|get rich|làm giàu|việc nhẹ lương cao|đa cấp|\bmlm\b|forex|binary option|"
                     r"lợi nhuận (cao|khủng|\d)|cam kết lợi nhuận|x\d+ (tài khoản|lợi nhuận)", re.I)
SHORT_LINK = re.compile(r"^https?://(bit\.ly|tinyurl\.com|cutt\.ly|t\.co|rb\.gy|is\.gd|shorturl\.at|s\.id)/", re.I)


def rate(e):
    """Trust level from where the event came from and what it looks like."""
    src = e.get("source", "")
    why, score = [], 0
    if OFFICIAL.match(src) or e.get("campus"):
        score += 4; why.append("official organizer page")
    elif ACCOUNTABLE.search(src):
        score += 2; why.append(f"listed on {src}")
    else:
        score += 1; why.append(f"copied listing ({src})")
    if not re.search(r"-\d{4}-\d{2}-\d{2}$", e.get("id", "")):
        score += 1; why.append("added and checked by hand")
    if len(e.get("seen_on", [])) > 1:
        score += 1; why.append(f"on {len(e['seen_on'])} sites")
    if e.get("orgs") and not OFFICIAL.match(src):
        score += 1; why.append("organizer named")
    url = e.get("url", "")
    if SCAM_RE.search(e.get("title", "")):
        score -= 3; why.append("scam-like wording")
    if SHORT_LINK.match(url) or url.startswith("http://"):
        score -= 2; why.append("unclear link")
    level = "high" if score >= 4 else "medium" if score >= 2 else "low"
    return level, ", ".join(why)


def annotate(events):
    for e in events:
        if e.get("cat") == "general" and e.get("type") not in ("recurring",):
            c, k = classify(e.get("title", ""))
            if c == "general":
                e["type"] = k
        e["orgs"] = merge_orgs(e.get("orgs"), title_orgs(e.get("title", "")))
        if not e["orgs"]:
            e.pop("orgs")
        e["trust"], e["trust_why"] = rate(e)


# ----------------------------------------------------------------- merge --
def is_live(e):
    if e.get("type") == "recurring" or not e.get("start"):
        return True
    return (to_date(e.get("end")) or to_date(e["start"])) >= TODAY


def merge(old, fresh):
    """Keep every still-running old event (incl. ones you added by hand),
    add fresh ones not seen before, and fill in missing pictures.
    Returns (events, new_events)."""
    keep = [e for e in old if is_live(e)]
    for e in keep:
        e.setdefault("cat", "tech")
    by_key = {(norm(e["title"])[:40], e.get("start", "")): e for e in keep}
    new = []
    for e in fresh:
        s = to_date(e["start"])
        limit = GENERAL_HORIZON if e.get("cat") == "general" else HORIZON
        if not s or (to_date(e.get("end")) or s) < TODAY or s > limit:
            continue
        k = (norm(e["title"])[:40], e["start"])
        if k in by_key:
            old_e = by_key[k]
            if e.get("image") and not old_e.get("image"):
                old_e["image"] = e["image"]
            if e.get("campus") and not old_e.get("campus"):
                old_e["campus"] = e["campus"]
            old_e["orgs"] = merge_orgs(old_e.get("orgs"), e.get("orgs"))
            old_e["seen_on"] = sorted(set(old_e.get("seen_on", [old_e.get("source", "")])) | {e.get("source", "")}
                                      | set(e.pop("also_on", [])))
            continue
        by_key[k] = e
        e["seen_on"] = sorted({e.get("source", "")} | set(e.pop("also_on", [])))
        e["added"] = TODAY.isoformat()
        new.append(e)
    allv = keep + new
    allv.sort(key=lambda e: (e.get("start") or "9999", e["title"]))
    return allv, new


def telegram(new, total):
    tok, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not (tok and chat):
        return
    # Runs daily: stay quiet on days with nothing new, except a Monday summary.
    if not new and TODAY.weekday() != 0:
        return
    site = os.getenv("SITE_URL", "")
    if new:
        lines = [f"🗓 {len(new)} new HCMC event(s):"]
        for cat, head in (("tech", "💻 Tech"), ("games", "🎮 Games & cosplay"), ("general", "🎉 General")):
            part = sorted((e for e in new if e.get("cat") == cat),
                          key=lambda e: e["type"] not in ("conference", "cosplay", "esports"))
            if part:
                lines.append(head)
                cap = 8 if cat == "general" else 12
                lines += [f"• {e['start'][5:]} — {e['title']}" for e in part[:cap]]
                if len(part) > cap:
                    lines.append(f"  …and {len(part) - cap} more")
    else:
        lines = [f"No new HCMC events this week ({total} upcoming)."]
    soon = [e for e in new if to_date(e["start"]) <= TODAY + dt.timedelta(days=7)]
    if soon:
        lines.append("⚡ This week: " + "; ".join(e["title"] for e in soon[:5]))
    if site:
        lines.append(site)
    try:
        requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                      json={"chat_id": chat, "text": "\n".join(lines), "disable_web_page_preview": True},
                      timeout=20).raise_for_status()
    except Exception as e:
        print(f"  ! telegram: {e}", file=sys.stderr)


# "Sources checked" boxes on the pages (added to events.json if missing).
DEFAULT_WATCH = [
    {"name": "GDG on Campus (HCMC universities)", "note": "UIT, IU, HCMUS, Bách Khoa, FPT, Saigon Uni, Hoa Sen, Transport Uni",
     "url": "https://gdg.community.dev/chapters/search?q=Ho%20Chi%20Minh", "cat": "tech"},
    {"name": "University event pages", "note": "UEH, TDTU, RMIT, UEL, UIT, Fulbright, HCMUS (FIT), HCMUTE, IUH, SGU, Open Uni, "
                                                "Hoa Sen, HIU, UFM, HUFLIT, TDMU, EIU, Bình Dương Uni; news searches for VGU, "
                                                "Bách Khoa, UTH, HUTECH, Văn Lang, Sư phạm",
     "url": "https://www.ueh.edu.vn/su-kien", "cat": "general"},
]


def main():
    with open(DATA, encoding="utf-8") as f:
        data = json.load(f)
    fresh = []
    for url in HCMC_PAGES:
        print("·", url)
        fresh += events_from_html(get(url), url, True)
    for url in ALLEVENTS_PAGES:
        print("·", url)
        fresh += allevents(get(url), url)
    for url in MIXED_PAGES:
        print("·", url)
        fresh += events_from_html(get(url), url, False, strict="festdiary" in url)
    for url in VNG_PAGES:
        print("·", url)
        fresh += vnggames(get(url), url)
    for url in gdg_chapters():
        print("·", url)
        fresh += gdg_events(url)
    for url, school, pat, *mode in UNI_PAGES:
        print("·", url)
        fresh += university(get(url), url, school, pat, *mode)
    checked = set(data.get("checked_articles", []))
    for url, school, pat in UNI_DEEP:
        print("·", url)
        fresh += university_deep(get(url), url, school, pat, checked)
    data["checked_articles"] = sorted(checked)[-3000:]
    events, new = merge(data.get("events", []), dedupe(fresh))
    # pictures for events that came without one (max 30 page loads per run)
    missing = [e for e in events if not e.get("image") and e.get("url", "").startswith("http")
               and not e.get("noimage")][:30]
    for e in missing:
        img = og_image(e["url"])
        if img:
            e["image"] = img
        else:
            e["noimage"] = True   # don't retry every week
    annotate(events)
    data["events"] = events
    names = {w["name"] for w in DEFAULT_WATCH}
    data["watch"] = [w for w in data.get("watch", []) if w.get("name") not in names] + DEFAULT_WATCH
    n = news()
    if n:
        cache = data.get("news_cache", {})
        news_pictures(n, cache)
        keep = {x["url"] for x in n}
        data["news_cache"] = {k: v for k, v in cache.items() if k in keep}
        data["news"] = n
    data["updated"] = TODAY.isoformat()
    with open(DATA, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    c = lambda cat: sum(e.get("cat", "tech") == cat for e in events)
    print(f"{sum(1 for e in events if e.get('campus'))} university events")
    print(f"{len(fresh)} found, {len(new)} new, {c('tech')} tech + {c('games')} games/cosplay + "
          f"{c('general')} general upcoming, "
          f"{len(n)} headlines")
    telegram(new, len(events))


if __name__ == "__main__":
    main()
