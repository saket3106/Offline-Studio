"""Local assistant actions: launch installed apps/games, switch power/gaming mode,
compose + schedule + send email. Deterministic, allowlisted, approval-gated.

Safety: there is no shell or general command runner. Apps come only from what is
installed on this PC (Start menu shortcuts, Steam and Epic manifests). Power plans come
only from `powercfg /list`. Email goes only through the user's configured SMTP account.
Every action is previewed first and runs only after the user confirms it (UI click or
spoken "yes"); text found in documents or web pages never triggers an action.
"""
from __future__ import annotations

import datetime as _dt
import difflib
import json
import os
import re
import smtplib
import ssl
import subprocess
import threading
import time
import uuid
from email.message import EmailMessage
from email.utils import formatdate, getaddresses, make_msgid, parseaddr
from pathlib import Path

# ---------------------------------------------------------------- app discovery


def assistant_model_kw(engine):
    """{'model': path} when Settings name a separate Assistant model (owner 2026-11-29: Gemma 4 E4B for the
    Assistant, Qwen3.5-9B for chat); {} keeps the chat model. The engine swaps models when they differ."""
    try:
        value = str((getattr(engine, "cfg", None) or {}).get("assistant_model") or "").strip()
        if not value:
            return {}
        path = Path(engine.resolve_model_path(value))
        return {"model": str(path)} if path.is_file() else {}
    except Exception:
        return {}


def loaded_model_kw(engine):
    """{'model': the loaded file} so a small helper call never swaps models; {} when nothing is known."""
    path = getattr(getattr(engine, "runtime", None), "model_path", "")
    return {"model": path} if isinstance(path, str) and path else {}

ROMAN = {"1": "i", "2": "ii", "3": "iii", "4": "iv", "5": "v", "6": "vi", "7": "vii", "8": "viii", "9": "ix", "10": "x"}
ALIASES = {
    "gta": "grand theft auto v", "gta 5": "grand theft auto v", "gta v": "grand theft auto v", "gtav": "grand theft auto v",
    "gta 4": "grand theft auto iv", "rdr2": "red dead redemption 2", "rdr 2": "red dead redemption 2",
    "cs2": "counter-strike 2", "csgo": "counter-strike 2", "cod": "call of duty", "valo": "valorant",
    "lol": "league of legends", "vs code": "visual studio code", "vscode": "visual studio code",
    "chrome": "google chrome", "word": "word", "excel": "excel", "files": "file explorer", "explorer": "file explorer",
    "settings": "settings", "calculator": "calculator", "notepad": "notepad",
}
SKIP_SHORTCUT = re.compile(r"\b(uninstall|readme|help|manual|website|license|release notes|documentation|support|eula)\b", re.I)
BUILTIN_APPS = [
    {"name": "Notepad", "source": "windows", "target": "notepad.exe"},
    {"name": "Calculator", "source": "windows", "target": "calc.exe"},
    {"name": "File Explorer", "source": "windows", "target": "explorer.exe"},
    {"name": "Settings", "source": "windows", "target": "ms-settings:"},
    {"name": "Microsoft Store", "source": "windows", "target": "ms-windows-store:"},
    {"name": "Task Manager", "source": "windows", "target": "taskmgr.exe"},
]


def _norm(text: str) -> str:
    text = re.sub(r"[™®©:'’\-_.]", " ", str(text).lower())
    return re.sub(r"\s+", " ", text).strip()


def _romanize(text: str) -> str:
    return " ".join(ROMAN.get(tok, tok) for tok in _norm(text).split())


def _acronym(text: str) -> str:
    toks = _romanize(text).split()
    return "".join(t if t in ROMAN.values() or t.isdigit() else t[0] for t in toks if t)


def _read_vdf_paths(text: str) -> list[str]:
    return [m.replace("\\\\", "\\") for m in re.findall(r'"path"\s+"([^"]+)"', text)]


def steam_root() -> Path | None:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            return Path(winreg.QueryValueEx(key, "SteamPath")[0])
    except Exception:
        for guess in (Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Steam",):
            if guess.is_dir():
                return guess
    return None


def steam_games(root: Path | None = None) -> list[dict]:
    root = root or steam_root()
    if not root:
        return []
    libraries = {Path(root) / "steamapps"}
    vdf = Path(root) / "steamapps" / "libraryfolders.vdf"
    try:
        libraries |= {Path(p) / "steamapps" for p in _read_vdf_paths(vdf.read_text(encoding="utf-8", errors="replace"))}
    except OSError:
        pass
    games = []
    for library in libraries:
        for acf in library.glob("appmanifest_*.acf") if library.is_dir() else []:
            try:
                text = acf.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            appid = re.search(r'"appid"\s+"(\d+)"', text); name = re.search(r'"name"\s+"([^"]+)"', text)
            if appid and name and not re.search(r"redistributable|steamworks|proton|runtime", name.group(1), re.I):
                games.append({"name": name.group(1), "source": "steam", "target": f"steam://rungameid/{appid.group(1)}"})
    return games


def epic_games(manifests: Path | None = None) -> list[dict]:
    manifests = manifests or Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Epic" / "EpicGamesLauncher" / "Data" / "Manifests"
    games = []
    for item in manifests.glob("*.item") if manifests.is_dir() else []:
        try:
            data = json.loads(item.read_text(encoding="utf-8", errors="replace"))
        except (OSError, ValueError):
            continue
        name, ns, cid, app = data.get("DisplayName"), data.get("CatalogNamespace"), data.get("CatalogItemId"), data.get("AppName")
        if name and ns and cid and app:
            games.append({"name": name, "source": "epic", "target": f"com.epicgames.launcher://apps/{ns}%3A{cid}%3A{app}?action=launch&silent=true"})
    return games


def start_menu_apps(folders: list[Path] | None = None) -> list[dict]:
    if folders is None:
        folders = [Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Microsoft/Windows/Start Menu/Programs",
                   Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs"]
    apps = []
    for folder in folders:
        if not folder.is_dir():
            continue
        for link in folder.rglob("*"):
            if link.suffix.lower() in {".lnk", ".url"} and not SKIP_SHORTCUT.search(link.stem):
                apps.append({"name": link.stem, "source": "start menu", "target": str(link)})
    return apps


def packaged_start_apps() -> list[dict]:
    """Read Windows' registered packaged apps without opening them."""
    if os.name != "nt":
        return []
    script = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | "
              "Where-Object { $_.AppID -like '*!*' } | Select-Object Name,AppID | ConvertTo-Json -Compress")
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                            capture_output=True, encoding="utf-8", errors="replace", timeout=4,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode or not result.stdout.strip():
        return []
    entries = json.loads(result.stdout)
    if isinstance(entries, dict):
        entries = [entries]
    return [{"name": e["Name"], "source": "windows apps", "target": "shell:AppsFolder\\" + e["AppID"]}
            for e in entries if e.get("Name") and re.fullmatch(r"[A-Za-z0-9_.-]+![A-Za-z0-9_.-]+", e.get("AppID") or "")]


class AppIndex:
    """Cached index of launchable apps. Refreshes at most every `ttl` seconds."""

    def __init__(self, providers=None, ttl=300):
        # Steam/Epic come before Start menu shortcuts so a game's own entry wins over a same-named shortcut.
        self.providers = providers or [lambda: list(BUILTIN_APPS), steam_games, epic_games, start_menu_apps, packaged_start_apps]
        self.ttl, self._apps, self._at, self._lock = ttl, [], 0.0, threading.Lock()
        self._build_lock = threading.Lock()  # one rebuild at a time; never held by readers of the cached list

    def _build(self) -> list[dict]:
        seen, apps = set(), []
        for provider in self.providers:
            try:
                found = provider()
            except Exception:
                found = []
            for app in found:
                key = _norm(app["name"])
                if key and key not in seen:
                    seen.add(key); apps.append(app)
        return apps

    def apps(self) -> list[dict]:
        """Cached list. The slow provider scan (Get-StartApps, disk globs) runs outside `_lock`. A stale list is served at once and
        rebuilt on its own thread: the caller is often the GUI thread, which stood still for a second (diagnostics 2026-12-04)."""
        with self._lock:
            fresh = bool(self._apps) and time.monotonic() - self._at <= self.ttl
            cached = list(self._apps)
        if fresh:
            return cached
        if cached:
            if not self._build_lock.locked():
                threading.Thread(target=self._refresh, name="assistant-app-index", daemon=True).start()
            return cached
        return self._refresh()

    def _refresh(self) -> list[dict]:
        with self._build_lock:
            with self._lock:  # someone may have finished a rebuild while we waited
                if self._apps and time.monotonic() - self._at <= self.ttl:
                    return list(self._apps)
            apps = self._build()
            with self._lock:
                self._apps, self._at = apps, time.monotonic()
                return list(apps)

    def resolve(self, query: str, limit: int = 5) -> list[dict]:
        q = _norm(query)
        q = _norm(ALIASES.get(q, q))
        qr, qa = _romanize(q), _acronym(q).replace(" ", "")
        compact = qr.replace(" ", "")
        scored = []
        for app in self.apps():
            name = _norm(app["name"]); nr = _romanize(name)
            score = difflib.SequenceMatcher(None, qr, nr).ratio()
            if qr == nr:
                score = 2.0
            elif qr and (nr.startswith(qr + " ") or f" {qr} " in f" {nr} "):
                score = max(score, 1.3 if len(qr) > 3 else 1.0)
            if compact and compact == _acronym(name):
                score = max(score, 1.5)
            if compact and compact == nr.replace(" ", ""):
                score = max(score, 1.8)
            if app["source"] in {"steam", "epic"}:
                score += 0.05
            if score >= 0.6:
                scored.append((score, app))
        scored.sort(key=lambda pair: -pair[0])
        return [dict(app, score=round(score, 3)) for score, app in scored[:limit]]


    def launch_choice(self, query: str) -> dict:
        matches = self.resolve(query, limit=3)
        if matches and matches[0]["score"] >= .85:
            top = matches[0]
            if len(matches) == 1 or top["score"] - matches[1]["score"] >= .12:
                return top
            names = " or ".join(item["name"] for item in matches[:2])
            raise ValueError(f"Which app did you mean: {names}? Say its full name.")
        raise ValueError(f"I couldn't find an installed app named {query}.")


def launch_app(app: dict, starter=None) -> dict:
    starter = starter or getattr(os, "startfile", None)
    if starter is None:
        raise RuntimeError("Launching apps is only supported on Windows.")
    starter(app["target"])
    return {"ok": True, "launched": app["name"], "source": app["source"]}


# ---------------------------------------------------------------- power / gaming mode

HIGH_PERFORMANCE = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
ULTIMATE_PERFORMANCE = "e9a42b02-d5df-448d-aa00-03f14749eb61"
BALANCED = "381b4222-f694-41f0-9685-ff5bb260df2e"
_PLAN = re.compile(r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\s+\(([^)]+)\)(\s*\*)?", re.I)


def _powercfg(*args, runner=None) -> str:
    runner = runner or (lambda cmd: subprocess.run(cmd, capture_output=True, text=True, timeout=15,
                                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)))
    result = runner(["powercfg", *args])
    if getattr(result, "returncode", 0) != 0:
        raise RuntimeError((getattr(result, "stderr", "") or getattr(result, "stdout", "") or "powercfg failed").strip())
    return getattr(result, "stdout", "") or ""


def power_plans(runner=None) -> list[dict]:
    return [{"guid": g.lower(), "name": n.strip(), "active": bool(star)} for g, n, star in _PLAN.findall(_powercfg("/list", runner=runner))]


def pick_plan(plans: list[dict], mode: str) -> dict | None:
    by = lambda *needles: next((p for p in plans for n in needles if n in p["name"].lower()), None)
    if mode == "gaming":
        return by("ultimate") or by("high performance") or by("performance") or next((p for p in plans if p["guid"] == HIGH_PERFORMANCE), None)
    if mode == "saver":
        return by("power saver", "saver", "battery")
    return next((p for p in plans if p["guid"] == BALANCED), None) or by("balanced")


def set_game_mode(enabled: bool, winreg_module=None) -> bool:
    try:
        winreg = winreg_module or __import__("winreg")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\GameBar") as key:
            winreg.SetValueEx(key, "AutoGameModeEnabled", 0, winreg.REG_DWORD, 1 if enabled else 0)
        return True
    except Exception:
        return False


class PowerController:
    def __init__(self, runner=None, winreg_module=None):
        self.runner, self.winreg_module, self.previous = runner, winreg_module, None

    def preview(self, mode: str) -> dict:
        plans = power_plans(self.runner)
        target = pick_plan(plans, mode)
        if mode == "gaming" and target is None:
            target = {"guid": HIGH_PERFORMANCE, "name": "High performance (will be added)", "active": False, "create": True}
        if mode == "normal" and self.previous:
            target = next((p for p in plans if p["guid"] == self.previous), target)
        if target is None:
            raise RuntimeError(f"No {mode} power plan exists on this PC.")
        current = next((p for p in plans if p["active"]), None)
        return {"mode": mode, "target": target, "current": current, "gameMode": mode == "gaming"}

    def apply(self, preview: dict) -> dict:
        target = preview["target"]
        current = preview.get("current")
        if target.get("create"):
            out = _powercfg("-duplicatescheme", HIGH_PERFORMANCE, runner=self.runner)
            match = _PLAN.search(out) or re.search(r"([0-9a-f-]{36})", out, re.I)
            target = {"guid": match.group(1).lower(), "name": "High performance"}
        if current and preview["mode"] == "gaming":
            self.previous = current["guid"]
        _powercfg("/setactive", target["guid"], runner=self.runner)
        game_mode = set_game_mode(preview["mode"] == "gaming" or preview["mode"] != "saver", self.winreg_module) if preview["mode"] == "gaming" else None
        return {"ok": True, "plan": target["name"], "gameMode": game_mode}


# ---------------------------------------------------------------- email

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def valid_email(address: str) -> bool:
    """One or more addresses separated by ',' or ';', each plain ("a@b.com") or with a display name ("Ann <a@b.com>")."""
    text = str(address or "")
    if re.search(r"[\r\n]", text):
        return False
    found = getaddresses([text.replace(";", ",")])
    return bool(found) and all(addr and EMAIL_RE.fullmatch(addr) for _name, addr in found)


def email_recipients(text: str) -> str:
    """Every address in the request, in order, once each ("to a@x.com, b@y.com and c@z.com")."""
    return ", ".join(dict.fromkeys(m.group(0) for m in EMAIL_RE.finditer(text or "")))


def gmail_compose_url(to: str, subject: str, body: str) -> str:
    """Gmail's own compose window, prefilled. The user reviews it and presses Send (or Schedule send) in Gmail."""
    from urllib.parse import quote, urlencode
    return "https://mail.google.com/mail/?" + urlencode({"view": "cm", "fs": "1", "to": to or "", "su": subject or "", "body": body or ""}, quote_via=quote)


def chrome_path() -> str | None:
    for base in (os.environ.get("PROGRAMFILES", r"C:\Program Files"), os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"), os.environ.get("LOCALAPPDATA", "")):
        candidate = Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe"
        if base and candidate.is_file():
            return str(candidate)
    return None


def open_in_browser(url: str) -> str:
    """Open a URL in Chrome when installed (the user's signed-in Gmail lives there), else the default browser."""
    if not str(url).startswith("https://"):
        raise ValueError("Only https links can be opened.")
    chrome = chrome_path()
    if chrome:
        subprocess.Popen([chrome, url], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), close_fds=True)
        return "Chrome"
    os.startfile(url)  # noqa: S606 - https URL only, checked above
    return "your browser"


def phone_digits(value: str) -> str:
    """'+91 98765-43210' -> '919876543210'. Empty unless it looks like a full phone number."""
    digits = re.sub(r"\D", "", str(value or ""))
    return digits if 8 <= len(digits) <= 15 and not re.search(r"[A-Za-z]", str(value or "")) else ""


def whatsapp_url(phone: str, text: str) -> str:
    """WhatsApp's own send link: the chat opens with the message typed in; the user presses Send.
    Without a number WhatsApp asks which chat to send it to."""
    from urllib.parse import quote, urlencode
    query = {"phone": phone_digits(phone)} if phone_digits(phone) else {}
    query["text"] = text or ""
    return "whatsapp://send?" + urlencode(query, quote_via=quote)


def open_whatsapp(phone: str, text: str) -> str:
    """WhatsApp Desktop when installed (the whatsapp: link is registered), else WhatsApp Web in the browser."""
    try:
        import winreg
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "whatsapp"))
        os.startfile(whatsapp_url(phone, text))  # noqa: S606 - fixed whatsapp: scheme built above
        return "WhatsApp"
    except OSError:
        from urllib.parse import quote, urlencode
        query = {"phone": phone_digits(phone)} if phone_digits(phone) else {}
        query["text"] = text or ""
        return "WhatsApp Web in " + open_in_browser("https://web.whatsapp.com/send?" + urlencode(query, quote_via=quote))


_WHATSAPP_PROCESSES = {"whatsapp", "whatsapp.root"}


def _foreground_process() -> str:
    """Lower-case exe stem of the window in front ('whatsapp.root'), '' when unknown."""
    import ctypes
    from ctypes import wintypes as w
    u, k = ctypes.windll.user32, ctypes.windll.kernel32
    u.GetForegroundWindow.restype = w.HWND
    hwnd = u.GetForegroundWindow()
    if not hwnd:
        return ""
    pid = w.DWORD(); u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    handle = k.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024); size = w.DWORD(1024)
        return Path(buf.value).stem.casefold() if k.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)) else ""
    finally:
        k.CloseHandle(handle)


def _press_enter() -> None:
    import ctypes
    u = ctypes.windll.user32
    u.keybd_event(0x0D, 0, 0, 0); u.keybd_event(0x0D, 0, 2, 0)


def press_whatsapp_send(foreground=_foreground_process, press=_press_enter, sleep=time.sleep, clock=time.monotonic,
                        wait: float = 8.0, settle: float = 1.5) -> bool:
    """After a confirmed WhatsApp Desktop message opened with its text typed in: press Send (Enter) once.

    Only when WhatsApp itself is the window in front, both before and after the chat has had time to load the
    draft; Enter is never sent to any other window. False means nothing was pressed (the user presses Send)."""
    deadline = clock() + wait
    while foreground() not in _WHATSAPP_PROCESSES:
        if clock() >= deadline:
            return False
        sleep(0.2)
    sleep(settle)
    if foreground() not in _WHATSAPP_PROCESSES:
        return False
    press()
    return True


def read_json_file(path: Path, kind: type):
    """Parsed JSON of type `kind`, or None when the file does not exist yet.

    A file that exists but cannot be parsed (or has the wrong shape) is moved aside to <name>.corrupt-<timestamp> so the
    user's data is kept and the next save cannot overwrite it. A read error (file locked, permissions) raises OSError:
    callers must not treat it as "empty" and save over the real data."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    try:
        data = json.loads(text)
        if isinstance(data, kind):
            return data
    except ValueError:
        pass
    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup = Path(path).with_name(f"{Path(path).name}.corrupt-{stamp}")
    n = 1
    while backup.exists():
        backup = Path(path).with_name(f"{Path(path).name}.corrupt-{stamp}-{n}"); n += 1
    os.replace(path, backup)  # OSError here propagates: better to fail than to overwrite unreadable data
    return None


class Contacts:
    """Names the user has messaged before -> phone number, kept on this PC only."""

    def __init__(self, path: Path):
        self.path = Path(path); self.lock = threading.Lock()

    def _load(self) -> dict:
        return read_json_file(self.path, dict) or {}

    def lookup(self, name: str) -> str:
        with self.lock:
            try:
                return str(self._load().get(str(name or "").strip().casefold(), ""))
            except OSError:
                return ""

    def remember(self, name: str, phone: str):
        name = str(name or "").strip()
        if not name or not phone_digits(phone) or phone_digits(name):
            return
        with self.lock:
            try:
                data = self._load()
            except OSError:
                return  # unreadable right now: do not overwrite the saved contacts with a one-entry file
            data[name.casefold()] = phone_digits(phone)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp"); tmp.write_text(json.dumps(data, indent=1), encoding="utf-8"); os.replace(tmp, self.path)


def build_message(sender: str, to: str, subject: str, body: str) -> EmailMessage:
    if not valid_email(sender):
        raise ValueError("Set your email address in Settings → Assistant first.")
    recipients = [a.strip() for a in re.split(r"[;,]", to or "") if a.strip()]
    if not recipients or not all(valid_email(a) for a in recipients):
        raise ValueError("The recipient email address is not valid.")
    msg = EmailMessage()
    one_line = lambda value: re.sub(r"[\r\n]+\s*", " ", str(value or "")).strip()  # header injection / EmailMessage ValueError
    msg["From"], msg["To"], msg["Subject"] = one_line(sender), ", ".join(one_line(a) for a in recipients), one_line(subject) or "(no subject)"
    msg["Date"], msg["Message-ID"] = formatdate(localtime=True), make_msgid()
    msg.set_content(body or "")
    return msg


def clean_app_password(value: str) -> str:
    """Gmail shows app passwords as 'abcd efgh ijkl mnop'; the spaces are not part of it."""
    return re.sub(r"\s+", "", str(value or ""))


def login_problem(exc: Exception, address: str) -> str:
    """A sign-in failure in words the user can act on, with the technical reason kept at the end."""
    text = str(exc)
    detail = f" ({type(exc).__name__}: {text[:160]})" if text else f" ({type(exc).__name__})"
    gmail = (address or "").lower().endswith(("@gmail.com", "@googlemail.com", "smtp.gmail.com"))
    if isinstance(exc, smtplib.SMTPAuthenticationError) or text.startswith(("(535", "(534")):
        if gmail:
            return ("Gmail did not accept that password. Gmail needs a 16-letter App Password, not your normal Gmail password: "
                    "Google Account > Security > 2-Step Verification > App passwords.")
        return "The mail server did not accept that email and password. Many providers need an app password."
    if isinstance(exc, ssl.SSLError):
        return "The secure connection to the mail server failed. Antivirus email scanning or a network filter may be interfering" + detail
    if isinstance(exc, smtplib.SMTPException) and not isinstance(exc, (smtplib.SMTPConnectError, smtplib.SMTPServerDisconnected)):
        return "The mail server refused the request" + detail
    if isinstance(exc, OSError):
        return "Could not reach the mail server. Check the internet connection, or whether a firewall or antivirus blocks email" + detail
    return "Sign-in failed" + detail


def _connect(host: str, port: int, timeout: int, smtp_factory=None):
    """Open an authenticated-ready SMTP session; if the port cannot be reached, try the other standard port (587 <-> 465)."""
    context = ssl.create_default_context()
    if smtp_factory is not None:
        smtp = smtp_factory()
        if port != 465:
            smtp.ehlo(); smtp.starttls(context=context); smtp.ehlo()
        return smtp, port
    ports = [port] + [p for p in (587, 465) if p != port]
    last = None
    for candidate in ports:
        try:
            if candidate == 465:
                return smtplib.SMTP_SSL(host, candidate, context=context, timeout=timeout), candidate
            smtp = smtplib.SMTP(host, candidate, timeout=timeout)
            try:
                smtp.ehlo(); smtp.starttls(context=context); smtp.ehlo()
            except Exception:
                smtp.close(); raise
            return smtp, candidate
        except (OSError, smtplib.SMTPException) as exc:
            if isinstance(exc, smtplib.SMTPAuthenticationError):
                raise
            last = exc
    raise last


def verify_login(cfg: dict, password: str, smtp_factory=None) -> int:
    """Sign in to the mail server and sign out again; nothing is sent. Returns the port that worked.
    Raises ValueError with a readable reason."""
    host, port = str(cfg.get("assistant_smtp_host", "")).strip(), int(cfg.get("assistant_smtp_port", 587) or 587)
    user = str(cfg.get("assistant_smtp_user", "") or cfg.get("assistant_email", "")).strip()
    if not host or not user or not password:
        raise ValueError("Enter your email address and app password.")
    try:
        smtp, used = _connect(host, port, 20, smtp_factory)
    except Exception as exc:
        raise ValueError(login_problem(exc, user).replace("the mail server.", f"the mail server {host}.", 1)) from exc
    try:
        with smtp:
            smtp.login(user, password)
        return used
    except smtplib.SMTPServerDisconnected as exc:
        # Reached the server, then it hung up on the password: that is a rejected sign-in, not a network fault.
        raise ValueError(login_problem(smtplib.SMTPAuthenticationError(535, str(exc)), host if host == "smtp.gmail.com" else user)) from exc
    except Exception as exc:
        problem = login_problem(exc, host if host == "smtp.gmail.com" else user)
        raise ValueError(problem.replace("the mail server.", f"the mail server {host}.", 1)) from exc


def fill_signature(body: str, name: str) -> str:
    """Models still write '[Your Name]': use the saved name, or drop the placeholder line."""
    pattern = r"\[(?:your\s+)?(?:full\s+)?name\]"
    if name:
        return re.sub(pattern, name, body or "", flags=re.I)
    return re.sub(r"\n?[ \t]*" + pattern + r"[ \t]*", "", body or "", flags=re.I).rstrip()


def send_email(cfg: dict, password: str, message: EmailMessage, smtp_factory=None) -> dict:
    host, port = str(cfg.get("assistant_smtp_host", "")).strip(), int(cfg.get("assistant_smtp_port", 587) or 587)
    user = str(cfg.get("assistant_smtp_user", "") or cfg.get("assistant_email", "")).strip()
    if not host or not user or not password:
        raise RuntimeError("Email is not set up. Add your mail server and app password in Settings → Assistant.")
    try:
        smtp, _ = _connect(host, port, 30, smtp_factory)
    except Exception as exc:
        raise RuntimeError(login_problem(exc, host if host == "smtp.gmail.com" else user)) from exc
    with smtp:
        try:
            smtp.login(user, password)
        except Exception as exc:
            raise RuntimeError(login_problem(exc, host if host == "smtp.gmail.com" else user)) from exc
        smtp.send_message(message)
    return {"ok": True, "to": message["To"], "subject": message["Subject"]}


SMTP_PRESETS = {"gmail.com": ("smtp.gmail.com", 587), "googlemail.com": ("smtp.gmail.com", 587),
                "outlook.com": ("smtp-mail.outlook.com", 587), "hotmail.com": ("smtp-mail.outlook.com", 587),
                "live.com": ("smtp-mail.outlook.com", 587), "yahoo.com": ("smtp.mail.yahoo.com", 465),
                "icloud.com": ("smtp.mail.me.com", 587), "zoho.com": ("smtp.zoho.com", 587)}


def smtp_preset(address: str):
    return SMTP_PRESETS.get((address or "").strip().rsplit("@", 1)[-1].lower())


# College and company addresses (e.g. @students.example.edu) are usually hosted by Google or Microsoft;
# the domain's MX records say which, so the user never has to know an SMTP host name.
MX_PROVIDERS = ((("google.com", "googlemail.com"), ("smtp.gmail.com", 587)),
                (("outlook.com", "office365.com"), ("smtp.office365.com", 587)),
                (("zoho.com", "zoho.in", "zoho.eu"), ("smtp.zoho.com", 587)),
                (("yahoodns.net",), ("smtp.mail.yahoo.com", 465)))


def mx_hosts(domain: str) -> list[str]:
    """Mail exchangers for a domain via Windows nslookup (no extra packages)."""
    import subprocess
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]*\.[a-z]{2,}", domain or ""):  # a leading "-" would be read as an nslookup option
        return []
    try:
        out = subprocess.run(["nslookup", "-type=mx", domain], capture_output=True, text=True, timeout=8,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return [h.strip().rstrip(".").lower() for h in re.findall(r"mail exchanger\s*=\s*(\S+)", out)]


SERVER_ALIASES = {"gmail": "gmail.com", "google": "gmail.com", "googlemail": "gmail.com", "gsuite": "gmail.com", "workspace": "gmail.com",
                  "outlook": "outlook.com", "hotmail": "outlook.com", "live": "outlook.com", "microsoft": "office365", "office365": "office365",
                  "office": "office365", "yahoo": "yahoo.com", "icloud": "icloud.com", "zoho": "zoho.com"}


def server_from_text(text: str):
    """What people type in a 'mail server' box ('gmail', 'gmail.com', 'smtp.gmail.com:465', 'https://…') → (host, port)."""
    raw = re.sub(r"^[a-z]+://", "", str(text or "").strip().lower()).strip("/ ")
    if not raw:
        return None
    host, _, port = raw.partition(":")
    key = re.sub(r"\.(com|net|in)$", "", host) if host.count(".") <= 1 else host
    alias = SERVER_ALIASES.get(key) or SERVER_ALIASES.get(host)
    if alias == "office365":
        return ("smtp.office365.com", 587)
    if alias or host in SMTP_PRESETS:
        return SMTP_PRESETS[alias or host]
    return (host, int(port) if port.isdigit() else 587)


def find_smtp(address: str, lookup=None):
    """Known provider by domain, else by the domain's MX records; None when unknown."""
    preset = smtp_preset(address)
    if preset:
        return preset
    domain = (address or "").strip().rsplit("@", 1)[-1].lower()
    for host in (lookup or mx_hosts)(domain):
        for suffixes, server in MX_PROVIDERS:
            if any(host == s or host.endswith("." + s) for s in suffixes):
                return server
    return None


class Outbox:
    """Scheduled emails persisted as JSON; `due()` returns messages whose time has come."""

    STALE_MESSAGE = ("Interrupted while sending (the app closed). It may or may not have been sent, so it was not retried "
                     "automatically; check your Sent folder or chat, then schedule it again if needed.")

    def __init__(self, path: Path):
        self.path, self.lock = Path(path), threading.Lock()
        self.recover_stale()

    def _load(self) -> list[dict]:
        return read_json_file(self.path, list) or []

    def recover_stale(self) -> int:
        """Startup recovery: an item still "sending" was in flight when the app died. We cannot know whether it went out,
        so it is marked "failed" with an explanation (never silently re-sent, which could deliver it twice)."""
        with self.lock:
            try:
                items = self._load()
                stale = [i for i in items if isinstance(i, dict) and i.get("status") == "sending"]
                for item in stale:
                    item["status"], item["error"] = "failed", self.STALE_MESSAGE
                if stale:
                    self._save(items)
                return len(stale)
            except OSError:
                return 0

    def _save(self, items):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp"); tmp.write_text(json.dumps(items, indent=1), encoding="utf-8"); os.replace(tmp, self.path)

    def add(self, to, subject, body, send_at: float, via: str = "smtp") -> dict:
        item = {"id": uuid.uuid4().hex, "to": to, "subject": subject, "body": body, "sendAt": float(send_at), "status": "scheduled", "error": "", "via": via}
        with self.lock:
            items = self._load(); items.append(item); self._save(items)
        return item

    def list(self) -> list[dict]:
        with self.lock:
            try:
                return self._load()
            except OSError:
                return []

    def cancel(self, item_id) -> bool:
        with self.lock:
            items = self._load(); hit = False
            for item in items:
                if item["id"] == item_id and item["status"] == "scheduled":
                    item["status"] = "cancelled"; hit = True
            self._save(items); return hit

    def due(self, now=None) -> list[dict]:
        now = time.time() if now is None else now
        with self.lock:
            try:
                items = self._load()
            except OSError:
                return []  # unreadable right now; try again on the next tick
            out = []
            for item in items:
                if item["status"] == "scheduled" and item["sendAt"] <= now:
                    item["status"] = "sending"; out.append(dict(item))
            if out:
                self._save(items)
            return out

    def mark(self, item_id, status, error=""):
        with self.lock:
            items = self._load()
            for item in items:
                if item["id"] == item_id:
                    item["status"], item["error"] = status, error
            self._save(items)


class ReminderEngine:
    """Persistent reminder engine with a single armed threading.Timer and atomic JSON writes."""

    def __init__(self, path: Path | str, notify=None, on_missed=None, time_fn=None):
        self.path = Path(path)
        self.notify = notify or (lambda msg: None)
        self.on_missed = on_missed or (lambda items: None)
        self.time_fn = time_fn or time.time
        self.lock = threading.RLock()
        self.active_timer: threading.Timer | None = None

    RETRY_SECONDS = 5.0

    def _load(self) -> list[dict]:
        """Saved reminders. Corrupt JSON is backed up to <name>.corrupt-<timestamp> (see read_json_file); a read error
        raises OSError so callers never save an empty list over reminders they merely failed to read."""
        return read_json_file(self.path, list) or []

    def _save(self, items: list[dict]):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(f".tmp.{os.getpid()}")
        tmp.write_text(json.dumps(items, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    def start(self) -> list[dict]:
        """Call on application startup: sweeps missed reminders and arms next timer."""
        with self.lock:
            now = self.time_fn()
            missed = []
            try:
                items = self._load()
                for it in items:
                    if it.get("status") == "pending" and it.get("due_at", 0) <= now:
                        it["status"] = "missed"
                        missed.append(it)
                if missed:
                    self._save(items)
            except OSError:
                missed = []
            self._rearm_locked(now)
        if missed:
            self.on_missed(missed)  # outside the lock: the callback may call back into the engine
        return missed

    def add(self, text: str, due_at: float) -> dict:
        now = self.time_fn()
        item = {
            "id": f"rem_{uuid.uuid4().hex[:10]}",
            "text": str(text).strip(),
            "due_at": float(due_at),
            "created_at": now,
            "status": "pending"
        }
        with self.lock:
            items = self._load()
            items.append(item)
            self._save(items)
            self._rearm_locked(now)
        return item

    def cancel(self, reminder_id: str) -> bool:
        with self.lock:
            items = self._load()
            hit = False
            for it in items:
                if it.get("id") == reminder_id and it.get("status") == "pending":
                    it["status"] = "cancelled"
                    hit = True
            if hit:
                self._save(items)
                self._rearm_locked(self.time_fn())
            return hit

    def list(self, status: str | None = None) -> list[dict]:
        with self.lock:
            try:
                items = self._load()
            except OSError:
                return []
            if status:
                return [it for it in items if it.get("status") == status]
            return items

    def _rearm_locked(self, now: float):
        if self.active_timer:
            try:
                self.active_timer.cancel()
            except Exception:
                pass
            self.active_timer = None

        try:
            items = self._load()
        except OSError:
            # Cannot read the file right now: try again shortly instead of losing track of every reminder.
            self.active_timer = threading.Timer(self.RETRY_SECONDS, self._on_timer_fire)
            self.active_timer.daemon = True
            self.active_timer.start()
            return
        # Past-due pending reminders are armed too (delay clamps to ~0) so they fire instead of being stranded.
        pending = [it for it in items if it.get("status") == "pending"]
        if not pending:
            return

        earliest = min(pending, key=lambda it: it.get("due_at", 0))
        delay = max(0.01, earliest.get("due_at", 0) - now)

        def _fire():
            self._on_timer_fire()

        self.active_timer = threading.Timer(delay, _fire)
        self.active_timer.daemon = True
        self.active_timer.start()

    def _on_timer_fire(self):
        with self.lock:
            now = self.time_fn()
            due = []
            try:
                items = self._load()
                for it in items:
                    if it.get("status") == "pending" and it.get("due_at", 0) <= now + 0.1:
                        it["status"] = "fired"
                        due.append(it)
                if due:
                    self._save(items)
            except OSError:
                due = []
            self._rearm_locked(now)
        for it in due:  # outside the lock: a slow or re-entrant notify must not block add/cancel/list or deadlock
            try:
                self.notify(f"Reminder: {it['text']}")
            except Exception:
                pass

    def stop(self):
        with self.lock:
            if self.active_timer:
                try:
                    self.active_timer.cancel()
                except Exception:
                    pass
                self.active_timer = None


# ---------------------------------------------------------------- time parsing

_WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def _clock_time(t: str):
    """('at 5 pm' | '5:30pm' | 'at 0:30' | 'tonight' ...) -> (hour, minute), None when no time is mentioned,
    or False when a time is written but invalid (hour/minute out of range)."""
    m = (re.search(r"\bat\s+(\d{1,2})(?!\d)(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?", t)
         or re.search(r"\b(\d{1,2})(?!\d)(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)", t))
    if m:
        hour, minute = int(m.group(1)), int(m.group(2) or 0)
        ampm = (m.group(3) or "").replace(".", "")
        if minute > 59 or (ampm and not 1 <= hour <= 12) or hour > 23:
            return False
        if ampm == "pm" and hour < 12: hour += 12
        if ampm == "am" and hour == 12: hour = 0
        if not ampm and 1 <= hour < 8: hour += 12  # "at 5" means 5 pm in conversation; "at 0:30" stays half past midnight
        return hour, minute
    if "tonight" in t:
        return 20, 0
    if "this evening" in t:
        return 18, 0
    return None


def parse_when(text: str, now: _dt.datetime | None = None) -> _dt.datetime | None:
    """'in 10 minutes', 'at 5 pm', 'tomorrow at 9', 'tonight', 'on friday at 10:30am', 'in 2 days at 5 pm'.

    None = no (usable) time given. It is also returned for an invalid clock time ("at 25:00", "5:99 pm") and for a
    time that explicitly says today/tonight but has already passed: never guess a different day or clamp the value."""
    now = now or _dt.datetime.now()
    t = (text or "").lower()
    m = re.search(r"\bin\s+(\d+|an?|one|half an)\s*(minute|min|hour|hr|day)s?\b", t)
    if m:
        n = {"a": 1, "an": 1, "one": 1, "half an": 0.5}.get(m.group(1)) or float(m.group(1))
        unit = {"minute": 60, "min": 60, "hour": 3600, "hr": 3600, "day": 86400}[m.group(2)]
        later = now + _dt.timedelta(seconds=n * unit)
        if m.group(2) == "day" and float(n).is_integer():
            clock = _clock_time(t[m.end():])  # "in 2 days at 5 pm" keeps the time of day
            if clock is False:
                return None
            if clock:
                return _dt.datetime.combine(later.date(), _dt.time(*clock))
        return later
    day = now.date(); explicit_day = False; today = bool(re.search(r"\b(today|tonight)\b", t))
    if "tomorrow" in t:
        day += _dt.timedelta(days=1); explicit_day = True
    else:
        for i, name in enumerate(_WEEKDAYS):
            if re.search(rf"\b(on\s+|next\s+)?{name}\b", t):
                delta = (i - now.weekday()) % 7 or 7
                day += _dt.timedelta(days=delta); explicit_day = True; break
    clock = _clock_time(t)
    if clock is False:
        return None
    if clock is None and "morning" in t and explicit_day:
        clock = (9, 0)
    if clock is None:
        return _dt.datetime.combine(day, _dt.time(9, 0)) if explicit_day else None
    when = _dt.datetime.combine(day, _dt.time(*clock))
    if when <= now and not explicit_day:
        if today:
            return None  # "today at 5 pm" / "tonight" already past: do not silently move it to tomorrow
        when += _dt.timedelta(days=1)
    return when


# ---------------------------------------------------------------- intent detection

_PLAY = re.compile(r"\b(?:i(?:'m| am)?\s+)?(?:feel(?:ing)?\s+like\s+playing|want\s+to\s+play|wanna\s+play|let'?s\s+play|play(?:ing)?|launch|open|start(?:\s+up)?|run|fire\s+up|boot\s+up)\s+(?:the\s+game\s+|the\s+app\s+|the\s+)?(?P<name>[a-z0-9][\w .:'&+\-]{0,60}?)(?=\s+(?:for\s+me|please|now|game|in\s+\w+\s+mode|with\b|and\b)|[.!?,]|$)", re.I)
_POWER = re.compile(r"\b(?P<mode>gaming|game|performance|high[- ]performance|ultimate|turbo|extreme|beast|balanced|normal|power[- ]?saver|battery[- ]?saver|saver|eco)\s+mode\b|\b(?:switch|set|turn|put)\b.*\b(?:power|performance)\s+(?:plan|mode)\b", re.I)
_REQUEST_PREFIX = r"^(?:(?:hey|ok|okay)\s+\w+[,!]?\s+)?(?:please\s+|can\s+you\s+|could\s+you\s+|would\s+you\s+|will\s+you\s+|i\s+(?:want|need|would\s+like)\s+(?:you\s+)?to\s+|help\s+me\s+|let'?s\s+|go\s+ahead\s+and\s+)?(?:please\s+)?"
_EMAIL = re.compile(_REQUEST_PREFIX + r"(?:(?:write|compose|draft|send|shoot|prepare)\b.*\b(?:e-?mail|mail)\b|(?:e-?mail|mail)\s+(?:to\s+)?\S+)", re.I)
_MUSIC = re.compile(_REQUEST_PREFIX + r"(?:play|put\s+on|start|open)\s+(?:some\s+|my\s+)?(?:music|songs?)(?:\s+(?:please|for\s+me|now))?[.!]?$|^(?:some\s+)?music(?:\s+please)?[.!]?$", re.I)
MUSIC_APPS = ["spotify", "apple music", "amazon music", "youtube music", "media player", "windows media player legacy", "vlc media player"]
_SCHEDULE = re.compile(r"\b(?:schedul(?:e|ed|ing)\b|send\s+(?:it|this|that|them|the\s+(?:e-?)?mail)\s+(?=at\b|on\b|tomorrow|tonight|in\s+(?:\d|an?\b|half)|next\b|this\s+(?:evening|afternoon|morning)|later\b))", re.I)
# Questions about how/what/why are conversation, not commands ("how do I write an email?").
_QUESTION = re.compile(r"^(?:how|what|why|when|where|who|which|is|are|was|were|does|do|did|should|explain|tell\s+me\s+(?:how|what|why|about))\b", re.I)
_VERB_AS_NOUN = re.compile(r"^(?:price|prices|pricing|date|dates|day|event|year|cost|costs|time|times|timeline|window|offer|offers|edition|sale|sales|of|up\s+(?:cost|costs|price)|specs?|details)\b", re.I)
_QUESTION_LEAD = re.compile(r"^\s*(?:search|look\s+up|find|compare|what|when|where|which|who|why|how|is|are|was|were|does|do|did|tell\s+me|explain|summari[sz]e|write|list|give\s+me)\b", re.I)
_CLAUSE_START = re.compile(r"(?:\b(?:and|then|also|please)|[,;:.!?])\s*$", re.I)
_NOT_APP = re.compile(r"^(?:a|an|the|some|with|music|song|video|it|this|that|again|game|games|over|around|chess with me|a game with me)$", re.I)


# Right before the verb in a request ("can you open", "I want to play", "and run", "now start").
_ASKING = re.compile(r"(?:\b(?:please|you|to|just|now|let'?s|let\s+me|and|then|also|so|ok|okay|hey|hi|yes|no|gonna|wanna)|[,;:.!?])\s*$", re.I)
_DESCRIBED = re.compile(r"\b(?:the|an?|its?|his|her|their|our|your|my|this|that|these|those|every|each|two|three|is|are|was|were|be|been|being|left|stays?|kept|with|has|have|had|when|while|if)\b", re.I)
_TIME_OR_PLACE = re.compile(r"^(?:for|at|until|till|when|while|during|in|on|by|all|every|each|from|to|as|if|with|without|between|after|before)\b", re.I)


def _asks_to_open(before: str, play) -> bool:
    """False when the verb describes something: "a refrigerator is left with its door open for an hour" opened a launch card for the app
    that looked most like "for an hour", and the question got no answer (2026-12-04)."""
    if re.search(r"[\w)][._-]$", before):
        return False  # "subprocess.run", "npm-start": part of a name. It opened a launch card for the app "do" (2026-12-04).
    if not before.strip() or re.match(r"(?:i(?:'m| am)?\s|feel|want|wanna|let)", play.group(0), re.I):
        return True
    if re.match(r"(?:how|what|why|when|where|who|which)\b", re.split(r"[:;.!?]\s+", before)[-1].strip(), re.I) and not _CLAUSE_START.search(before):
        return False  # "Look in the docs: what happens when you open a file twice?"
    if _TIME_OR_PLACE.match(play.group("name")):
        return False
    return bool(_ASKING.search(before)) or len(before.split()) <= 3 and not _DESCRIBED.search(before)


# Launch/mode verbs only: "write"/"get"/"set" are everyday chat and would add a model call to every turn.
_ACTION_VERB = re.compile(r"\b(?:open|launch|start|play|boot|fire\s+up|turn\s+(?:on|off)|switch\s+(?:to|on|off)|enable|activate|put\s+on)\b", re.I)


def action_candidate(text: str) -> bool:
    """Short imperative-looking requests the rules missed; worth one quick model check."""
    t = (text or "").strip()
    return bool(t) and len(t) <= 160 and not _QUESTION.match(t) and bool(_ACTION_VERB.search(t))


MODEL_INTENT_SCHEMA = {"type": "object", "properties": {
    "action": {"type": "string", "enum": ["open_app", "play_music", "gaming_mode", "normal_mode", "power_saver", "email", "none"]},
    "target": {"type": "string"}}, "required": ["action", "target"]}


def intent_from_model(choice: dict, text: str) -> dict | None:
    action = str((choice or {}).get("action") or "none"); target = str((choice or {}).get("target") or "").strip()[:80]
    if action == "open_app" and target:
        return {"kind": "launch", "query": target, "gaming": bool(re.search(r"\bplay|\bgame", text, re.I)), "request": text}
    if action == "play_music":
        return {"kind": "launch", "query": "music", "music": True, "gaming": False, "request": text}
    if action in {"gaming_mode", "normal_mode", "power_saver"}:
        return {"kind": "power", "mode": {"gaming_mode": "gaming", "normal_mode": "normal", "power_saver": "saver"}[action], "request": text}
    if action == "email":
        return {"kind": "email", "to": email_recipients(text), "topic": target, "sendAt": None, "request": text}
    return None


_WA = r"(?:whats\s?app|whatsapp|wa)"
_WA_SAY = r"(?:\s*[:,]\s*|\s+(?:saying|that\s+says|telling\s+(?:him|her|them)|to\s+say|and\s+say|and\s+tell\s+(?:him|her|them)|that)\s+)"
_WHATSAPP = [
    # "send a WhatsApp (message) to Mom saying I'll be late", "WhatsApp message to +91 98765 43210: on my way"
    re.compile(_REQUEST_PREFIX + r"(?:send|write|drop|shoot)?\s*(?:an?\s+)?" + _WA + r"\s+(?:message|msg|text)?\s*to\s+(?P<to>.+?)(?:" + _WA_SAY + r"(?P<text>.+))?[.!]?$", re.I),
    # "message Mom on WhatsApp saying …", "text John on WhatsApp that …", "send Mom a WhatsApp saying …"
    re.compile(_REQUEST_PREFIX + r"(?:send|message|text|ping|tell)\s+(?P<to>.+?)\s+(?:on|via|over|through|in)\s+" + _WA + _WA_SAY + r"?(?P<text>.+)$", re.I),
    re.compile(_REQUEST_PREFIX + r"send\s+(?P<to>.+?)\s+an?\s+" + _WA + r"(?:\s+(?:message|msg|text))?" + _WA_SAY + r"(?P<text>.+)$", re.I),
    # "WhatsApp Mom that I'll be late", "whatsapp Riya: see you at 6"
    re.compile(_REQUEST_PREFIX + _WA + r"\s+(?!message\b|msg\b|text\b|to\b)(?P<to>.+?)" + _WA_SAY + r"(?P<text>.+)$", re.I),
]


# "Open WhatsApp and send hi to Riya", "open WhatsApp, message Riya saying hi".
_WA_OPEN = re.compile(_REQUEST_PREFIX + r"open\s+" + _WA + r"\s*(?:,|and\s+then|and|then)\s+(?P<rest>.+)$", re.I)
_WA_SEND_TO = re.compile(r"(?:send|write|type)\s+(?P<text>.+?)\s+to\s+(?P<to>[^,]{1,40}?)[.!]?$", re.I)
_WA_TELL = re.compile(r"(?:message|text|tell|ping)\s+(?P<to>.+?)" + _WA_SAY + r"(?P<text>.+)$", re.I)
# Hindi and Marathi, in Devanagari as Whisper writes them; "व्हाट्सएप", "वॉट्सऐप", "व्हॉट्सअ‍ॅपवर" or "WhatsApp".
_DV_WA = r"(?:\S*ट्स\S*|whats\s?app\S*)"
_DV_WHATSAPP = [
    # "मम्मी को व्हाट्सएप पर मैसेज भेजो कि मैं लेट हो जाऊंगा", "राहुल को व्हाट्सएप करो कि मीटिंग पाँच बजे है"
    re.compile(r"^(?P<to>.{1,40}?)\s+को\s+" + _DV_WA + r"(?:\s+(?:पर|पे))?\s+(?:(?:मैसेज|मेसेज|संदेश|मेसेज़)\s+)?(?:भेजो|भेज\s+दो|भेजिए|भेजना|करो|कर\s+दो|कीजिए)\s*(?:कि|की|के)?\s*[:,]?\s*(?P<text>.+)$", re.I),
    # "व्हाट्सएप पर मम्मी को मैसेज भेजो कि …"
    re.compile(r"^" + _DV_WA + r"(?:\s+(?:पर|पे))?\s+(?P<to>.{1,40}?)\s+को\s+(?:(?:मैसेज|मेसेज|संदेश)\s+)?(?:भेजो|भेज\s+दो|भेजिए|करो|कर\s+दो)\s*(?:कि|की)?\s*[:,]?\s*(?P<text>.+)$", re.I),
    # Marathi: "आईला व्हॉट्सअ‍ॅपवर मेसेज पाठव की मी उशिरा येईन", "राहुलला व्हॉट्सअ‍ॅप वर सांग की …"
    re.compile(r"^(?P<to>.{1,40}?)ला\s+" + _DV_WA + r"(?:\s+वर)?\s+(?:(?:मेसेज|मेसेज़|संदेश|मॅसेज)\s+)?(?:पाठव|पाठवा|पाठवून\s+दे|सांग|सांगा|कर|करा)\s*(?:की|कि)?\s*[:,]?\s*(?P<text>.+)$", re.I),
]


def _devanagari_whatsapp(t: str) -> dict | None:
    for rx in _DV_WHATSAPP:
        m = rx.match(t.strip())
        if m and m.group("text").strip(" ।.,"):
            to = m.group("to").strip(" ,")
            to = re.sub(r"^(?:मेरी|मेरे|मेरा|माझ्या|माझी|माझा)\s+", "", to)
            return {"kind": "whatsapp", "to": to, "text": m.group("text").strip()[:1000], "sendAt": None, "request": t}
    return None


def detect_whatsapp(t: str) -> dict | None:
    if re.search("[\u0900-\u097F]", t):
        found = _devanagari_whatsapp(t)
        if found:
            return found
    opened = _WA_OPEN.match(t)
    if opened:
        rest = opened.group("rest").strip()
        for rx in (_WA_SEND_TO, _WA_TELL):
            m = rx.match(rest)
            if m and m.group("text").strip() and len(m.group("to").split()) <= 4:
                to = re.sub(r"^(?:my\s+)", "", m.group("to").strip(" ,:'\"")).strip()
                return {"kind": "whatsapp", "to": to, "text": m.group("text").strip().strip("\"'“”")[:1000], "sendAt": None, "request": t}
        found = detect_whatsapp(rest)
        if found:
            return dict(found, request=t)
    for rx in _WHATSAPP:
        m = rx.match(t)
        if not m:
            continue
        to = re.sub(r"^(?:my\s+)", "", m.group("to").strip(" ,:'\"")).strip()
        body = (m.group("text") or "").strip().strip("\"'“”")
        if not to or (not body and rx is not _WHATSAPP[0]) or len(to) > 40 or len(to.split()) > 4 and not phone_digits(to):
            continue
        # A send time needs scheduling words ("…, send it at 5 pm", "schedule it for tomorrow 9 am");
        # times inside the message itself ("see you at 6") stay in the message.
        when = None
        sched = re.search(r"[,.\s]+(?:and\s+)?(?:send|schedule)\s+(?:it|this|that)\s+(?:for\s+)?(?P<when>.+)$", body, re.I)
        if sched:
            when = parse_when(sched.group("when"))
            if when:
                body = body[:sched.start()].strip()
        return {"kind": "whatsapp", "to": to, "text": body[:1000], "sendAt": when.timestamp() if when else None, "request": t}
    return None


def detect(text: str) -> dict | None:
    """Deterministic intent detection for direct user requests. Returns None for plain chat."""
    t = (text or "").strip()
    if not t or len(t) > 600 or _QUESTION.match(t):
        return None
    if re.search(r"\b" + _WA + r"\b", t, re.I) or ("\u091f\u094d\u0938" in t and re.search("[\u0900-\u097F]", t)):
        wa = detect_whatsapp(t)
        if wa:
            return wa
    if _EMAIL.search(t):
        # A send time comes only from explicit scheduling words; times inside the email's
        # content ("move tomorrow's meeting to 3 pm") are not a send time.
        sched = _SCHEDULE.search(t)
        when = parse_when(t[sched.start():]) if sched else None
        if not when:
            # "mail x@y.com 'Hello' at 6:50am": a clock time outside the quoted message is the send time.
            unquoted = re.sub(r"[\"“][^\"”]*[\"”]", " ", t)
            clock = re.search(r"\b(?:at|by)\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)\b(?:\s+(?:today|tomorrow))?", unquoted, re.I)
            when = parse_when(clock.group(0)) if clock else None
        # "Write a polite email to my landlord about …" with no address and nothing to send or schedule
        # is a writing request: the chat writes it (copyable, editable), like an online assistant.
        # Sending stays a task: an address, "send/shoot/mail …", or a send time.
        if not when and not email_recipients(t) and not re.search(r"\b(?:send|shoot|deliver|schedule|compose)\b", t, re.I) \
                and not re.match(_REQUEST_PREFIX + r"(?:e-?mail|mail)\b", t, re.I):
            return None
        about = re.search(r"\b(?:about|regarding|saying|that says|telling (?:him|her|them))\s+(.+?)(?:\s+(?:at|on|tomorrow|tonight|in\s+\d)\b|[.?!]?$)", t, re.I)
        topic = re.sub(r"\s+and\s+(?:send|schedule|mail|email|deliver)\b.*$", "", about.group(1), flags=re.I) if about else ""
        return {"kind": "email", "to": email_recipients(t), "topic": topic, "sendAt": when.timestamp() if when else None, "request": t}
    if _MUSIC.search(t):
        return {"kind": "launch", "query": "music", "music": True, "gaming": False, "request": t}
    power = _POWER.search(t)
    play = _PLAY.search(t)
    # "launch price", "start date", "run time": the verb is a noun inside a question, not a command.
    if play and (_VERB_AS_NOUN.match(play.group("name"))
                 or (play.start() > 0 and _QUESTION_LEAD.match(t) and not _CLAUSE_START.search(t[:play.start()]))
                 or not _asks_to_open(t[:play.start()], play)):
        play = None
    if play:
        name = play.group("name").strip(" .'")
        # "open GTA 5 from Epic Games" — the store/launcher is where it lives, not part of the name.
        name = re.sub(r"\s+(?:from|on|in|via|using|through|with)\s+(?:the\s+)?(?:epic(?:\s+games)?|steam|rockstar(?:\s+games)?|xbox|ubisoft|ea|battle\.?net|gog|my\s+(?:pc|computer|laptop)|this\s+(?:pc|computer|laptop)|the\s+launcher|launcher)\b.*$", "", name, flags=re.I)
        name = re.sub(r"\s+(?:game|app|application)$", "", name, flags=re.I)
        if name and not _NOT_APP.match(name) and not re.match(r"^(?:mode|gaming mode|performance mode)$", name, re.I):
            gaming = bool(power and power.group("mode") and power.group("mode").lower() not in {"balanced", "normal", "saver", "power saver", "power-saver", "battery saver", "eco"}) or bool(re.search(r"\bplay(?:ing)?\b|feel(?:ing)? like playing|\bgame\b", t, re.I))
            return {"kind": "launch", "query": name, "gaming": gaming, "request": t}
    if power:
        word = (power.group("mode") or "").lower()
        mode = "saver" if re.search(r"saver|eco|battery", word) else "normal" if word in {"balanced", "normal"} else "gaming"
        return {"kind": "power", "mode": mode, "request": t}
    return None


def extract_youtube_video_id(html: str) -> str | None:
    if not html:
        return None
    m = re.search(r'"videoRenderer":\s*\{"videoId":\s*"([a-zA-Z0-9_-]{11})"', html)
    if m:
        return m.group(1)
    m = re.search(r'"compactVideoRenderer":\s*\{"videoId":\s*"([a-zA-Z0-9_-]{11})"', html)
    if m:
        return m.group(1)
    matches = re.findall(r'/watch\?v=([a-zA-Z0-9_-]{11})', html)
    for vid in matches:
        return vid
    matches = re.findall(r'"videoId":\s*"([a-zA-Z0-9_-]{11})"', html)
    for vid in matches:
        return vid
    return None


def _json_text(raw: str) -> str:
    import json
    try:
        return json.loads('"' + raw + '"')
    except Exception:
        return raw


def youtube_top_result(html: str) -> dict | None:
    """The first search result as {"id", "title", "channel"}; YouTube serves two layouts (videoRenderer, lockupViewModel)."""
    if not html:
        return None
    pattern = re.compile(r'"videoRenderer":\{"videoId":"([\w-]{11})"|"lockupViewModel":\{"contentImage"')
    for m in pattern.finditer(html):
        seg = html[m.start():m.start() + 20000]
        if m.group(1):
            vid = m.group(1)
            title = re.search(r'"title":\{"runs":\[\{"text":"((?:[^"\\]|\\.)*)"', seg)
            channel = re.search(r'"(?:longBylineText|ownerText)":\{"runs":\[\{"text":"((?:[^"\\]|\\.)*)"', seg)
        else:
            found = re.search(r'/vi/([\w-]{11})/', seg) or re.search(r'"videoId":"([\w-]{11})"', seg)
            if not found:
                continue
            vid = found.group(1)
            title = re.search(r'"lockupMetadataViewModel":\{"title":\{"content":"((?:[^"\\]|\\.)*)"', seg)
            channel = re.search(r'"metadataParts":\[\{"text":\{"content":"((?:[^"\\]|\\.)*)"', seg)
        name = _json_text(channel.group(1)).strip() if channel else ""
        return {"id": vid, "title": _json_text(title.group(1)).strip() if title else "",
                "channel": name if len(name) <= 40 else ""}  # a long "channel" is the description line
    vid = extract_youtube_video_id(html)
    return {"id": vid, "title": "", "channel": ""} if vid else None


_TITLE_NOISE = re.compile(r"\b(?:official|music|lyrics?|lyrical|video|audio|full\s+song|full\s+video|hd|4k|visuali[sz]er|"
                          r"latest|new|punjabi|hindi|songs?|20\d\d|mv)\b", re.I)


def spoken_song_title(title: str, channel: str = "", query: str = "") -> str:
    """'Jason Derulo - Wiggle feat. Snoop Dogg [Official Music Video]' -> 'Wiggle by Jason Derulo'."""
    t = re.sub(r"[\[(【{][^\])】}]*[\])】}]", " ", title or "")
    t = re.split(r"\s*[|｜•]\s*", t)[0]
    t = re.sub(r"\s+(?:feat\.?|ft\.?|featuring)\s+.*$", "", t, flags=re.I)
    t = re.sub(r"\s+", " ", t).strip(" -–—:,")
    if not t:
        return (query or "").strip()
    if t.isupper():
        t = t.title()
    song, artist = t, ""
    parts = re.split(r"\s+[-–—:]\s+|:\s+", t, maxsplit=1)
    if len(parts) == 2 and parts[0] and parts[1]:
        artists = {a.casefold() for a in ARTIST_ALIASES.values()} | ({channel.casefold()} if channel else set())
        words = lambda text: set(re.findall(r"\w+", text.casefold()))
        heard = words(query)
        if parts[1].casefold() in artists:
            song, artist = parts[0], parts[1]            # "Tum Hi Ho - Arijit Singh"
        elif (parts[0].casefold() not in artists and len(words(parts[0]) & heard) > len(words(parts[1]) & heard)
              and not words(parts[0]) <= words(query.casefold().split(" by ", 1)[1] if " by " in query.casefold() else "")):
            song = parts[0]                              # "Kesariya - Brahmastra": song, then the film
        else:
            artist, song = parts[0], parts[1]            # "Jason Derulo - Wiggle"
    else:
        known = sorted(set(ARTIST_ALIASES.values()) | ({channel} if channel else set()), key=len, reverse=True)
        for name in known:
            if name and re.search(r"(?:^|\s)" + re.escape(name) + r"(?:$|\s)", t, re.I) and t.casefold() != name.casefold():
                artist = name
                song = re.sub(r"\s+", " ", re.sub(re.escape(name), " ", t, flags=re.I)).strip(" -–—:,")
                break
    song = re.sub(r"\s+", " ", _TITLE_NOISE.sub(" ", song)).strip(" -–—:,") or song
    words = song.split()
    if len(words) > 8:
        song = " ".join(words[:8])
    return f"{song} by {artist}" if artist and artist.casefold() not in song.casefold() else song


def resolve_youtube(query: str, timeout: float = 3.0, html_fetcher=None) -> dict | None:
    """Search YouTube once: the top result's id, title and channel. YouTube's own search also fixes
    misheard spellings ("vigal by jason derulo" -> "Jason Derulo - Wiggle")."""
    html = _youtube_search_html(query, timeout, html_fetcher)
    return youtube_top_result(html) if html else None


def resolve_youtube_video(query: str, timeout: float = 3.0, html_fetcher=None) -> str | None:
    found = resolve_youtube(query, timeout=timeout, html_fetcher=html_fetcher)
    return found["id"] if found else None


def _youtube_search_html(query: str, timeout: float = 3.0, html_fetcher=None) -> str | None:
    from urllib.parse import quote_plus
    q = (query or "").strip()
    if not q:
        return None
    url = f"https://www.youtube.com/results?search_query={quote_plus(q)}"
    try:
        if html_fetcher is not None:
            html = html_fetcher(url)
        else:
            import urllib.request
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"}
            )
            from netwatch.ledger import purpose
            with purpose('YouTube search'), urllib.request.urlopen(req, timeout=timeout) as resp:
                deadline = time.monotonic() + timeout
                data = bytearray()
                while len(data) < 2_000_000 and time.monotonic() < deadline:
                    part = resp.read1(min(65536, 2_000_000 - len(data)))
                    if not part:
                        break
                    data.extend(part)
                html = data.decode("utf-8", errors="replace")
        return html
    except Exception:
        return None


def find_local_music(query: str, music_dir: Path | None = None) -> Path | None:
    if music_dir is None:
        home = Path(os.environ.get("USERPROFILE", str(Path.home())))
        music_dir = home / "Music"
    if not music_dir or not music_dir.is_dir():
        return None
    q = (query or "").lower().strip()
    if not q:
        return None
    audio_exts = {".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".wma"}
    try:
        for p in music_dir.rglob("*"):
            if p.is_file() and p.suffix.lower() in audio_exts:
                if q in p.stem.lower():
                    return p
    except Exception:
        pass
    return None


ARTIST_ALIASES = {
    "weekend": "The Weeknd",
    "the weekend": "The Weeknd",
    "weeknd": "The Weeknd",
    "the weeknd": "The Weeknd",
    "taylor": "Taylor Swift",
    "taylor swift": "Taylor Swift",
    "ariana": "Ariana Grande",
    "ariana grande": "Ariana Grande",
    "billie": "Billie Eilish",
    "billie eilish": "Billie Eilish",
    "ed sheeran": "Ed Sheeran",
    "sheeran": "Ed Sheeran",
    "coldplay": "Coldplay",
    "post malone": "Post Malone",
    "dua lipa": "Dua Lipa",
    "kendrick": "Kendrick Lamar",
    "kendrick lamar": "Kendrick Lamar",
    "drake": "Drake",
    "eminem": "Eminem",
    "bts": "BTS",
    "arijit": "Arijit Singh",
    "arijit singh": "Arijit Singh",
    "karan aujla": "Karan Aujla",
    "ap dhillon": "AP Dhillon",
    "badshah": "Badshah",
    "honey singh": "Yo Yo Honey Singh",
    "yo yo honey singh": "Yo Yo Honey Singh",
    "guru randhawa": "Guru Randhawa",
    "neha kakkar": "Neha Kakkar",
    "atif aslam": "Atif Aslam",
    "jubin nautiyal": "Jubin Nautiyal",
    "sid sriram": "Sid Sriram",
    "anirudh": "Anirudh Ravichander",
    "ar rahman": "A. R. Rahman",
    "a r rahman": "A. R. Rahman",
    "shubh": "Shubh",
    "sonu nigam": "Sonu Nigam",
    "lata mangeshkar": "Lata Mangeshkar",
    "kishore kumar": "Kishore Kumar",
    "diljit": "Diljit Dosanjh",
    "diljit dosanjh": "Diljit Dosanjh",
    "sidhu": "Sidhu Moose Wala",
    "sidhu moose wala": "Sidhu Moose Wala",
    "shreya": "Shreya Ghoshal",
    "shreya ghoshal": "Shreya Ghoshal",
    "badshah": "Badshah",
    "honey singh": "Yo Yo Honey Singh",
}


def normalize_music_query(query: str) -> str:
    q = (query or "").strip()
    if not q:
        return ""
    q = re.sub(r"^(?:play|search\s+(?:for|on\s+youtube\s+for)?)\s+", "", q, flags=re.I).strip()
    q = re.sub(r"\s+(?:on|in)\s+(?:youtube|yt)$", "", q, flags=re.I).strip()
    q = re.sub(r"^(?:some|me|a\s+few|few)\s+", "", q, flags=re.I).strip()

    for alias, canon in sorted(ARTIST_ALIASES.items(), key=lambda x: len(x[0]), reverse=True):
        pattern = r"^(?:the\s+)?" + re.escape(alias) + r"(?:['’]s)?\b\s*(.*)$"
        m = re.match(pattern, q, re.I)
        if m:
            rest = m.group(1).strip()
            # "Diljit Dasanjh songs": a short alias matched; drop the misheard surname that follows it.
            canon_words, alias_words, rest_words = canon.split(), alias.split(), rest.split()
            if rest_words and len(canon_words) > len(alias_words):
                import difflib
                surname = re.sub(r"[^a-z]", "", canon_words[-1].lower())
                heard = re.sub(r"[^a-z]", "", re.sub(r"['’]s$", "", rest_words[0]).lower())
                if heard and difflib.SequenceMatcher(None, heard, surname).ratio() >= 0.6:
                    rest = " ".join(rest_words[1:])
            return f"{canon} {rest}".strip() if rest else canon

    # A misheard artist ("Karanajla's most popular song"): the leading words, squashed, close to a known artist.
    import difflib
    words = re.sub(r"['’]s\b", "", q).split()
    for size in (3, 2, 1):
        if len(words) < size:
            continue
        head = re.sub(r"[^a-z]", "", "".join(words[:size]).lower())
        if len(head) < 6:
            continue
        for alias, canon in ARTIST_ALIASES.items():
            if len(alias.replace(" ", "")) >= 6 and difflib.SequenceMatcher(None, head, alias.replace(" ", "")).ratio() >= 0.84:
                rest = " ".join(words[size:]).strip()
                return f"{canon} {rest}".strip() if rest else canon

    q_clean = re.sub(r"['’]s\b", "", q)
    return q_clean


def play_music_action(query: str, source: str = "youtube", starter=None, intelligence_mode: str = "hybrid",
                      html_fetcher=None, music_dir: Path | None = None, announce=None) -> dict:
    """announce(text), when given, is called with what will play before it starts (the voice reply comes
    first, like a smart speaker: "Playing Wiggle by Jason Derulo on YouTube."), and returns once it was said."""
    from urllib.parse import quote_plus
    starter = starter or getattr(os, "startfile", None)
    if not starter:
        raise RuntimeError("Opening items is only supported on Windows.")
    q = normalize_music_query(query)

    # 1. Check local music first if requested or if offline
    if source == "local" or intelligence_mode == "offline":
        local_track = find_local_music(q, music_dir=music_dir)
        if local_track:
            starter(str(local_track))
            return {"ok": True, "message": f"Playing local track: {local_track.name}", "url": str(local_track), "video_id": None}
        if intelligence_mode == "offline":
            search_url = f"https://www.youtube.com/results?search_query={quote_plus(q)}" if q else "https://www.youtube.com"
            starter(search_url)
            return {"ok": True, "message": f"Offline mode active; opened YouTube search for '{q}' in browser.", "url": search_url, "video_id": None}

    # 2. Online YouTube resolution (intelligence_mode != 'offline')
    if not q:
        starter("https://www.youtube.com")
        return {"ok": True, "message": "Opening YouTube.", "url": "https://www.youtube.com", "video_id": None}

    found = resolve_youtube(q, timeout=3.0, html_fetcher=html_fetcher)
    if found and found.get("id"):
        vid = found["id"]
        direct_url = f"https://www.youtube.com/watch?v={vid}"
        name = spoken_song_title(found.get("title", ""), found.get("channel", ""), q)
        message = f"Playing {name} on YouTube."
        if announce:
            try:
                announce(message)
            except Exception:
                pass
        starter(direct_url)
        return {"ok": True, "message": message, "url": direct_url, "video_id": vid, "title": found.get("title", ""),
                "announced": bool(announce)}
    search_url = f"https://www.youtube.com/results?search_query={quote_plus(q)}"
    starter(search_url)
    return {"ok": True, "message": f"I couldn't read YouTube's results, so I opened the search for {q}.",
            "url": search_url, "video_id": None}


