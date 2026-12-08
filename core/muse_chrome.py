"""Bộ điều khiển Chrome (Selenium) cho Muse.ai — hỗ trợ hồ sơ Chrome riêng và Proxy riêng cho từng tài khoản Muse.

- Mỗi tài khoản Muse dùng 1 thư mục `--user-data-dir` độc lập và 1 cấu hình proxy riêng:
  - Proxy HTTP có `user:pass` → tự mở cầu nối `ProxyBridge` cục bộ (`127.0.0.1:<port>`), không lộ mật khẩu vào argv Chrome.
  - Proxy không mật khẩu (`http://`, `https://`, `socks5://`) → truyền trực tiếp qua `--proxy-server=...`.
  - Không cấu hình proxy → kết nối trực tiếp.
- Hỗ trợ đăng nhập (mở Chrome điền sẵn email + tab hộp thư OTP nếu có), kiểm tra phiên LIVE, tạo video (có thể đính kèm
  ảnh tham chiếu), tự trả lời khi Muse hỏi xác nhận, phát hiện hết hạn mức / chặn khu vực và tự bấm tải file MP4 chuẩn.
"""
from __future__ import annotations

import datetime
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

from . import video_tools
from .chrome_profile import free_profile, short_error
from .proxy_bridge import ProxyBridge

MOD_KEY = "\ue03d" if sys.platform == "darwin" else "\ue009"
MARKER_CHARS = 80


class MuseFailure(Exception):
    def __init__(self, message: str, state: str = "ready", pending: bool = False, region: bool = False,
                 unsent: bool = False, kind: str = "", until: float = 0.0):
        super().__init__(message)
        self.state = state
        self.kind = kind  # "quota" | "server" | "refusal" | ""
        self.until = until
        self.unsent = unsent
        self.region = region
        self.pending = pending


OTP_SUBJECT = r"(?:Use (?:the )?code|Dùng mã|Sử dụng mã|Login code|Mã đăng nhập(?: của bạn)?(?: là)?)\s*:?\s*(\d{6})\b"
OTP_STAMP = r"(\d{4}-\d{2}-\d{2}[\sT]+\d{1,2}:\d{2}(?::\d{2})?)"

JS_OTP_BOXES = r"""
const visible = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && !e.disabled &&
  getComputedStyle(e).visibility !== 'hidden'; };
const skip = ['checkbox', 'radio', 'hidden', 'email', 'password', 'submit', 'button', 'search'];
const all = [...document.querySelectorAll('input')].filter(e => !skip.includes((e.type || '').toLowerCase()));
const isOtp = e => e.maxLength === 1 || e.maxLength === 6 || /one-time-code/i.test(e.autocomplete || '') ||
  /numeric/i.test(e.inputMode || '') || /mã|code|chữ số|digit|otp/i.test((e.getAttribute('aria-label') || '') + ' ' +
  (e.name || '') + ' ' + (e.id || '') + ' ' + (e.placeholder || ''));
let boxes = all.filter(e => visible(e) && isOtp(e));
const page = ((document.body && document.body.innerText) || '').slice(0, 3000);
if (!boxes.length && /nhập mã|enter (the )?code|mã bảo mật|security code|gửi lại mã|resend code/i.test(page))
  boxes = all.filter(e => visible(e) && !/email|di động/i.test(e.getAttribute('aria-label') || ''));
if (!boxes.length) boxes = all.filter(e => (/one-time-code/i.test(e.autocomplete || '') || e.maxLength === 6) && !e.disabled);
return boxes;
"""

JS_OTP_PAGE = r"""
const page = ((document.body && document.body.innerText) || '').slice(0, 3000);
return /nhập mã để đăng nhập|nhập mã|enter (the )?code|mã bảo mật|gửi lại mã|resend code/i.test(page);
"""

JS_NEW_CHAT = r"""
const names=/^(mới|new|new chat|chat mới|đoạn chat mới|cuộc trò chuyện mới|trò chuyện mới)$/i;
const labels=/new chat|chat mới|trò chuyện mới|đoạn chat mới|cuộc trò chuyện mới/i;
const items=[...document.querySelectorAll('button,a,[role="button"]')].filter(e => e.offsetParent!==null);
const hit=items.find(e => names.test((e.innerText||'').trim())) ||
          items.find(e => labels.test((e.getAttribute('aria-label')||'') + ' ' + (e.getAttribute('title')||'')));
if (!hit) return false;
hit.click();
return true;
"""

JS_ATTACHMENTS = r"""
const box = arguments[0];
let host = box.closest('form') || box.parentElement;
for (let i = 0; i < 4 && host.parentElement && !host.querySelector('img,[data-testid*="attachment"]'); i++) host = host.parentElement;
const visible = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
const previews = [...host.querySelectorAll('img')].filter(e => visible(e) && e.getBoundingClientRect().width >= 24);
const busy = [...host.querySelectorAll('[role="progressbar"],[aria-busy="true"],[class*="spinner"],[class*="loading"],[class*="upload"] progress')]
  .some(visible);
return {count: previews.length, busy};
"""

JS_REMOVE_ATTACHMENT = r"""
const box = arguments[0];
let host = box.closest('form') || box.parentElement;
for (let i = 0; i < 4 && host.parentElement && !host.querySelector('img,[data-testid*="attachment"]'); i++) host = host.parentElement;
const b = [...host.querySelectorAll('button,[role="button"]')].find(b => b.getBoundingClientRect().width > 0 &&
  /xóa|xoá|bỏ|gỡ|remove|delete|clear/i.test((b.getAttribute('aria-label') || '') + ' ' + (b.getAttribute('title') || '')));
if (b) { b.click(); return true; }
return false;
"""

JS_IN_SEGMENT = r"""
const node=arguments[0], marker=arguments[1];
const root=node.closest('[role="log"]') || document;
const follows=(a,b)=>Boolean(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING);
const own=[...root.querySelectorAll('p,div,span')].filter(e => e.childElementCount===0 && (e.innerText||'').replace(/\s+/g,' ').includes(marker)).pop();
if (!own || !follows(own,node)) return false;
const myTurn=own.closest('[data-message-turn-id]');
if (myTurn) {
  const role=myTurn.getAttribute('data-message-role');
  const sameKind=t => role ? t.getAttribute('data-message-role')===role : t.className===myTurn.className;
  const later=[...root.querySelectorAll('[data-message-turn-id]')].filter(t => t!==myTurn && !t.contains(node)
    && sameKind(t) && t.getAttribute('data-message-turn-id')!==myTurn.getAttribute('data-message-turn-id')
    && !(t.innerText||'').includes('Đồng ý, hãy tạo video ngay')
    && follows(myTurn,t) && follows(t,node));
  if (later.length) return false;
}
return true;
"""

REGION_BLOCK = (
    "quốc gia/khu vực của bạn",
    "quốc gia hoặc khu vực của bạn",
    "khu vực của bạn",
    "not available in your country",
    "not available in your region",
    "isn't available in your country",
    "isn't available in your region",
    "not available for your account",
    "không khả dụng với tài khoản",
)
VIDEO_REFUSAL = (
    "không tạo được video",
    "không thể tạo video",
    "không tạo được đoạn video",
    "chưa thể tạo video",
    "can't create this video",
    "cannot create this video",
    "can't generate this video",
    "unable to create this video",
    "can't make this video",
    "can't create that video",
)
REGION_WORDS = re.compile(r"quốc gia|khu vực|country|region|territor")
UNAVAILABLE = re.compile(r"không khả dụng|chưa khả dụng|không hỗ trợ|chưa hỗ trợ|not available|isn't available|unavailable|not supported")
REFUSAL = re.compile(
    r"(không|chưa)\s+(thể\s+)?(tiếp tục\s+)?tạo\s+(được\s+)?(đoạn\s+)?video|"
    r"(can't|cannot|can not|unable to|won't)\s+(continue\s+)?(create|generate|make|produce)\s+(this|that|the|a)?\s*video"
)
QUOTA = re.compile(
    r"hết (?:hạn mức|lượt|tín dụng|credit)|đã dùng hết|đạt (?:tới )?giới hạn|vượt (?:quá )?giới hạn|"
    r"giới hạn (?:hàng|mỗi) (?:tuần|ngày|tháng)|hạn mức (?:hàng|mỗi) (?:tuần|ngày)|đã dùng 100|sẽ (?:được )?đặt lại|"
    r"reached (?:your|the) (?:\w+ )?limit|usage limit|(?:weekly|daily|monthly) limit|out of credits|"
    r"no (?:more )?credits|limit (?:will )?resets?|used 100%|quota",
    re.IGNORECASE,
)
SERVER_ERROR = re.compile(
    r"đã xảy ra lỗi|lỗi không mong muốn|có lỗi xảy ra|đã có lỗi|something went wrong|"
    r"an unexpected error|error occurred|internal server error|\b50[023]\b|please try again|"
    r"lỗi nội bộ|lỗi bất ngờ|lỗi (?:từ )?phía máy chủ|trục trặc|gặp sự cố|sự cố tạm thời|"
    r"thử lại sau|quay lại sau|internal error|temporar(?:y|ily)",
    re.IGNORECASE,
)
SERVER_STRONG = re.compile(
    r"lỗi nội bộ|lỗi bất ngờ|lỗi (?:từ )?phía máy chủ|máy chủ tạo video|trục trặc|sự cố tạm thời|"
    r"không phải do (?:nội dung )?prompt|internal (?:server )?error|server error",
    re.IGNORECASE,
)

AUTO_REPLY_TAG = "Đồng ý, hãy tạo video ngay"
AUTO_REPLY = (
    AUTO_REPLY_TAG
    + " theo đúng mô tả ở trên. Phần nào chưa rõ thì bạn tự chọn phương án hợp lý nhất "
    "(giữ đúng thời lượng, tỉ lệ khung hình và phong cách đã ghi), không cần hỏi lại."
)
AUTO_REPLY_MAX = 2
QUESTION = re.compile(
    r"\?|\b(?:bạn|anh|chị|em) (?:có )?muốn\b|bạn (?:thích|chọn|cần)\b|vui lòng (?:cho|xác nhận|chọn)|"
    r"hãy cho (?:mình|tôi|em) biết|xác nhận giúp|mình nên|có nên|"
    r"would you like|do you want|should i\b|shall i\b|let me know|which (?:one|option|style)|"
    r"\bprefer\b|can you (?:confirm|clarify)|please (?:confirm|clarify|specify)",
    re.IGNORECASE,
)
MONTHS = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
MENU_LABELS = {"Lựa chọn khác", "Tùy chọn khác", "Thêm tùy chọn", "Thêm", "More options", "More", "Options"}
DOWNLOAD_LABELS = {"Tải xuống", "Tải video", "Tải về", "Download", "Download video"}


def prompt_marker(prompt: str) -> str:
    return re.sub(r"\s+", " ", str(prompt or "")).strip()[:MARKER_CHARS].strip()


def compose_request(prompt: str, aspect: str = "", duration: int = 0) -> str:
    """Làm sạch prompt trước khi gửi lên Muse; kèm gợi ý khung hình/thời lượng tự nhiên nếu chưa có."""
    text = re.sub(r"^SCENE\s+\d+\s*\|\s*Duration[^|\n]*\|?\s*", "", str(prompt or "").strip(), flags=re.I)
    text = re.sub(r"\s+\n", "\n", text).strip()
    extras = []
    if aspect and aspect not in text:
        extras.append(f"aspect ratio {aspect}")
    if duration and f"{duration}s" not in text.lower() and f"{duration} second" not in text.lower():
        extras.append(f"duration about {duration} seconds")
    if extras:
        text = f"{text}\nCreate a video ({', '.join(extras)})."
    return text


def quota_reset(text: str, now: float | None = None) -> float:
    text = str(text or "").lower()
    day = month = None
    match = re.search(r"(?:đặt lại|reset\w*)[^0-9]{0,40}?(\d{1,2})\s*(?:tháng\s*|/|-)\s*(\d{1,2})", text)
    if match:
        day, month = int(match.group(1)), int(match.group(2))
    else:
        match = re.search(r"reset\w*[^a-z0-9]{0,20}(?:on\s+)?([a-z]{3})[a-z]*\.?\s+(\d{1,2})", text)
        if match and match.group(1) in MONTHS:
            month, day = MONTHS[match.group(1)], int(match.group(2))
    if not day or not month or not (1 <= month <= 12 and 1 <= day <= 31):
        return 0.0
    today = datetime.datetime.fromtimestamp(now or time.time())
    try:
        when = datetime.datetime(today.year, month, day)
        if when < today - datetime.timedelta(days=1):
            when = datetime.datetime(today.year + 1, month, day)
    except ValueError:
        return 0.0
    return when.timestamp()


def reply_problem(text: str):
    cleaned = re.sub(r"\s+", " ", str(text or "")).lower()
    if not cleaned:
        return None
    if "video" in cleaned and (
        any(t in cleaned for t in REGION_BLOCK) or (REGION_WORDS.search(cleaned) and UNAVAILABLE.search(cleaned))
    ):
        return (
            "Muse chặn tạo video ở quốc gia/khu vực của tài khoản này. Đổi Proxy quốc gia phù hợp hoặc dùng tài khoản khác.",
            "attention",
            False,
            True,
            False,
            "region",
            0.0,
        )
    if QUOTA.search(cleaned):
        until = quota_reset(cleaned)
        when = time.strftime("%d/%m", time.localtime(until)) if until else ""
        return (
            f"Tài khoản Muse đã hết hạn mức tạo video{f' (đặt lại {when})' if when else ''}. Tool tự chuyển prompt sang tài khoản khác.",
            "limited",
            False,
            False,
            False,
            "quota",
            until,
        )
    if SERVER_STRONG.search(cleaned):
        return ("Muse báo lỗi máy chủ tạo video. Có thể thử lại trên tài khoản khác.", "ready", False, False, False, "server", 0.0)
    if any(t in cleaned for t in VIDEO_REFUSAL) or REFUSAL.search(cleaned):
        return ("Muse trả lời bằng chữ và từ chối tạo video cho prompt này. Sửa prompt rồi thử lại.", "ready", False, False, False, "refusal", 0.0)
    if SERVER_ERROR.search(cleaned):
        return ("Muse báo lỗi khi tạo video. Thử lại sau hoặc chuyển tài khoản khác.", "ready", False, False, False, "server", 0.0)
    return None


def needs_answer(text: str) -> bool:
    cleaned = re.sub(r"\s+", " ", str(text or "")).strip()
    if AUTO_REPLY_TAG in cleaned:
        cleaned = cleaned.split(AUTO_REPLY_TAG)[-1].split("không cần hỏi lại.", 1)[-1].strip()
    if len(cleaned) < 8 or reply_problem(cleaned):
        return False
    return bool(QUESTION.search(cleaned))


class MuseBrowser:
    """Phiên Chrome điều khiển Muse.ai gắn 1 hồ sơ Chrome + 1 Proxy riêng (có hoặc không mật khẩu)."""

    SIDE_CHAT_URL = "https://muse.ai/thread/new"

    def __init__(
        self,
        profile: str | Path,
        downloads: str | Path,
        headless: bool = False,
        phase=None,
        proxy_endpoint: str = "",
        proxy_username: str = "",
        proxy_password: str = "",
        side_chat: bool = False,
    ):
        import subprocess
        from selenium import webdriver
        from selenium.webdriver.chrome.service import Service

        self.phase = phase or (lambda _msg: None)
        self.headless = bool(headless)
        self.side_chat = bool(side_chat)
        self.downloads = Path(downloads).resolve()
        self.downloads.mkdir(parents=True, exist_ok=True)
        self.profile = Path(profile).resolve()
        self.profile.mkdir(parents=True, exist_ok=True)
        self._bridge: ProxyBridge | None = None
        self.closed = False

        chrome_proxy = ""
        if proxy_endpoint:
            if proxy_username:
                self._bridge = ProxyBridge(proxy_endpoint, proxy_username, proxy_password)
                chrome_proxy = self._bridge.chrome_url
            else:
                chrome_proxy = proxy_endpoint

        options = webdriver.ChromeOptions()
        options.add_argument(f"--user-data-dir={self.profile}")
        if chrome_proxy:
            options.add_argument(f"--proxy-server={chrome_proxy}")
        options.add_argument("--lang=vi-VN")
        options.add_argument("--window-size=1280,900")
        if not self.headless:
            options.add_argument("--window-position=80,50")
        options.add_argument("--disable-background-timer-throttling")
        options.add_argument("--disable-renderer-backgrounding")
        options.add_argument("--disable-backgrounding-occluded-windows")
        options.add_argument(
            "--disable-features=IntensiveWakeUpThrottling,CalculateNativeWinOcclusion,"
            "HeuristicMemorySaver,BatterySaverModeAvailable"
        )
        if self.headless:
            options.add_argument("--headless=new")
        options.add_experimental_option(
            "prefs",
            {
                "intl.accept_languages": "vi-VN,vi,en",
                "translate": {"enabled": False},
                "performance_tuning": {"high_efficiency_mode": {"state": 0}, "battery_saver_mode": {"state": 0}},
                "download.default_directory": str(self.downloads),
                "download.prompt_for_download": False,
                "download.directory_upgrade": True,
            },
        )

        svc = Service(log_output=subprocess.DEVNULL)
        if os.name == "nt":
            svc.creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

        for attempt in range(2):
            try:
                self.driver = webdriver.Chrome(options=options, service=svc)
                self.driver.set_page_load_timeout(60)
                self.driver.set_script_timeout(30)
                break
            except Exception as error:
                if attempt == 0:
                    free_profile(self.profile)
                    continue
                self.close()
                raise MuseFailure(
                    f"Không khởi động được Chrome cho tài khoản này. Kiểm tra Google Chrome đã cài trên máy. Chi tiết: {short_error(error)}"
                ) from None

    def close(self):
        self.closed = True
        try:
            if hasattr(self, "driver") and self.driver:
                self.driver.quit()
        except Exception:
            pass
        if self._bridge:
            try:
                self._bridge.close()
            except Exception:
                pass
            self._bridge = None

    def set_download_directory(self, downloads: str | Path):
        dl = Path(downloads).resolve()
        dl.mkdir(parents=True, exist_ok=True)
        self.driver.execute_cdp_cmd("Page.setDownloadBehavior", {"behavior": "allow", "downloadPath": str(dl)})
        self.downloads = dl

    def elements(self, selector: str):
        return self.driver.find_elements("css selector", selector)

    def named(self, selector: str, names: set[str]):
        for e in self.elements(selector):
            try:
                if e.is_displayed() and (e.accessible_name or "").strip() in names:
                    return e
            except Exception:
                continue
        return None

    def composer(self):
        box = self.named("textarea,input,[role='textbox']", {"Nhắn tin", "Message", "Ask anything"})
        if box:
            return box
        for e in self.elements("textarea,[role='textbox'][contenteditable='true']"):
            try:
                if e.is_displayed():
                    return e
            except Exception:
                continue
        return None

    def session_ready(self) -> bool:
        try:
            host = urlparse(self.driver.current_url).hostname or ""
            return (host == "muse.ai" or host.endswith(".muse.ai")) and self.composer() is not None
        except Exception:
            return False

    def wait(self, action, timeout: float, error: str):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            val = action()
            if val:
                return val
            time.sleep(1)
        raise MuseFailure(error)

    def guard(self):
        parts = []
        for el in self.elements("[role='alert'],[role='status']"):
            try:
                if el.is_displayed():
                    parts.append(el.text)
            except Exception:
                continue
        text = " ".join(parts).lower()
        if any(t in text for t in ("captcha", "verify you are human", "xác minh bạn là con người")):
            raise MuseFailure("Muse yêu cầu xác minh (CAPTCHA). Mở Đăng nhập Chrome để tự xác minh.", state="attention")
        if any(t in text for t in ("too many requests", "rate limit", "quá nhiều yêu cầu", "hết credit", "không đủ credit")):
            raise MuseFailure("Muse báo giới hạn hoặc hết credit. Tạm dừng tài khoản này.", state="limited", kind="quota")

    def check_session(self, timeout: int = 45) -> tuple[str, str]:
        try:
            self.driver.get("https://muse.ai")
        except Exception as err:
            text = str(err).lower()
            if "net::" in text or "err_" in text or "disconnected" in text or "proxy" in text:
                return "NETWORK_ERROR", "Không tải được muse.ai (kiểm tra mạng hoặc Proxy của tài khoản)."
            if "timeout" in text or "timed out" in text:
                return "NETWORK_ERROR", "muse.ai tải quá lâu (kiểm tra lại Proxy)."
            return "UNKNOWN", f"Chrome không mở được muse.ai ({short_error(err)})."
        deadline = time.monotonic() + timeout
        while True:
            try:
                url = self.driver.current_url or ""
                if url.startswith("chrome-error://"):
                    return "NETWORK_ERROR", "Không tải được muse.ai (lỗi mạng hoặc Proxy bị từ chối)."
                if self.session_ready():
                    return "LIVE", "Phiên Muse đang hoạt động bình thường."
                text = " ".join(e.text for e in self.elements("[role='alert'],[role='status'],h1,h2") if e.is_displayed()).lower()
                if any(t in text for t in ("too many requests", "rate limit", "quá nhiều yêu cầu", "429")):
                    return "RATE_LIMITED", "Muse báo quá nhiều yêu cầu (429)."
                if any(t in text for t in ("captcha", "verify you are human", "xác minh bạn là con người")):
                    return "LOGIN_REQUIRED", "Muse yêu cầu xác minh. Bấm Đăng nhập Chrome để xử lý."
                if self.named("input", {"Số di động hoặc email", "Mobile number or email", "Email"}):
                    return "LOGIN_REQUIRED", "Phiên Muse đã đăng xuất. Bấm Đăng nhập Chrome để nhập OTP."
            except Exception:
                return "UNKNOWN", "Chrome kiểm tra phiên đã đóng hoặc mất kết nối."
            if time.monotonic() >= deadline:
                return "UNKNOWN", "Không nhận diện được trang Muse sau khi tải."
            time.sleep(1)

    def _find_email_input(self):
        box = self.named("input", {"Số di động hoặc email", "Mobile number or email", "Email", "Email address"})
        if box:
            return box
        for e in self.elements("input[type='email'],input[name*='email' i],input[autocomplete='username']"):
            try:
                if e.is_displayed():
                    return e
            except Exception:
                continue
        return None

    def login(self, email: str, mailbox: str = "", wait_seconds: int = 300):
        """Mở Chrome tới muse.ai với Proxy riêng, tự điền email (và mở tab hộp thư OTP nếu có) rồi chờ đăng nhập xong."""
        self.phase("Đang mở muse.ai trên Chrome với Proxy riêng của tài khoản…")
        try:
            self.driver.get("https://muse.ai")
        except Exception as err:
            raise MuseFailure(f"Không tải được muse.ai (kiểm tra mạng hoặc Proxy riêng của tài khoản): {short_error(err)}") from None
        main = self.driver.current_window_handle

        mailbox_handle = None
        if mailbox:
            try:
                self.driver.switch_to.new_window("tab")
                mailbox_handle = self.driver.current_window_handle
                self.driver.get(mailbox)
            except Exception:
                mailbox_handle = None
            finally:
                try:
                    self.driver.switch_to.window(main)
                except Exception:
                    pass

        # Chờ tối đa 15s để tự điền email nếu hiện form đăng nhập; nếu không vẫn giữ Chrome mở để người dùng thao tác
        filled_email = False
        probe_until = time.monotonic() + 15
        while time.monotonic() < probe_until:
            if self.session_ready():
                self.phase("Phiên Muse đã đăng nhập sẵn!")
                return
            email_box = self._find_email_input()
            if email_box:
                try:
                    email_box.clear()
                    email_box.send_keys(email)
                    btn = self.named("button,[role='button']", {"Tiếp tục", "Continue", "Next"})
                    if btn:
                        btn.click()
                    filled_email = True
                except Exception:
                    pass
                break
            time.sleep(1)

        if filled_email:
            self.phase("Đã điền email trên Chrome — nhập mã OTP để hoàn tất đăng nhập…")
        else:
            self.phase("Đã mở Chrome — đăng nhập Muse trực tiếp trên cửa sổ Chrome (chờ tối đa 5 phút)…")

        until = time.monotonic() + wait_seconds
        while time.monotonic() < until:
            try:
                _ = self.driver.window_handles
            except Exception:
                raise MuseFailure("Cửa sổ Chrome đã bị đóng trước khi đăng nhập xong.") from None
            if self.session_ready():
                if mailbox_handle:
                    try:
                        self.driver.switch_to.window(mailbox_handle)
                        self.driver.close()
                    except Exception:
                        pass
                    try:
                        self.driver.switch_to.window(main)
                    except Exception:
                        pass
                self.phase("Đăng nhập Muse thành công!")
                return
            time.sleep(2)
        raise MuseFailure("Hết thời gian chờ đăng nhập trên Chrome (5 phút). Bấm Đăng nhập Chrome để thử lại.")

    def turn_count(self) -> int:
        try:
            return int(self.driver.execute_script(
                "return document.querySelectorAll('[role=\"log\"] [data-message-turn-id]').length"
            ) or 0)
        except Exception:
            return 0

    def new_chat(self):
        if self.side_chat:
            try:
                self.driver.get(self.SIDE_CHAT_URL)
                until = time.monotonic() + 25
                while time.monotonic() < until:
                    if "/thread/" in (self.driver.current_url or "") and self.composer() and not self.turn_count():
                        return
                    time.sleep(0.5)
            except Exception:
                pass
        self.driver.get("https://muse.ai")
        try:
            self.wait(lambda: self.composer(), 60, "Không mở được trang Muse (phiên có thể đã đăng xuất hoặc lỗi Proxy).")
        except MuseFailure as err:
            raise MuseFailure(str(err), state="attention", unsent=True) from None
        if self.turn_count():
            try:
                if self.driver.execute_script(JS_NEW_CHAT):
                    until = time.monotonic() + 12
                    while time.monotonic() < until and self.turn_count():
                        time.sleep(0.5)
                    self.wait(lambda: self.composer(), 20, "Không mở được cuộc trò chuyện mới trên Muse.")
            except Exception:
                pass

    def video_cards(self):
        cards = self.elements("[role='log'][aria-label='Tin nhắn chat'] [data-testid='hatch-chat-attachment-presentation-video']")
        return cards or self.elements("[role='log'] video") or self.elements("main video")

    @staticmethod
    def card_key(card) -> str:
        buttons = card.find_elements("css selector", "[role='button'][aria-label]")
        if buttons and buttons[0].get_attribute("aria-label"):
            return buttons[0].get_attribute("aria-label")
        videos = [card] if card.tag_name.lower() == "video" else card.find_elements("css selector", "video")
        for v in videos:
            src = v.get_attribute("currentSrc") or v.get_attribute("src") or ""
            if not src:
                inner = v.find_elements("css selector", "source[src]")
                src = inner[0].get_attribute("src") if inner else ""
            if src:
                return src
        return ""

    def attachments(self, box=None) -> dict:
        box = box or self.composer()
        if not box:
            return {"count": 0, "busy": False}
        try:
            return self.driver.execute_script(JS_ATTACHMENTS, box) or {"count": 0, "busy": False}
        except Exception:
            return {"count": 0, "busy": False}

    def clear_attachments(self):
        for _ in range(10):
            box = self.composer()
            if not self.attachments(box)["count"]:
                return
            if not box or not self.driver.execute_script(JS_REMOVE_ATTACHMENT, box):
                break
            time.sleep(0.6)

    def attach_images(self, paths: list[str | Path], timeout: int = 90):
        valid = [str(Path(p).resolve()) for p in paths if Path(p).is_file()]
        if not valid:
            return

        def image_inputs():
            cands = self.elements("input[type='file']")
            imgs = [e for e in cands if any(k in (e.get_attribute("accept") or "").lower() for k in ("image", ".png", ".jpg", ".jpeg", ".webp"))]
            return imgs or (cands if len(cands) == 1 else [])

        inputs = image_inputs()
        if not inputs:
            for btn in self.elements("button,[role='button']"):
                try:
                    lbl = " ".join((btn.accessible_name or "", btn.get_attribute("title") or "")).lower()
                    if btn.is_displayed() and re.search(r"đính kèm|attach|upload|tải lên|tải ảnh|thêm ảnh|add (photo|image|file)", lbl):
                        btn.click()
                        break
                except Exception:
                    continue
            inputs = self.wait(image_inputs, 10, "Không tìm thấy nút đính kèm ảnh trên Muse.")

        before = self.attachments()["count"]
        if len(valid) == 1 or inputs[0].get_attribute("multiple"):
            inputs[0].send_keys("\n".join(valid))
        else:
            for f in valid:
                image_inputs()[0].send_keys(f)
                time.sleep(1.2)
        self.phase(f"Đang tải {len(valid)} ảnh tham chiếu lên Muse…")
        deadline, settled = time.monotonic() + timeout, None
        while time.monotonic() < deadline:
            self.guard()
            st = self.attachments()
            if st["count"] - before >= len(valid) and not st["busy"]:
                settled = settled or time.monotonic()
                if time.monotonic() - settled >= 2:
                    return
            else:
                settled = None
            time.sleep(1)

    def quota_notice(self):
        try:
            text = self.driver.execute_script(
                "return [...document.querySelectorAll('[role=\"alert\"],[role=\"dialog\"],[role=\"status\"]')]"
                ".filter(e=>!e.closest('[role=\"log\"]')).map(e=>e.innerText||'').join(' ').slice(0,3000);"
            ) or ""
        except Exception:
            return None
        if QUOTA.search(text):
            until = quota_reset(text)
            return MuseFailure("Tài khoản Muse đã hết hạn mức tạo video.", state="limited", kind="quota", until=until)
        return None

    def reply_text(self, marker: str) -> str:
        try:
            return self.driver.execute_script(
                """
                const marker=arguments[0];
                for (const log of document.querySelectorAll('[role="log"]')) {
                  const ps=[...log.querySelectorAll('p')];
                  let i=-1; ps.forEach((p,k)=>{ if (p.innerText.replace(/\\s+/g,' ').includes(marker)) i=k; });
                  if (i>=0) return ps.slice(i+1).map(p=>p.innerText).join(' ').slice(0,4000);
                }
                return '';
                """,
                marker,
            ) or ""
        except Exception:
            return ""

    def download_item(self):
        for e in self.elements("[role='menuitem'],[role='menuitemradio'],[role='option']"):
            try:
                lbl = f"{e.accessible_name or ''} {e.text or ''}".lower()
                if e.is_displayed() and re.search(r"tải xuống|tải về|tải video|lưu video|download", lbl):
                    return e
            except Exception:
                continue
        return None

    def generate(
        self,
        prompt: str,
        aspect: str = "9:16",
        duration: int = 5,
        images: list[str | Path] | None = None,
        timeout: int = 1200,
        stop_event=None,
    ) -> Path:
        """Gửi 1 prompt lên Muse qua Chrome, chờ video hoàn thành và tải file MP4 chuẩn về thư mục downloads."""
        from selenium.webdriver.common.action_chains import ActionChains
        from selenium.webdriver.common.keys import Keys

        self.phase("Mở cuộc trò chuyện mới trên Muse…")
        self.new_chat()
        self.guard()
        notice = self.quota_notice()
        if notice:
            notice.unsent = True
            raise notice

        # Nếu tài khoản đang bận tạo video trước đó thì chờ tối đa 10 phút
        busy_until = time.monotonic() + 600
        while self.named("button", {"Dừng", "Stop"}):
            if stop_event and stop_event.is_set():
                raise MuseFailure("Đã tạm dừng theo yêu cầu người dùng.", unsent=True)
            if time.monotonic() >= busy_until:
                raise MuseFailure("Muse đang bận quá lâu; đưa prompt lại hàng đợi.", unsent=True)
            self.phase("Muse đang hoàn tất video trước… chờ rồi gửi prompt")
            time.sleep(5)

        box = self.composer()
        if not box:
            raise MuseFailure("Phiên Muse đã hết hạn. Vào tab Muse & Proxy bấm Đăng nhập Chrome.", state="attention", unsent=True)

        self.clear_attachments()
        if images:
            self.attach_images(images)
            box = self.wait(self.composer, 10, "Không tìm thấy lại ô nhập sau khi đính kèm ảnh.")

        before_cards = {self.card_key(c) for c in self.video_cards()}
        files_before = set(self.downloads.iterdir())
        request = compose_request(prompt, aspect=aspect, duration=duration)
        marker = prompt_marker(request)

        box.clear()
        box.click()
        for idx, line in enumerate(request.split("\n")):
            if idx:
                ActionChains(self.driver).key_down(Keys.SHIFT).send_keys(Keys.ENTER).key_up(Keys.SHIFT).perform()
            if line:
                box.send_keys(line)
        box.send_keys(Keys.ENTER)
        self.phase("Đã gửi prompt — Muse đang tạo video…")

        # Chờ khung video mới xuất hiện
        until = time.monotonic() + timeout
        new_card = None
        last_reply, reply_since, answered = None, time.monotonic(), 0
        while time.monotonic() < until:
            if stop_event and stop_event.is_set():
                raise MuseFailure("Đã dừng theo yêu cầu người dùng.", pending=True)
            self.guard()
            for card in self.video_cards():
                try:
                    key = self.card_key(card)
                    if not key or key in before_cards:
                        continue
                    if self.driver.execute_script(JS_IN_SEGMENT, card, marker):
                        new_card = card
                        break
                except Exception:
                    continue
            if new_card:
                break
            reply = self.reply_text(marker)
            problem = reply_problem(reply.split(AUTO_REPLY_TAG)[-1] if AUTO_REPLY_TAG in reply else reply)
            if problem:
                raise MuseFailure(*problem)
            notice = self.quota_notice()
            if notice:
                raise notice
            if reply != last_reply:
                last_reply, reply_since = reply, time.monotonic()
            elif (
                needs_answer(reply)
                and time.monotonic() - reply_since >= 8
                and answered < AUTO_REPLY_MAX
                and not self.named("button", {"Dừng", "Stop"})
            ):
                b = self.composer()
                if b:
                    b.clear()
                    b.click()
                    b.send_keys(AUTO_REPLY)
                    b.send_keys(Keys.ENTER)
                    answered += 1
                    self.phase(f"Muse hỏi xác nhận — đã tự trả lời đồng ý (lần {answered})")
                    last_reply, reply_since = None, time.monotonic()
            time.sleep(3)

        if not new_card:
            raise MuseFailure(f"Muse chưa trả video sau {timeout // 60} phút.", pending=True)

        # Bấm ··· → Tải xuống
        self.phase("Đã có video — đang tải MP4 từ Muse…")
        for _attempt in range(3):
            try:
                host = new_card
                menu = None
                for _ in range(8):
                    host = host.find_element("xpath", "..")
                    if host.get_attribute("role") == "log":
                        break
                    cands = [
                        b
                        for b in host.find_elements("css selector", "button[aria-label],[role='button'][aria-label]")
                        if (b.get_attribute("aria-label") or "").strip() in MENU_LABELS
                    ]
                    if len(cands) == 1:
                        menu = cands[0]
                        break
                ActionChains(self.driver).move_to_element(new_card).perform()
                if menu is None:
                    raise MuseFailure("Không tìm thấy nút ··· để tải video trên Muse.", pending=True)
                menu.click()
                dl_btn = self.wait(
                    lambda: self.named("[role='menuitem'],[role='menuitemradio'],[role='option']", DOWNLOAD_LABELS)
                    or self.download_item(),
                    15,
                    "Menu video Muse không thấy nút Tải xuống.",
                )
                dl_btn.click()
                break
            except MuseFailure:
                raise
            except Exception:
                time.sleep(2)

        # Chờ file MP4 tải hoàn tất và kiểm tra hợp lệ
        dl_until = time.monotonic() + 480
        stable, prev = 0, None
        while time.monotonic() < dl_until:
            new_files = [p for p in self.downloads.iterdir() if p not in files_before and p.is_file()]
            partial = any(p.suffix.lower() in (".crdownload", ".tmp", ".part") for p in new_files)
            mp4s = [p for p in new_files if p.suffix.lower() == ".mp4"]
            if not partial and mp4s:
                vid = min(mp4s, key=lambda p: (p.stat().st_mtime, len(p.name)))
                sig = (str(vid), vid.stat().st_size)
                stable = stable + 1 if sig == prev else 0
                prev = sig
                if stable >= 2 and video_tools.valid_mp4(vid):
                    return vid
            time.sleep(2)
        raise MuseFailure("Đã bấm Tải xuống nhưng file MP4 chưa tải hoàn tất.", pending=True)
