import asyncio
import inspect
import json
import os
import random
import time
import urllib.parse
import uuid
from playwright.async_api import async_playwright

# Termux:X11 display auto-set
os.environ.setdefault("DISPLAY", ":0")

# ==========================================
# 🛡️ DUAL STEALTH API SUPPORT (v1 & v2)
# ==========================================
try:
    from playwright_stealth import Stealth as _StealthClass
    _STEALTH_MODE = "v2"
except ImportError:
    try:
        from playwright_stealth import stealth_async as _StealthFunc
        _STEALTH_MODE = "v1"
    except ImportError:
        _StealthClass = None
        _StealthFunc = None
        _STEALTH_MODE = None


async def _apply_stealth_page(page, tag=""):
    """Fallback page-level stealth (mainly v1 ke liye)."""
    if _STEALTH_MODE == "v2":
        try:
            s = _StealthClass()
            if hasattr(s, "apply_stealth_async"):
                await s.apply_stealth_async(page)
            elif hasattr(s, "apply_stealth"):
                res = s.apply_stealth(page)
                if inspect.isawaitable(res):
                    await res
        except Exception as e:
            print(f"{tag} ⚠️ Stealth v2 page failed: {type(e).__name__}: {e}")
    elif _STEALTH_MODE == "v1":
        try:
            await _StealthFunc(page)
        except Exception as e:
            print(f"{tag} ⚠️ Stealth v1 failed: {e}")


async def _apply_stealth_context(context, fp, tag=""):
    """Context-level stealth: main page + har popup/new tab par auto apply hoga."""
    if _STEALTH_MODE != "v2" or _StealthClass is None:
        return False
    try:
        sig = inspect.signature(_StealthClass.__init__)
        params = sig.parameters
        kwargs = {}
        if "init_scripts_only" in params:
            kwargs["init_scripts_only"] = True
        if "navigator_platform_override" in params:
            kwargs["navigator_platform_override"] = fp["platform"]
        if "navigator_languages_override" in params:
            kwargs["navigator_languages_override"] = tuple(fp["lang_list"])
        if "navigator_user_agent" in params:
            kwargs["navigator_user_agent"] = False
        if "webgl_vendor" in params:
            kwargs["webgl_vendor"] = False

        s = _StealthClass(**kwargs)
        if hasattr(s, "apply_stealth_async"):
            await s.apply_stealth_async(context)
            return True
        if hasattr(s, "apply_stealth"):
            res = s.apply_stealth(context)
            if inspect.isawaitable(res):
                await res
            return True
    except Exception as e:
        print(f"{tag} ⚠️ Context stealth v2 failed, using page fallback: {type(e).__name__}: {e}")
    return False


# ==========================================
# ⚙️ SETTINGS (Termux X11 / Docker)
# ==========================================
TARGET_DOMAIN = "smartynews24.blogspot.com"
MAX_TABS = 9                 # Termux 6GB RAM / 2Gi Docker ke liye 2 safe hai
HEADLESS = False             # Docker/Cloud ke liye True, Termux:X11 ke liye False
SINGLE_PROCESS = False       # Signal 9 crash aaye to True karein aur MAX_TABS = 1
EXECUTABLE_PATH = None       # System chromium path dena ho to yahan set karein
MIN_DURATION = 30            # Minimum visit duration (seconds)
MAX_DURATION = 60            # Maximum visit duration (seconds)
INTERNAL_CLICK_CHANCE = 0.55 # ~55% visits me internal post click (low bounce rate)

MEDIA_EXTENSIONS = (
    ".mp4", ".webm", ".ogg", ".ogv", ".mov", ".avi", ".mkv", ".m4v",
    ".m3u8", ".mpd", ".ts", ".mp3", ".wav", ".aac", ".m4a", ".flac", ".opus",
)

STORAGE_DIR = "./user_states"
os.makedirs(STORAGE_DIR, exist_ok=True)
ACTIVE_USERS = set()


def _validate_state_file(path):
    """Corrupt ya empty state file safely delete karega."""
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("not dict")
        if "cookies" not in data and "origins" not in data:
            raise ValueError("missing keys")
        return path
    except (json.JSONDecodeError, ValueError, OSError):
        try:
            os.remove(path)
            print(f"🧹 Removed corrupt state: {os.path.basename(path)}")
        except OSError:
            pass
        return None


async def _block_media_only(route):
    """Sirf video aur audio block karega; images, CSS aur fonts normal chalenge."""
    req = route.request
    if req.resource_type == "media":
        await route.abort()
        return
    path = urllib.parse.urlparse(req.url).path.lower()
    if path.endswith(MEDIA_EXTENSIONS):
        await route.abort()
        return
    await route.continue_()


# ==========================================
# 🌐 PROXIES
# ==========================================
RESIDENTIAL_PROXIES = {
    "au": "http://7tlmuevtum-pool-res-country-AU-mode-query:t8tlMH2Dc552sytz@185.100.232.75:9999",
    "it": "http://7tlmuevtum-pool-res-country-IT-mode-query-os-windows:t8tlMH2Dc552sytz@2.59.171.104:9999",
    "ca": "http://7tlmuevtum-pool-res-country-CA-mode-query-os-windows:t8tlMH2Dc552sytz@185.132.133.7:9999",
    "fr": "http://7tlmuevtum-pool-res-country-FR-mode-query:t8tlMH2Dc552sytz@89.38.99.96:9999",
    "ma": "http://7tlmuevtum-pool-res-country-MA-mode-query:t8tlMH2Dc552sytz@89.38.99.96:9999",
    "nl": "http://7tlmuevtum-pool-res-country-NL-mode-query:t8tlMH2Dc552sytz@185.100.232.75:9999",
}

MOBILE_PROXIES = {
    "us": "http://7tlmuevtum-pool-mobile-country-US-mode-query:t8tlMH2Dc552sytz@175.110.115.153:9999",
    "ma": "http://7tlmuevtum-pool-mobile-country-MA-mode-query:t8tlMH2Dc552sytz@93.190.138.149:9999",
    "it": "http://7tlmuevtum-pool-mobile-country-IT-mode-query:t8tlMH2Dc552sytz@89.38.99.96:9999",
    "nl": "http://7tlmuevtum-pool-mobile-country-NL-mode-query:t8tlMH2Dc552sytz@89.39.105.78:9999",
    "de": "http://7tlmuevtum-pool-mobile-country-DE-mode-query:t8tlMH2Dc552sytz@175.110.115.169:9999",
    "ru": "http://7tlmuevtum-pool-mobile-country-RU-mode-query:t8tlMH2Dc552sytz@190.2.155.93:9999",
    "au": "http://7tlmuevtum-pool-mobile-country-AU-mode-query:t8tlMH2Dc552sytz@185.100.232.75:9999",
    "jp": "http://7tlmuevtum-pool-mobile-country-JP-mode-query:t8tlMH2Dc552sytz@93.190.141.57:9999",
    "ch": "http://7tlmuevtum-pool-mobile-country-CH-mode-query:t8tlMH2Dc552sytz@62.112.8.229:9999",
    "za": "http://7tlmuevtum-pool-mobile-country-ZA-mode-query:t8tlMH2Dc552sytz@212.8.249.134:9999",
    "cl": "http://7tlmuevtum-pool-mobile-country-CL-mode-query:t8tlMH2Dc552sytz@190.2.137.56:9999",
}

# ==========================================
# 🔗 REFERRAL (Origin-only + Natural Ratio)
# ==========================================
REFERRAL_SOURCES = [
    ("Google",    30, "https://www.google.com/",    "https://www.google.com/"),
    ("Facebook",  25, "https://lm.facebook.com/",   "https://l.facebook.com/"),
    ("Direct",    20, None,                         None),
    ("Instagram", 10, "https://l.instagram.com/",   "https://l.instagram.com/"),
    ("YouTube",    7, "https://m.youtube.com/",     "https://www.youtube.com/"),
    ("Twitter/X",  5, "https://t.co/",              "https://t.co/"),
    ("Pinterest",  3, "https://www.pinterest.com/", "https://www.pinterest.com/"),
]

# ==========================================
# 🌍 GEO DATA (Apna 190-country GEO_DATA yahan paste kar sakte hain)
# ==========================================
GEO_DATA = {
    "ad": {"tz": "Europe/Andorra", "lang": ["ca-AD", "ca", "en"], "geo": {"latitude": 42.5063, "longitude": 1.5218}},
    "ae": {"tz": "Asia/Dubai", "lang": ["ar-AE", "ar", "en"], "geo": {"latitude": 25.2048, "longitude": 55.2708}},
    "af": {"tz": "Asia/Kabul", "lang": ["ps-AF", "fa-AF", "en"], "geo": {"latitude": 34.5553, "longitude": 69.2075}},
    "ag": {"tz": "America/Antigua", "lang": ["en-AG", "en"], "geo": {"latitude": 17.1274, "longitude": -61.8468}},
    "al": {"tz": "Europe/Tirane", "lang": ["sq-AL", "sq", "en"], "geo": {"latitude": 41.3275, "longitude": 19.8187}},
    "am": {"tz": "Asia/Yerevan", "lang": ["hy-AM", "hy", "en"], "geo": {"latitude": 40.1792, "longitude": 44.4991}},
    "ao": {"tz": "Africa/Luanda", "lang": ["pt-AO", "pt", "en"], "geo": {"latitude": -8.8390, "longitude": 13.2894}},
    "ar": {"tz": "America/Argentina/Buenos_Aires", "lang": ["es-AR", "es", "en"], "geo": {"latitude": -34.6037, "longitude": -58.3816}},
    "at": {"tz": "Europe/Vienna", "lang": ["de-AT", "de", "en"], "geo": {"latitude": 48.2082, "longitude": 16.3738}},
    "au": {"tz": "Australia/Sydney", "lang": ["en-AU", "en"], "geo": {"latitude": -33.8688, "longitude": 151.2093}},
    "az": {"tz": "Asia/Baku", "lang": ["az-AZ", "az", "en"], "geo": {"latitude": 40.4093, "longitude": 49.8671}},
    "ba": {"tz": "Europe/Sarajevo", "lang": ["bs-BA", "bs", "en"], "geo": {"latitude": 43.8563, "longitude": 18.4131}},
    "bb": {"tz": "America/Barbados", "lang": ["en-BB", "en"], "geo": {"latitude": 13.1132, "longitude": -59.5988}},
    "bd": {"tz": "Asia/Dhaka", "lang": ["bn-BD", "bn", "en"], "geo": {"latitude": 23.8103, "longitude": 90.4125}},
    "be": {"tz": "Europe/Brussels", "lang": ["nl-BE", "fr-BE", "en"], "geo": {"latitude": 50.8503, "longitude": 4.3517}},
    "bf": {"tz": "Africa/Ouagadougou", "lang": ["fr-BF", "fr", "en"], "geo": {"latitude": 12.3714, "longitude": -1.5197}},
    "bg": {"tz": "Europe/Sofia", "lang": ["bg-BG", "bg", "en"], "geo": {"latitude": 42.6977, "longitude": 23.3219}},
    "bh": {"tz": "Asia/Bahrain", "lang": ["ar-BH", "ar", "en"], "geo": {"latitude": 26.2285, "longitude": 50.5860}},
    "bi": {"tz": "Africa/Bujumbura", "lang": ["fr-BI", "rn-BI", "en"], "geo": {"latitude": -3.3614, "longitude": 29.3599}},
    "bj": {"tz": "Africa/Porto-Novo", "lang": ["fr-BJ", "fr", "en"], "geo": {"latitude": 6.4969, "longitude": 2.6289}},
    "bn": {"tz": "Asia/Brunei", "lang": ["ms-BN", "ms", "en"], "geo": {"latitude": 4.9031, "longitude": 114.9398}},
    "bo": {"tz": "America/La_Paz", "lang": ["es-BO", "es", "en"], "geo": {"latitude": -16.4897, "longitude": -68.1193}},
    "br": {"tz": "America/Sao_Paulo", "lang": ["pt-BR", "pt", "en"], "geo": {"latitude": -23.5505, "longitude": -46.6333}},
    "bs": {"tz": "America/Nassau", "lang": ["en-BS", "en"], "geo": {"latitude": 25.0443, "longitude": -77.3504}},
    "bt": {"tz": "Asia/Thimphu", "lang": ["dz-BT", "en"], "geo": {"latitude": 27.4728, "longitude": 89.6390}},
    "bw": {"tz": "Africa/Gaborone", "lang": ["en-BW", "tn-BW", "en"], "geo": {"latitude": -24.6282, "longitude": 25.9231}},
    "by": {"tz": "Europe/Minsk", "lang": ["be-BY", "ru-BY", "en"], "geo": {"latitude": 53.9006, "longitude": 27.5590}},
    "bz": {"tz": "America/Belize", "lang": ["en-BZ", "en"], "geo": {"latitude": 17.5046, "longitude": -88.1962}},
    "ca": {"tz": "America/Toronto", "lang": ["en-CA", "en"], "geo": {"latitude": 43.6532, "longitude": -79.3832}},
    "cd": {"tz": "Africa/Kinshasa", "lang": ["fr-CD", "fr", "en"], "geo": {"latitude": -4.4419, "longitude": 15.2663}},
    "cf": {"tz": "Africa/Bangui", "lang": ["fr-CF", "fr", "en"], "geo": {"latitude": 4.3947, "longitude": 18.5582}},
    "cg": {"tz": "Africa/Brazzaville", "lang": ["fr-CG", "fr", "en"], "geo": {"latitude": -4.2634, "longitude": 15.2429}},
    "ch": {"tz": "Europe/Zurich", "lang": ["de-CH", "fr-CH", "en"], "geo": {"latitude": 47.3769, "longitude": 8.5417}},
    "ci": {"tz": "Africa/Abidjan", "lang": ["fr-CI", "fr", "en"], "geo": {"latitude": 5.3600, "longitude": -4.0083}},
    "cl": {"tz": "America/Santiago", "lang": ["es-CL", "es", "en"], "geo": {"latitude": -33.4489, "longitude": -70.6693}},
    "cm": {"tz": "Africa/Douala", "lang": ["fr-CM", "en-CM", "en"], "geo": {"latitude": 4.0511, "longitude": 9.7679}},
    "cn": {"tz": "Asia/Shanghai", "lang": ["zh-CN", "zh", "en"], "geo": {"latitude": 31.2304, "longitude": 121.4737}},
    "co": {"tz": "America/Bogota", "lang": ["es-CO", "es", "en"], "geo": {"latitude": 4.7110, "longitude": -74.0721}},
    "cr": {"tz": "America/Costa_Rica", "lang": ["es-CR", "es", "en"], "geo": {"latitude": 9.9281, "longitude": -84.0907}},
    "cu": {"tz": "America/Havana", "lang": ["es-CU", "es", "en"], "geo": {"latitude": 23.1136, "longitude": -82.3666}},
    "cv": {"tz": "Atlantic/Cape_Verde", "lang": ["pt-CV", "pt", "en"], "geo": {"latitude": 14.9331, "longitude": -23.5133}},
    "cy": {"tz": "Asia/Nicosia", "lang": ["el-CY", "tr-CY", "en"], "geo": {"latitude": 35.1856, "longitude": 33.3823}},
    "cz": {"tz": "Europe/Prague", "lang": ["cs-CZ", "cs", "en"], "geo": {"latitude": 50.0755, "longitude": 14.4378}},
    "de": {"tz": "Europe/Berlin", "lang": ["de-DE", "de", "en"], "geo": {"latitude": 52.5200, "longitude": 13.4050}},
    "dj": {"tz": "Africa/Djibouti", "lang": ["fr-DJ", "ar-DJ", "en"], "geo": {"latitude": 11.5886, "longitude": 43.1456}},
    "dk": {"tz": "Europe/Copenhagen", "lang": ["da-DK", "da", "en"], "geo": {"latitude": 55.6761, "longitude": 12.5683}},
    "dm": {"tz": "America/Dominica", "lang": ["en-DM", "en"], "geo": {"latitude": 15.3092, "longitude": -61.3794}},
    "do": {"tz": "America/Santo_Domingo", "lang": ["es-DO", "es", "en"], "geo": {"latitude": 18.4861, "longitude": -69.9312}},
    "dz": {"tz": "Africa/Algiers", "lang": ["ar-DZ", "fr-DZ", "en"], "geo": {"latitude": 36.7538, "longitude": 3.0588}},
    "ec": {"tz": "America/Guayaquil", "lang": ["es-EC", "es", "en"], "geo": {"latitude": -0.1807, "longitude": -78.4678}},
    "ee": {"tz": "Europe/Tallinn", "lang": ["et-EE", "et", "en"], "geo": {"latitude": 59.4370, "longitude": 24.7536}},
    "eg": {"tz": "Africa/Cairo", "lang": ["ar-EG", "ar", "en"], "geo": {"latitude": 30.0444, "longitude": 31.2357}},
    "er": {"tz": "Africa/Asmara", "lang": ["ti-ER", "ar-ER", "en"], "geo": {"latitude": 15.3229, "longitude": 38.9251}},
    "es": {"tz": "Europe/Madrid", "lang": ["es-ES", "es", "en"], "geo": {"latitude": 40.4168, "longitude": -3.7038}},
    "et": {"tz": "Africa/Addis_Ababa", "lang": ["am-ET", "am", "en"], "geo": {"latitude": 9.0320, "longitude": 38.7469}},
    "fi": {"tz": "Europe/Helsinki", "lang": ["fi-FI", "fi", "en"], "geo": {"latitude": 60.1699, "longitude": 24.9384}},
    "fj": {"tz": "Pacific/Fiji", "lang": ["en-FJ", "fj-FJ", "en"], "geo": {"latitude": -18.1416, "longitude": 178.4419}},
    "fm": {"tz": "Pacific/Pohnpei", "lang": ["en-FM", "en"], "geo": {"latitude": 6.9248, "longitude": 158.1610}},
    "fr": {"tz": "Europe/Paris", "lang": ["fr-FR", "fr", "en"], "geo": {"latitude": 48.8566, "longitude": 2.3522}},
    "ga": {"tz": "Africa/Libreville", "lang": ["fr-GA", "fr", "en"], "geo": {"latitude": 0.4162, "longitude": 9.4673}},
    "gb": {"tz": "Europe/London", "lang": ["en-GB", "en"], "geo": {"latitude": 51.5074, "longitude": -0.1278}},
    "gd": {"tz": "America/Grenada", "lang": ["en-GD", "en"], "geo": {"latitude": 12.0561, "longitude": -61.7488}},
    "ge": {"tz": "Asia/Tbilisi", "lang": ["ka-GE", "ka", "en"], "geo": {"latitude": 41.7151, "longitude": 44.8271}},
    "gh": {"tz": "Africa/Accra", "lang": ["en-GH", "en"], "geo": {"latitude": 5.6037, "longitude": -0.1870}},
    "gm": {"tz": "Africa/Banjul", "lang": ["en-GM", "en"], "geo": {"latitude": 13.4549, "longitude": -16.5790}},
    "gn": {"tz": "Africa/Conakry", "lang": ["fr-GN", "fr", "en"], "geo": {"latitude": 9.6412, "longitude": -13.5784}},
    "gq": {"tz": "Africa/Malabo", "lang": ["es-GQ", "fr-GQ", "en"], "geo": {"latitude": 3.7504, "longitude": 8.7371}},
    "gr": {"tz": "Europe/Athens", "lang": ["el-GR", "el", "en"], "geo": {"latitude": 37.9838, "longitude": 23.7275}},
    "gt": {"tz": "America/Guatemala", "lang": ["es-GT", "es", "en"], "geo": {"latitude": 14.6349, "longitude": -90.5069}},
    "gw": {"tz": "Africa/Bissau", "lang": ["pt-GW", "pt", "en"], "geo": {"latitude": 11.8636, "longitude": -15.5977}},
    "gy": {"tz": "America/Guyana", "lang": ["en-GY", "en"], "geo": {"latitude": 6.8013, "longitude": -58.1551}},
    "hk": {"tz": "Asia/Hong_Kong", "lang": ["zh-HK", "en-HK", "en"], "geo": {"latitude": 22.3193, "longitude": 114.1694}},
    "hn": {"tz": "America/Tegucigalpa", "lang": ["es-HN", "es", "en"], "geo": {"latitude": 14.0723, "longitude": -87.1921}},
    "hr": {"tz": "Europe/Zagreb", "lang": ["hr-HR", "hr", "en"], "geo": {"latitude": 45.8150, "longitude": 15.9819}},
    "ht": {"tz": "America/Port-au-Prince", "lang": ["fr-HT", "ht-HT", "en"], "geo": {"latitude": 18.5944, "longitude": -72.3074}},
    "hu": {"tz": "Europe/Budapest", "lang": ["hu-HU", "hu", "en"], "geo": {"latitude": 47.4979, "longitude": 19.0402}},
    "id": {"tz": "Asia/Jakarta", "lang": ["id-ID", "id", "en"], "geo": {"latitude": -6.2088, "longitude": 106.8456}},
    "ie": {"tz": "Europe/Dublin", "lang": ["en-IE", "en"], "geo": {"latitude": 53.3498, "longitude": -6.2603}},
    "il": {"tz": "Asia/Jerusalem", "lang": ["he-IL", "he", "en"], "geo": {"latitude": 31.7683, "longitude": 35.2137}},
    "in": {"tz": "Asia/Kolkata", "lang": ["en-IN", "hi-IN", "en"], "geo": {"latitude": 28.6139, "longitude": 77.2090}},
    "iq": {"tz": "Asia/Baghdad", "lang": ["ar-IQ", "ar", "en"], "geo": {"latitude": 33.3152, "longitude": 44.3661}},
    "ir": {"tz": "Asia/Tehran", "lang": ["fa-IR", "fa", "en"], "geo": {"latitude": 35.6892, "longitude": 51.3890}},
    "is": {"tz": "Atlantic/Reykjavik", "lang": ["is-IS", "is", "en"], "geo": {"latitude": 64.1466, "longitude": -21.9426}},
    "it": {"tz": "Europe/Rome", "lang": ["it-IT", "it", "en"], "geo": {"latitude": 41.9028, "longitude": 12.4964}},
    "jm": {"tz": "America/Jamaica", "lang": ["en-JM", "en"], "geo": {"latitude": 18.0179, "longitude": -76.8099}},
    "jo": {"tz": "Asia/Amman", "lang": ["ar-JO", "ar", "en"], "geo": {"latitude": 31.9454, "longitude": 35.9284}},
    "jp": {"tz": "Asia/Tokyo", "lang": ["ja-JP", "ja", "en"], "geo": {"latitude": 35.6762, "longitude": 139.6503}},
    "ke": {"tz": "Africa/Nairobi", "lang": ["en-KE", "sw-KE", "en"], "geo": {"latitude": -1.2921, "longitude": 36.8219}},
    "kg": {"tz": "Asia/Bishkek", "lang": ["ky-KG", "ru-KG", "en"], "geo": {"latitude": 42.8746, "longitude": 74.5698}},
    "kh": {"tz": "Asia/Phnom_Penh", "lang": ["km-KH", "km", "en"], "geo": {"latitude": 11.5564, "longitude": 104.9282}},
    "ki": {"tz": "Pacific/Tarawa", "lang": ["en-KI", "en"], "geo": {"latitude": 1.4518, "longitude": 172.9717}},
    "km": {"tz": "Indian/Comoro", "lang": ["fr-KM", "ar-KM", "en"], "geo": {"latitude": -11.7172, "longitude": 43.2473}},
    "kn": {"tz": "America/St_Kitts", "lang": ["en-KN", "en"], "geo": {"latitude": 17.3026, "longitude": -62.7177}},
    "kr": {"tz": "Asia/Seoul", "lang": ["ko-KR", "ko", "en"], "geo": {"latitude": 37.5665, "longitude": 126.9780}},
    "kw": {"tz": "Asia/Kuwait", "lang": ["ar-KW", "ar", "en"], "geo": {"latitude": 29.3759, "longitude": 47.9774}},
    "kz": {"tz": "Asia/Almaty", "lang": ["kk-KZ", "ru-KZ", "en"], "geo": {"latitude": 43.2220, "longitude": 76.8512}},
    "la": {"tz": "Asia/Vientiane", "lang": ["lo-LA", "lo", "en"], "geo": {"latitude": 17.9757, "longitude": 102.6331}},
    "lb": {"tz": "Asia/Beirut", "lang": ["ar-LB", "fr-LB", "en"], "geo": {"latitude": 33.8938, "longitude": 35.5018}},
    "lc": {"tz": "America/St_Lucia", "lang": ["en-LC", "en"], "geo": {"latitude": 14.0101, "longitude": -60.9875}},
    "li": {"tz": "Europe/Vaduz", "lang": ["de-LI", "de", "en"], "geo": {"latitude": 47.1410, "longitude": 9.5209}},
    "lk": {"tz": "Asia/Colombo", "lang": ["si-LK", "ta-LK", "en"], "geo": {"latitude": 6.9271, "longitude": 79.8612}},
    "lr": {"tz": "Africa/Monrovia", "lang": ["en-LR", "en"], "geo": {"latitude": 6.3156, "longitude": -10.8074}},
    "ls": {"tz": "Africa/Maseru", "lang": ["en-LS", "st-LS", "en"], "geo": {"latitude": -29.3151, "longitude": 27.4869}},
    "lt": {"tz": "Europe/Vilnius", "lang": ["lt-LT", "lt", "en"], "geo": {"latitude": 54.6872, "longitude": 25.2797}},
    "lu": {"tz": "Europe/Luxembourg", "lang": ["fr-LU", "de-LU", "en"], "geo": {"latitude": 49.6116, "longitude": 6.1319}},
    "lv": {"tz": "Europe/Riga", "lang": ["lv-LV", "lv", "en"], "geo": {"latitude": 56.9496, "longitude": 24.1052}},
    "ly": {"tz": "Africa/Tripoli", "lang": ["ar-LY", "ar", "en"], "geo": {"latitude": 32.8872, "longitude": 13.1913}},
    "ma": {"tz": "Africa/Casablanca", "lang": ["ar-MA", "fr-MA", "en"], "geo": {"latitude": 33.5731, "longitude": -7.5898}},
    "mc": {"tz": "Europe/Monaco", "lang": ["fr-MC", "fr", "en"], "geo": {"latitude": 43.7384, "longitude": 7.4246}},
    "md": {"tz": "Europe/Chisinau", "lang": ["ro-MD", "ro", "en"], "geo": {"latitude": 47.0105, "longitude": 28.8638}},
    "me": {"tz": "Europe/Podgorica", "lang": ["sr-ME", "cnr-ME", "en"], "geo": {"latitude": 42.4304, "longitude": 19.2594}},
    "mg": {"tz": "Indian/Antananarivo", "lang": ["fr-MG", "mg-MG", "en"], "geo": {"latitude": -18.8792, "longitude": 47.5079}},
    "mh": {"tz": "Pacific/Majuro", "lang": ["en-MH", "en"], "geo": {"latitude": 7.1164, "longitude": 171.1858}},
    "mk": {"tz": "Europe/Skopje", "lang": ["mk-MK", "mk", "en"], "geo": {"latitude": 41.9981, "longitude": 21.4254}},
    "ml": {"tz": "Africa/Bamako", "lang": ["fr-ML", "fr", "en"], "geo": {"latitude": 12.6392, "longitude": -8.0029}},
    "mm": {"tz": "Asia/Yangon", "lang": ["my-MM", "my", "en"], "geo": {"latitude": 16.8409, "longitude": 96.1735}},
    "mn": {"tz": "Asia/Ulaanbaatar", "lang": ["mn-MN", "mn", "en"], "geo": {"latitude": 47.8864, "longitude": 106.9057}},
    "mo": {"tz": "Asia/Macau", "lang": ["zh-MO", "pt-MO", "en"], "geo": {"latitude": 22.1987, "longitude": 113.5439}},
    "mr": {"tz": "Africa/Nouakchott", "lang": ["ar-MR", "fr-MR", "en"], "geo": {"latitude": 18.0735, "longitude": -15.9582}},
    "mt": {"tz": "Europe/Malta", "lang": ["mt-MT", "en-MT", "en"], "geo": {"latitude": 35.8989, "longitude": 14.5146}},
    "mu": {"tz": "Indian/Mauritius", "lang": ["en-MU", "fr-MU", "en"], "geo": {"latitude": -20.1609, "longitude": 57.5012}},
    "mv": {"tz": "Indian/Maldives", "lang": ["dv-MV", "en"], "geo": {"latitude": 4.1755, "longitude": 73.5093}},
    "mw": {"tz": "Africa/Blantyre", "lang": ["en-MW", "ny-MW", "en"], "geo": {"latitude": -13.9626, "longitude": 33.7741}},
    "mx": {"tz": "America/Mexico_City", "lang": ["es-MX", "es", "en"], "geo": {"latitude": 19.4326, "longitude": -99.1332}},
    "my": {"tz": "Asia/Kuala_Lumpur", "lang": ["ms-MY", "en-MY", "en"], "geo": {"latitude": 3.1390, "longitude": 101.6869}},
    "mz": {"tz": "Africa/Maputo", "lang": ["pt-MZ", "pt", "en"], "geo": {"latitude": -25.9692, "longitude": 32.5732}},
    "na": {"tz": "Africa/Windhoek", "lang": ["en-NA", "en"], "geo": {"latitude": -22.5609, "longitude": 17.0658}},
    "ne": {"tz": "Africa/Niamey", "lang": ["fr-NE", "fr", "en"], "geo": {"latitude": 13.5116, "longitude": 2.1254}},
    "ng": {"tz": "Africa/Lagos", "lang": ["en-NG", "en"], "geo": {"latitude": 6.5244, "longitude": 3.3792}},
    "ni": {"tz": "America/Managua", "lang": ["es-NI", "es", "en"], "geo": {"latitude": 12.1150, "longitude": -86.2362}},
    "nl": {"tz": "Europe/Amsterdam", "lang": ["nl-NL", "nl", "en"], "geo": {"latitude": 52.3676, "longitude": 4.9041}},
    "no": {"tz": "Europe/Oslo", "lang": ["nb-NO", "no", "en"], "geo": {"latitude": 59.9139, "longitude": 10.7522}},
    "np": {"tz": "Asia/Kathmandu", "lang": ["ne-NP", "ne", "en"], "geo": {"latitude": 27.7172, "longitude": 85.3240}},
    "nr": {"tz": "Pacific/Nauru", "lang": ["en-NR", "en"], "geo": {"latitude": -0.5228, "longitude": 166.9315}},
    "nz": {"tz": "Pacific/Auckland", "lang": ["en-NZ", "en"], "geo": {"latitude": -36.8485, "longitude": 174.7633}},
    "om": {"tz": "Asia/Muscat", "lang": ["ar-OM", "ar", "en"], "geo": {"latitude": 23.5880, "longitude": 58.3829}},
    "pa": {"tz": "America/Panama", "lang": ["es-PA", "es", "en"], "geo": {"latitude": 8.9824, "longitude": -79.5199}},
    "pe": {"tz": "America/Lima", "lang": ["es-PE", "es", "en"], "geo": {"latitude": -12.0464, "longitude": -77.0428}},
    "pg": {"tz": "Pacific/Port_Moresby", "lang": ["en-PG", "en"], "geo": {"latitude": -9.4438, "longitude": 147.1803}},
    "ph": {"tz": "Asia/Manila", "lang": ["en-PH", "tl-PH", "en"], "geo": {"latitude": 14.5995, "longitude": 120.9842}},
    "pk": {"tz": "Asia/Karachi", "lang": ["ur-PK", "en-PK", "en"], "geo": {"latitude": 24.8607, "longitude": 67.0011}},
    "pl": {"tz": "Europe/Warsaw", "lang": ["pl-PL", "pl", "en"], "geo": {"latitude": 52.2297, "longitude": 21.0122}},
    "pr": {"tz": "America/Puerto_Rico", "lang": ["es-PR", "en-PR", "en"], "geo": {"latitude": 18.4655, "longitude": -66.1057}},
    "ps": {"tz": "Asia/Hebron", "lang": ["ar-PS", "ar", "en"], "geo": {"latitude": 31.9038, "longitude": 35.2034}},
    "pt": {"tz": "Europe/Lisbon", "lang": ["pt-PT", "pt", "en"], "geo": {"latitude": 38.7223, "longitude": -9.1393}},
    "pw": {"tz": "Pacific/Palau", "lang": ["en-PW", "en"], "geo": {"latitude": 7.5150, "longitude": 134.5825}},
    "py": {"tz": "America/Asuncion", "lang": ["es-PY", "es", "en"], "geo": {"latitude": -25.2637, "longitude": -57.5759}},
    "qa": {"tz": "Asia/Qatar", "lang": ["ar-QA", "ar", "en"], "geo": {"latitude": 25.2854, "longitude": 51.5310}},
    "ro": {"tz": "Europe/Bucharest", "lang": ["ro-RO", "ro", "en"], "geo": {"latitude": 44.4268, "longitude": 26.1025}},
    "rs": {"tz": "Europe/Belgrade", "lang": ["sr-RS", "sr", "en"], "geo": {"latitude": 44.7866, "longitude": 20.4489}},
    "ru": {"tz": "Europe/Moscow", "lang": ["ru-RU", "ru", "en"], "geo": {"latitude": 55.7558, "longitude": 37.6173}},
    "rw": {"tz": "Africa/Kigali", "lang": ["rw-RW", "en-RW", "en"], "geo": {"latitude": -1.9441, "longitude": 30.0619}},
    "sa": {"tz": "Asia/Riyadh", "lang": ["ar-SA", "ar", "en"], "geo": {"latitude": 24.7136, "longitude": 46.6753}},
    "sb": {"tz": "Pacific/Guadalcanal", "lang": ["en-SB", "en"], "geo": {"latitude": -9.4456, "longitude": 159.9729}},
    "sc": {"tz": "Indian/Mahe", "lang": ["en-SC", "fr-SC", "en"], "geo": {"latitude": -4.6191, "longitude": 55.4513}},
    "sd": {"tz": "Africa/Khartoum", "lang": ["ar-SD", "ar", "en"], "geo": {"latitude": 15.5007, "longitude": 32.5599}},
    "se": {"tz": "Europe/Stockholm", "lang": ["sv-SE", "sv", "en"], "geo": {"latitude": 59.3293, "longitude": 18.0686}},
    "sg": {"tz": "Asia/Singapore", "lang": ["en-SG", "zh-SG", "en"], "geo": {"latitude": 1.3521, "longitude": 103.8198}},
    "si": {"tz": "Europe/Ljubljana", "lang": ["sl-SI", "sl", "en"], "geo": {"latitude": 46.0569, "longitude": 14.5058}},
    "sk": {"tz": "Europe/Bratislava", "lang": ["sk-SK", "sk", "en"], "geo": {"latitude": 48.1486, "longitude": 17.1077}},
    "sl": {"tz": "Africa/Freetown", "lang": ["en-SL", "en"], "geo": {"latitude": 8.4657, "longitude": -13.2317}},
    "sm": {"tz": "Europe/San_Marino", "lang": ["it-SM", "it", "en"], "geo": {"latitude": 43.9356, "longitude": 12.4473}},
    "sn": {"tz": "Africa/Dakar", "lang": ["fr-SN", "fr", "en"], "geo": {"latitude": 14.7167, "longitude": -17.4677}},
    "so": {"tz": "Africa/Mogadishu", "lang": ["so-SO", "ar-SO", "en"], "geo": {"latitude": 2.0469, "longitude": 45.3182}},
    "sr": {"tz": "America/Paramaribo", "lang": ["nl-SR", "nl", "en"], "geo": {"latitude": 5.8520, "longitude": -55.2038}},
    "ss": {"tz": "Africa/Juba", "lang": ["en-SS", "en"], "geo": {"latitude": 4.8594, "longitude": 31.5713}},
    "st": {"tz": "Africa/Sao_Tome", "lang": ["pt-ST", "pt", "en"], "geo": {"latitude": 0.3365, "longitude": 6.7273}},
    "sv": {"tz": "America/El_Salvador", "lang": ["es-SV", "es", "en"], "geo": {"latitude": 13.6929, "longitude": -89.2182}},
    "sy": {"tz": "Asia/Damascus", "lang": ["ar-SY", "ar", "en"], "geo": {"latitude": 33.5138, "longitude": 36.2765}},
    "sz": {"tz": "Africa/Mbabane", "lang": ["en-SZ", "ss-SZ", "en"], "geo": {"latitude": -26.3054, "longitude": 31.1367}},
    "td": {"tz": "Africa/Ndjamena", "lang": ["fr-TD", "ar-TD", "en"], "geo": {"latitude": 12.1348, "longitude": 15.0557}},
    "tg": {"tz": "Africa/Lome", "lang": ["fr-TG", "fr", "en"], "geo": {"latitude": 6.1375, "longitude": 1.2123}},
    "th": {"tz": "Asia/Bangkok", "lang": ["th-TH", "th", "en"], "geo": {"latitude": 13.7563, "longitude": 100.5018}},
    "tj": {"tz": "Asia/Dushanbe", "lang": ["tg-TJ", "ru-TJ", "en"], "geo": {"latitude": 38.5598, "longitude": 68.7870}},
    "tl": {"tz": "Asia/Dili", "lang": ["pt-TL", "tet-TL", "en"], "geo": {"latitude": -8.5569, "longitude": 125.5603}},
    "tm": {"tz": "Asia/Ashgabat", "lang": ["tk-TM", "ru-TM", "en"], "geo": {"latitude": 37.9601, "longitude": 58.3261}},
    "tn": {"tz": "Africa/Tunis", "lang": ["ar-TN", "fr-TN", "en"], "geo": {"latitude": 36.8065, "longitude": 10.1815}},
    "to": {"tz": "Pacific/Tongatapu", "lang": ["en-TO", "to-TO", "en"], "geo": {"latitude": -21.1393, "longitude": -175.2049}},
    "tr": {"tz": "Europe/Istanbul", "lang": ["tr-TR", "tr", "en"], "geo": {"latitude": 41.0082, "longitude": 28.9784}},
    "tt": {"tz": "America/Port_of_Spain", "lang": ["en-TT", "en"], "geo": {"latitude": 10.6549, "longitude": -61.5019}},
    "tv": {"tz": "Pacific/Funafuti", "lang": ["en-TV", "en"], "geo": {"latitude": -8.5211, "longitude": 179.1962}},
    "tw": {"tz": "Asia/Taipei", "lang": ["zh-TW", "zh", "en"], "geo": {"latitude": 25.0330, "longitude": 121.5654}},
    "tz": {"tz": "Africa/Dar_es_Salaam", "lang": ["sw-TZ", "en-TZ", "en"], "geo": {"latitude": -6.7924, "longitude": 39.2083}},
    "ua": {"tz": "Europe/Kyiv", "lang": ["uk-UA", "uk", "en"], "geo": {"latitude": 50.4501, "longitude": 30.5234}},
    "ug": {"tz": "Africa/Kampala", "lang": ["en-UG", "sw-UG", "en"], "geo": {"latitude": 0.3476, "longitude": 32.5825}},
    "us": {"tz": "America/New_York", "lang": ["en-US", "en"], "geo": {"latitude": 40.7128, "longitude": -74.0060}},
    "uy": {"tz": "America/Montevideo", "lang": ["es-UY", "es", "en"], "geo": {"latitude": -34.9011, "longitude": -56.1645}},
    "uz": {"tz": "Asia/Tashkent", "lang": ["uz-UZ", "ru-UZ", "en"], "geo": {"latitude": 41.2995, "longitude": 69.2401}},
    "ve": {"tz": "America/Caracas", "lang": ["es-VE", "es", "en"], "geo": {"latitude": 10.4806, "longitude": -66.9036}},
    "vn": {"tz": "Asia/Ho_Chi_Minh", "lang": ["vi-VN", "vi", "en"], "geo": {"latitude": 10.8231, "longitude": 106.6297}},
    "vu": {"tz": "Pacific/Efate", "lang": ["bi-VU", "en-VU", "en"], "geo": {"latitude": -17.7333, "longitude": 168.3273}},
    "ws": {"tz": "Pacific/Apia", "lang": ["sm-WS", "en-WS", "en"], "geo": {"latitude": -13.8507, "longitude": -171.7514}},
    "ye": {"tz": "Asia/Aden", "lang": ["ar-YE", "ar", "en"], "geo": {"latitude": 15.3694, "longitude": 44.1910}},
    "za": {"tz": "Africa/Johannesburg", "lang": ["en-ZA", "af-ZA", "en"], "geo": {"latitude": -26.2041, "longitude": 28.0473}},
    "zm": {"tz": "Africa/Lusaka", "lang": ["en-ZM", "en"], "geo": {"latitude": -15.3875, "longitude": 28.3228}},
    "zw": {"tz": "Africa/Harare", "lang": ["en-ZW", "en"], "geo": {"latitude": -17.8252, "longitude": 31.0335}},
}

DEFAULT_GEO = GEO_DATA["us"]

# ==========================================
# 📱 ANDROID PROFILES (Chrome / Edge synced)
# ==========================================
ANDROID_PROFILES = [
    {"name": "Galaxy S24 Ultra",  "android": "14", "vp": {"width": 412, "height": 915}, "dpr": 3.0,
     "ram": 8, "cores": 8, "gpu_vendor": "Qualcomm", "gpu_renderer": "Adreno (TM) 750",
     "browsers": ["chrome", "edge"]},
    {"name": "Galaxy A54 5G",     "android": "14", "vp": {"width": 384, "height": 854}, "dpr": 2.8125,
     "ram": 8, "cores": 8, "gpu_vendor": "ARM", "gpu_renderer": "Mali-G68",
     "browsers": ["chrome"]},
    {"name": "Pixel 8",           "android": "15", "vp": {"width": 412, "height": 915}, "dpr": 2.625,
     "ram": 8, "cores": 8, "gpu_vendor": "ARM", "gpu_renderer": "Mali-G715",
     "browsers": ["chrome", "edge"]},
    {"name": "Redmi Note 13 Pro", "android": "14", "vp": {"width": 393, "height": 873}, "dpr": 2.75,
     "ram": 8, "cores": 8, "gpu_vendor": "Qualcomm", "gpu_renderer": "Adreno (TM) 710",
     "browsers": ["chrome", "edge"]},
    {"name": "Oppo Reno 11",      "android": "14", "vp": {"width": 360, "height": 800}, "dpr": 3.0,
     "ram": 4, "cores": 8, "gpu_vendor": "ARM", "gpu_renderer": "Mali-G68 MC4",
     "browsers": ["chrome"]},
]

# ==========================================
# 💻 WINDOWS PROFILES (Chrome / Edge synced)
# ==========================================
WINDOWS_PROFILES = [
    {"name": "Win Laptop UHD",       "vp": {"width": 1366, "height": 768}, "dpr": 1.0,
     "ram": 4, "cores": 4, "gpu_vendor": "Google Inc. (Intel)",
     "gpu_renderer": "ANGLE (Intel, Intel(R) UHD Graphics 620 Direct3D11 vs_5_0 ps_5_0, D3D11)",
     "browsers": ["chrome", "edge"]},
    {"name": "Win Laptop Iris Xe",   "vp": {"width": 1536, "height": 864}, "dpr": 1.25,
     "ram": 8, "cores": 8, "gpu_vendor": "Google Inc. (Intel)",
     "gpu_renderer": "ANGLE (Intel, Intel(R) Iris(R) Xe Graphics Direct3D11 vs_5_0 ps_5_0, D3D11)",
     "browsers": ["chrome", "edge"]},
    {"name": "Win Desktop RTX 3060", "vp": {"width": 1920, "height": 1080}, "dpr": 1.0,
     "ram": 8, "cores": 12, "gpu_vendor": "Google Inc. (NVIDIA)",
     "gpu_renderer": "ANGLE (NVIDIA, NVIDIA GeForce RTX 3060 Direct3D11 vs_5_0 ps_5_0, D3D11)",
     "browsers": ["chrome", "edge"]},
    {"name": "Win Desktop Radeon",   "vp": {"width": 1440, "height": 900}, "dpr": 1.0,
     "ram": 8, "cores": 8, "gpu_vendor": "Google Inc. (AMD)",
     "gpu_renderer": "ANGLE (AMD, AMD Radeon(TM) Graphics Direct3D11 vs_5_0 ps_5_0, D3D11)",
     "browsers": ["chrome", "edge"]},
]


def build_proxy_config(proxy_url):
    if not proxy_url:
        return None
    parsed = urllib.parse.urlparse(proxy_url)
    if not parsed.hostname or not parsed.port:
        return None
    cfg = {"server": f"{parsed.scheme}://{parsed.hostname}:{parsed.port}"}
    if parsed.username:
        cfg["username"] = parsed.username
    if parsed.password:
        cfg["password"] = parsed.password
    return cfg


def get_referral(is_mobile, is_returning=False):
    if is_returning:
        # Returning users zyada tar Direct ya Google se wapas aate hain
        ret_weights = [30, 10, 50, 4, 3, 2, 1]
        source_name, _, mobile_url, desktop_url = random.choices(
            REFERRAL_SOURCES, weights=ret_weights, k=1
        )[0]
    else:
        weights = [item[1] for item in REFERRAL_SOURCES]
        source_name, _, mobile_url, desktop_url = random.choices(
            REFERRAL_SOURCES, weights=weights, k=1
        )[0]
    return source_name, (mobile_url if is_mobile else desktop_url)


def build_chromium_ua(is_mobile, browser_type, major, android_ver="14"):
    if is_mobile:
        base = (
            f"Mozilla/5.0 (Linux; Android {android_ver}; K) "
            f"AppleWebKit/537.36 (KHTML, like Gecko) "
            f"Chrome/{major}.0.0.0 Mobile Safari/537.36"
        )
        if browser_type == "edge":
            return f"{base} EdgA/{major}.0.0.0"
        return base

    base = (
        f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        f"AppleWebKit/537.36 (KHTML, like Gecko) "
        f"Chrome/{major}.0.0.0 Safari/537.36"
    )
    if browser_type == "edge":
        return f"{base} Edg/{major}.0.0.0"
    return base


def build_client_hints(browser_type, is_mobile, major, full_ver):
    brand_name = "Microsoft Edge" if browser_type == "edge" else "Google Chrome"
    ua_brands = [
        {"brand": "Chromium", "version": major},
        {"brand": "Not=A?Brand", "version": "24"},
        {"brand": brand_name, "version": major},
    ]
    ua_full_brands = [
        {"brand": "Chromium", "version": full_ver},
        {"brand": "Not=A?Brand", "version": "24.0.0.0"},
        {"brand": brand_name, "version": full_ver},
    ]
    sec_ch_ua = ", ".join(f'"{b["brand"]}";v="{b["version"]}"' for b in ua_brands)
    platform = "Android" if is_mobile else "Windows"
    headers = {
        "sec-ch-ua": sec_ch_ua,
        "sec-ch-ua-mobile": "?1" if is_mobile else "?0",
        "sec-ch-ua-platform": f'"{platform}"',
    }
    return headers, ua_brands, ua_full_brands, platform


def generate_fingerprint(country_code, is_mobile_proxy, browser_version, user_id):
    rng = random.Random(user_id)
    geo = GEO_DATA.get(country_code, DEFAULT_GEO)
    major = (browser_version.split(".")[0]) if browser_version else "131"
    full_ver = browser_version if browser_version else f"{major}.0.0.0"

    lat = round(geo["geo"]["latitude"] + rng.uniform(-0.04, 0.04), 5)
    lon = round(geo["geo"]["longitude"] + rng.uniform(-0.04, 0.04), 5)
    noise_seed = rng.randint(100000, 2147483647)

    if is_mobile_proxy:
        profile = rng.choice(ANDROID_PROFILES)
        safe_browsers = [b for b in profile["browsers"] if b in ("chrome", "edge")] or ["chrome"]
        browser_type = rng.choice(safe_browsers)
        ua = build_chromium_ua(True, browser_type, major, profile["android"])
        vp = profile["vp"]
        screen = {
            "width": vp["width"],
            "height": vp["height"] + rng.choice([0, 24, 48]),
        }
        headers, ua_brands, ua_full_brands, ua_platform = build_client_hints(
            browser_type, True, major, full_ver
        )
        return {
            "device_name": profile["name"], "browser_name": browser_type.upper(),
            "user_agent": ua, "viewport": vp, "screen": screen,
            "outer_width": vp["width"], "outer_height": vp["height"],
            "device_scale_factor": profile["dpr"], "is_mobile": True,
            "has_touch": True, "max_touch_points": 5, "platform": "Linux armv8l",
            "platform_version": f"{profile['android']}.0.0",
            "cores": profile["cores"], "memory": profile["ram"],
            "gpu_vendor": profile["gpu_vendor"], "gpu_renderer": profile["gpu_renderer"],
            "timezone_id": geo["tz"], "locale": geo["lang"][0],
            "lang_list": geo["lang"],
            "accept_lang": f"{geo['lang'][0]},{geo['lang'][1]};q=0.9",
            "geolocation": {"latitude": lat, "longitude": lon},
            "client_hints": headers, "ua_brands": ua_brands,
            "ua_full_brands": ua_full_brands,
            "ua_platform": ua_platform, "ua_full_ver": full_ver,
            "noise_seed": noise_seed,
        }
    else:
        profile = rng.choice(WINDOWS_PROFILES)
        safe_browsers = [b for b in profile["browsers"] if b in ("chrome", "edge")] or ["chrome"]
        browser_type = rng.choice(safe_browsers)
        ua = build_chromium_ua(False, browser_type, major)
        vp = profile["vp"]
        chrome_ui_h = rng.choice([74, 82, 88, 96])
        screen = {
            "width": vp["width"],
            "height": vp["height"] + chrome_ui_h + rng.choice([30, 40, 48]),
        }
        headers, ua_brands, ua_full_brands, ua_platform = build_client_hints(
            browser_type, False, major, full_ver
        )
        return {
            "device_name": profile["name"], "browser_name": browser_type.upper(),
            "user_agent": ua, "viewport": vp, "screen": screen,
            "outer_width": vp["width"], "outer_height": vp["height"] + chrome_ui_h,
            "device_scale_factor": profile["dpr"], "is_mobile": False,
            "has_touch": False, "max_touch_points": 0, "platform": "Win32",
            "platform_version": rng.choice(["10.0.0", "15.0.0"]),
            "cores": profile["cores"], "memory": profile["ram"],
            "gpu_vendor": profile["gpu_vendor"], "gpu_renderer": profile["gpu_renderer"],
            "timezone_id": geo["tz"], "locale": geo["lang"][0],
            "lang_list": geo["lang"],
            "accept_lang": f"{geo['lang'][0]},{geo['lang'][1]};q=0.9",
            "geolocation": {"latitude": lat, "longitude": lon},
            "client_hints": headers, "ua_brands": ua_brands,
            "ua_full_brands": ua_full_brands,
            "ua_platform": ua_platform, "ua_full_ver": full_ver,
            "noise_seed": noise_seed,
        }


def build_hardware_spoof_js(fp):
    cfg = json.dumps({
        "platform": fp["platform"],
        "cores": fp["cores"],
        "memory": fp["memory"],
        "maxTouchPoints": fp["max_touch_points"],
        "gpuVendor": fp["gpu_vendor"],
        "gpuRenderer": fp["gpu_renderer"],
        "isMobile": fp["is_mobile"],
        "uaBrands": fp["ua_brands"],
        "uaFullBrands": fp["ua_full_brands"],
        "uaPlatform": fp["ua_platform"],
        "platformVersion": fp["platform_version"],
        "uaFullVersion": fp["ua_full_ver"],
        "langList": fp["lang_list"],
        "outerWidth": fp["outer_width"],
        "outerHeight": fp["outer_height"],
        "noiseSeed": fp["noise_seed"],
    })
    return f"""
    (() => {{
        const cfg = {cfg};

        // 1. Function.prototype.toString native masking (Zero toString leak)
        const nativeMap = new WeakMap();
        const origToString = Function.prototype.toString;
        const customToString = function toString() {{
            if (nativeMap.has(this)) {{
                return nativeMap.get(this);
            }}
            return origToString.apply(this, arguments);
        }};
        nativeMap.set(customToString, 'function toString() {{ [native code] }}');
        try {{
            Object.defineProperty(Function.prototype, 'toString', {{
                value: customToString,
                writable: true,
                enumerable: false,
                configurable: true,
            }});
        }} catch (e) {{}}

        const maskNative = (fn, name) => {{
            if (typeof fn === 'function') {{
                nativeMap.set(fn, 'function ' + name + '() {{ [native code] }}');
            }}
            return fn;
        }};

        // Prototype-level getter define (real Chrome jaisa, instance par own property nahi banega)
        const defineProtoGetter = (proto, prop, getter) => {{
            if (!proto) return;
            try {{
                Object.defineProperty(proto, prop, {{
                    get: maskNative(getter, 'get ' + prop),
                    enumerable: true,
                    configurable: true,
                }});
            }} catch (e) {{}}
        }};

        // 2. Navigator prototype spoofing
        const navProto = Object.getPrototypeOf(navigator);
        defineProtoGetter(navProto, 'webdriver', () => false);
        defineProtoGetter(navProto, 'platform', () => cfg.platform);
        defineProtoGetter(navProto, 'hardwareConcurrency', () => cfg.cores);
        defineProtoGetter(navProto, 'deviceMemory', () => cfg.memory);
        defineProtoGetter(navProto, 'maxTouchPoints', () => cfg.maxTouchPoints);
        if (Array.isArray(cfg.langList) && cfg.langList.length > 0) {{
            const frozenLangs = Object.freeze(cfg.langList.slice());
            defineProtoGetter(navProto, 'language', () => frozenLangs[0]);
            defineProtoGetter(navProto, 'languages', () => frozenLangs);
        }}

        // 3. Window outerWidth / outerHeight alignment (kabhi innerWidth se chhota nahi hoga)
        try {{
            Object.defineProperty(window, 'outerWidth', {{
                get: maskNative(() => Math.max(window.innerWidth, cfg.outerWidth), 'get outerWidth'),
                enumerable: true,
                configurable: true,
            }});
            Object.defineProperty(window, 'outerHeight', {{
                get: maskNative(() => Math.max(window.innerHeight, cfg.outerHeight), 'get outerHeight'),
                enumerable: true,
                configurable: true,
            }});
        }} catch (e) {{}}

        // 4. Client Hints (navigator.userAgentData) consistent with HTTP headers
        if (navigator.userAgentData) {{
            const getHighEntropyValues = maskNative(async function getHighEntropyValues() {{
                return {{
                    brands: cfg.uaBrands,
                    mobile: cfg.isMobile,
                    platform: cfg.uaPlatform,
                    platformVersion: cfg.platformVersion,
                    architecture: cfg.isMobile ? '' : 'x86',
                    bitness: cfg.isMobile ? '' : '64',
                    model: '',
                    uaFullVersion: cfg.uaFullVersion,
                    fullVersionList: cfg.uaFullBrands,
                }};
            }}, 'getHighEntropyValues');

            const uaToJSON = maskNative(function toJSON() {{
                return {{
                    brands: cfg.uaBrands,
                    mobile: cfg.isMobile,
                    platform: cfg.uaPlatform,
                }};
            }}, 'toJSON');

            const uaData = Object.create(Object.getPrototypeOf(navigator.userAgentData));
            defineProtoGetter(uaData, 'brands', () => cfg.uaBrands);
            defineProtoGetter(uaData, 'mobile', () => cfg.isMobile);
            defineProtoGetter(uaData, 'platform', () => cfg.uaPlatform);
            uaData.getHighEntropyValues = getHighEntropyValues;
            uaData.toJSON = uaToJSON;
            defineProtoGetter(navProto, 'userAgentData', () => uaData);
        }}

        // 5. WebGL Vendor, Renderer & Extensions (native-masked)
        const mobileExts = ["ANGLE_instanced_arrays","EXT_blend_minmax","EXT_clip_control","EXT_color_buffer_float","EXT_color_buffer_half_float","EXT_depth_clamp","EXT_disjoint_timer_query","EXT_float_blend","EXT_frag_depth","EXT_polygon_offset_clamp","EXT_shader_texture_lod","EXT_texture_compression_bptc","EXT_texture_compression_rgtc","EXT_texture_filter_anisotropic","EXT_sRGB","KHR_parallel_shader_compile","OES_element_index_uint","OES_fbo_render_sample","OES_standard_derivatives","OES_texture_float","OES_texture_float_linear","OES_texture_half_float","OES_texture_half_float_linear","OES_vertex_array_object","WEBGL_blend_func_extended","WEBGL_color_buffer_float","WEBGL_compressed_texture_astc","WEBGL_compressed_texture_etc","WEBGL_compressed_texture_etc1","WEBGL_debug_renderer_info","WEBGL_depth_texture","WEBGL_draw_buffers","WEBGL_multi_draw"];
        const desktopExts = ["ANGLE_instanced_arrays","EXT_blend_minmax","EXT_color_buffer_float","EXT_color_buffer_half_float","EXT_float_blend","EXT_frag_depth","EXT_shader_texture_lod","EXT_texture_compression_bptc","EXT_texture_compression_rgtc","EXT_texture_filter_anisotropic","EXT_sRGB","KHR_parallel_shader_compile","OES_element_index_uint","OES_fbo_render_sample","OES_standard_derivatives","OES_texture_float","OES_texture_float_linear","OES_texture_half_float","OES_texture_half_float_linear","OES_vertex_array_object","WEBGL_color_buffer_float","WEBGL_compressed_texture_s3tc","WEBGL_compressed_texture_s3tc_srgb","WEBGL_debug_renderer_info","WEBGL_debug_shaders","WEBGL_depth_texture","WEBGL_draw_buffers","WEBGL_lose_context","WEBGL_multi_draw"];

        const patchWebGL = (proto) => {{
            if (!proto || !proto.getParameter) return;
            const origGetParameter = proto.getParameter;
            proto.getParameter = maskNative(function getParameter(param) {{
                if (param === 37445) return cfg.gpuVendor;
                if (param === 37446) return cfg.gpuRenderer;
                if (param === 3379) return cfg.isMobile ? 8192 : 16384;
                if (param === 34047) return 16;
                if (param === 36349) return cfg.isMobile ? 256 : 1024;
                if (param === 34930) return 16;
                if (param === 35661) return 32;
                if (param === 36348) return cfg.isMobile ? 15 : 30;
                return origGetParameter.apply(this, arguments);
            }}, 'getParameter');

            proto.getSupportedExtensions = maskNative(function getSupportedExtensions() {{
                return cfg.isMobile ? mobileExts.slice() : desktopExts.slice();
            }}, 'getSupportedExtensions');
        }};
        if (typeof WebGLRenderingContext !== 'undefined') patchWebGL(WebGLRenderingContext.prototype);
        if (typeof WebGL2RenderingContext !== 'undefined') patchWebGL(WebGL2RenderingContext.prototype);

        // 6. Consistent 2D Canvas Spoofing (toDataURL + toBlob + getImageData; WebGL untouched)
        const canvas2dSet = new WeakSet();
        const origGetContext = HTMLCanvasElement.prototype.getContext;
        HTMLCanvasElement.prototype.getContext = maskNative(function getContext(type) {{
            const ctx = origGetContext.apply(this, arguments);
            if (ctx && type === '2d') {{
                canvas2dSet.add(this);
            }}
            return ctx;
        }}, 'getContext');

        const applyCanvasNoise = (img) => {{
            const d = img.data;
            let s = cfg.noiseSeed >>> 0;
            for (let i = 0; i < d.length; i += 40) {{
                s = (Math.imul(s, 1664525) + 1013904223) >>> 0;
                d[i] = (d[i] + ((s & 1) ? 1 : -1) + 256) & 255;
            }}
        }};

        let inInternalRead = false;
        const origGetImageData = CanvasRenderingContext2D.prototype.getImageData;
        CanvasRenderingContext2D.prototype.getImageData = maskNative(function getImageData() {{
            const img = origGetImageData.apply(this, arguments);
            if (!inInternalRead && img && img.data && img.data.length > 0) {{
                try {{ applyCanvasNoise(img); }} catch (e) {{}}
            }}
            return img;
        }}, 'getImageData');

        const cloneNoisy2D = (canvas) => {{
            if (!canvas2dSet.has(canvas)) return null;
            if (canvas.width <= 0 || canvas.height <= 0 || canvas.width * canvas.height > 4000000) return null;
            try {{
                const clone = document.createElement('canvas');
                clone.width = canvas.width;
                clone.height = canvas.height;
                const cctx = origGetContext.call(clone, '2d');
                if (!cctx) return null;
                cctx.drawImage(canvas, 0, 0);
                inInternalRead = true;
                try {{
                    const img = origGetImageData.call(cctx, 0, 0, clone.width, clone.height);
                    applyCanvasNoise(img);
                    cctx.putImageData(img, 0, 0);
                }} finally {{
                    inInternalRead = false;
                }}
                return clone;
            }} catch (e) {{
                return null;
            }}
        }};

        const origToDataURL = HTMLCanvasElement.prototype.toDataURL;
        HTMLCanvasElement.prototype.toDataURL = maskNative(function toDataURL() {{
            const clone = cloneNoisy2D(this);
            if (clone) return origToDataURL.apply(clone, arguments);
            return origToDataURL.apply(this, arguments);
        }}, 'toDataURL');

        const origToBlob = HTMLCanvasElement.prototype.toBlob;
        HTMLCanvasElement.prototype.toBlob = maskNative(function toBlob() {{
            const clone = cloneNoisy2D(this);
            if (clone) return origToBlob.apply(clone, arguments);
            return origToBlob.apply(this, arguments);
        }}, 'toBlob');

        // 7. AudioContext Fingerprinting Noise (native-masked)
        const patchedBuffers = new WeakSet();
        if (typeof AudioBuffer !== 'undefined' && AudioBuffer.prototype.getChannelData) {{
            const origAudio = AudioBuffer.prototype.getChannelData;
            AudioBuffer.prototype.getChannelData = maskNative(function getChannelData() {{
                const data = origAudio.apply(this, arguments);
                if (!patchedBuffers.has(this)) {{
                    patchedBuffers.add(this);
                    let s = (cfg.noiseSeed ^ 0x9e3779b9) >>> 0;
                    for (let i = 0; i < data.length; i += 100) {{
                        s = (Math.imul(s, 1664525) + 1013904223) >>> 0;
                        data[i] += ((s / 4294967295) - 0.5) * 1e-7;
                    }}
                }}
                return data;
            }}, 'getChannelData');
        }}

        // 8. Mobile Battery & Media Devices (native-masked)
        if (cfg.isMobile && navProto) {{
            const level = Number((0.25 + ((cfg.noiseSeed % 65) / 100)).toFixed(2));
            const getBatteryFn = maskNative(function getBattery() {{
                return Promise.resolve({{
                    charging: (cfg.noiseSeed % 3) === 0,
                    chargingTime: 0,
                    dischargingTime: 8000 + (cfg.noiseSeed % 25000),
                    level: level,
                    addEventListener: maskNative(() => {{}}, 'addEventListener'),
                    removeEventListener: maskNative(() => {{}}, 'removeEventListener'),
                }});
            }}, 'getBattery');
            try {{
                Object.defineProperty(navProto, 'getBattery', {{
                    value: getBatteryFn,
                    writable: true,
                    enumerable: true,
                    configurable: true,
                }});
            }} catch (e) {{}}
        }}

        if (navigator.mediaDevices && navigator.mediaDevices.enumerateDevices) {{
            const mdProto = Object.getPrototypeOf(navigator.mediaDevices);
            const enumFn = maskNative(async function enumerateDevices() {{
                return cfg.isMobile
                    ? [
                        {{ deviceId: "", groupId: "", kind: "audioinput",  label: "" }},
                        {{ deviceId: "", groupId: "", kind: "audiooutput", label: "" }},
                        {{ deviceId: "", groupId: "", kind: "videoinput",  label: "" }},
                        {{ deviceId: "", groupId: "", kind: "videoinput",  label: "" }},
                      ]
                    : [
                        {{ deviceId: "", groupId: "", kind: "audioinput",  label: "" }},
                        {{ deviceId: "", groupId: "", kind: "audiooutput", label: "" }},
                      ];
            }}, 'enumerateDevices');
            try {{
                Object.defineProperty(mdProto, 'enumerateDevices', {{
                    value: enumFn,
                    writable: true,
                    enumerable: true,
                    configurable: true,
                }});
            }} catch (e) {{}}
        }}
    }})();
    """


class SharedBrowserManager:
    def __init__(self, playwright_instance):
        self.p = playwright_instance
        self.browser = None
        self.lock = asyncio.Lock()

    async def get_browser(self):
        async with self.lock:
            if self.browser is None or not self.browser.is_connected():
                mode_label = "Headless" if HEADLESS else f"Termux:X11 (DISPLAY={os.environ.get('DISPLAY')})"
                print(f"🔄 Launching Chromium on {mode_label}...")
                launch_args = [
                    "--no-sandbox",
                    "--disable-setuid-sandbox",
                    "--disable-dev-shm-usage",
                    "--disable-gpu",
                    "--disable-gpu-sandbox",
                    "--no-zygote",
                    f"--renderer-process-limit={max(1, MAX_TABS)}",
                    "--window-size=1920,1080",
                    "--disable-blink-features=AutomationControlled",
                    "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
                    "--webrtc-ip-handling-policy=disable_non_proxied_udp",
                ]
                if SINGLE_PROCESS:
                    launch_args.append("--single-process")

                launch_kwargs = {
                    "headless": HEADLESS,
                    "args": launch_args,
                }
                if EXECUTABLE_PATH:
                    launch_kwargs["executable_path"] = EXECUTABLE_PATH

                self.browser = await self.p.chromium.launch(**launch_kwargs)
            return self.browser

    async def close(self):
        if self.browser:
            try:
                await self.browser.close()
            except Exception:
                pass


class HumanBehavior:
    @staticmethod
    async def bezier_mouse_move(page, start_x, start_y, end_x, end_y):
        steps = random.randint(16, 32)
        control_x = (start_x + end_x) / 2 + random.randint(-90, 90)
        control_y = (start_y + end_y) / 2 + random.randint(-90, 90)
        for i in range(steps + 1):
            t = i / steps
            # Smooth ease-in-out movement
            eased = t * t * (3 - 2 * t)
            x = (1 - eased) ** 2 * start_x + 2 * (1 - eased) * eased * control_x + eased ** 2 * end_x
            y = (1 - eased) ** 2 * start_y + 2 * (1 - eased) * eased * control_y + eased ** 2 * end_y
            await page.mouse.move(x + random.uniform(-0.8, 0.8), y + random.uniform(-0.8, 0.8))
            await asyncio.sleep(random.uniform(0.006, 0.018))

    @staticmethod
    async def desktop_hover_element(page, current_x, current_y):
        """Real reader ki tarah visible heading, paragraph ya link par naturally hover karta hai."""
        try:
            targets = await page.locator("h1, h2, h3, p, a").all()
            visible_boxes = []
            vp = page.viewport_size or {"width": 1366, "height": 768}
            random.shuffle(targets)
            for el in targets[:15]:
                try:
                    if await el.is_visible():
                        box = await el.bounding_box()
                        if (
                            box
                            and 40 < box["y"] < vp["height"] - 60
                            and box["width"] > 30
                            and box["height"] > 12
                        ):
                            visible_boxes.append(box)
                            if len(visible_boxes) >= 3:
                                break
                except Exception:
                    continue
            if not visible_boxes:
                return current_x, current_y
            box = random.choice(visible_boxes)
            tx = box["x"] + box["width"] * random.uniform(0.15, 0.85)
            ty = box["y"] + box["height"] * random.uniform(0.25, 0.75)
            await HumanBehavior.bezier_mouse_move(page, current_x, current_y, tx, ty)
            await asyncio.sleep(random.uniform(0.6, 2.2))
            return tx, ty
        except Exception:
            return current_x, current_y

    @staticmethod
    async def desktop_scroll(page, duration_sec):
        end_time = time.time() + duration_sec
        while time.time() < end_time:
            direction = 1 if random.random() < 0.82 else -1
            r = random.random()
            if r < 0.30:
                amount = random.randint(60, 180)
                pause = random.uniform(1.8, 4.5)
            elif r < 0.65:
                amount = random.randint(180, 380)
                pause = random.uniform(1.1, 2.8)
            elif r < 0.88:
                amount = random.randint(380, 700)
                pause = random.uniform(0.6, 1.6)
            else:
                amount = random.randint(700, 1100)
                pause = random.uniform(0.4, 1.1)
            amount *= direction

            if abs(amount) > 300 and random.random() < 0.40:
                half = amount // 2
                j1 = half + random.randint(-30, 30)
                j2 = amount - j1 + random.randint(-15, 15)
                await page.mouse.wheel(0, j1)
                await asyncio.sleep(random.uniform(0.06, 0.18))
                await page.mouse.wheel(0, j2)
            elif random.random() < 0.15:
                first = int(amount * random.uniform(0.6, 0.85))
                await page.mouse.wheel(0, first)
                await asyncio.sleep(random.uniform(0.05, 0.14))
                await page.mouse.wheel(0, amount - first)
            else:
                await page.mouse.wheel(0, amount)

            # Natural re-read slight scroll back
            if direction == 1 and random.random() < 0.14:
                await asyncio.sleep(random.uniform(0.3, 0.8))
                await page.mouse.wheel(0, -random.randint(40, 120))

            rem = end_time - time.time()
            if rem <= 0:
                break
            await asyncio.sleep(min(rem, max(0.2, pause + random.uniform(-0.3, 0.5))))

    @staticmethod
    async def mobile_touch_swipe(cdp, page, vp, duration_sec):
        end_time = time.time() + duration_sec
        while time.time() < end_time:
            try:
                scroll_down = random.random() < 0.80
                x_start = random.uniform(vp["width"] * 0.12, vp["width"] * 0.88)
                swipe_len = random.uniform(0.15, 0.58) * vp["height"]

                if scroll_down:
                    y_start = random.uniform(vp["height"] * 0.50, vp["height"] * 0.88)
                    y_end = max(vp["height"] * 0.05, y_start - swipe_len)
                else:
                    y_start = random.uniform(vp["height"] * 0.12, vp["height"] * 0.50)
                    y_end = min(vp["height"] * 0.95, y_start + swipe_len)

                x_drift = (
                    random.choice([-1, 1]) * random.uniform(50, 140)
                    if random.random() < 0.30
                    else random.uniform(-55, 55)
                )

                flick = random.random() < 0.30
                total_duration = random.uniform(0.12, 0.35) if flick else random.uniform(0.40, 1.15)
                steps = random.randint(10, 24)

                await cdp.send("Input.dispatchTouchEvent", {
                    "type": "touchStart",
                    "touchPoints": [{"x": x_start, "y": y_start}]
                })

                ctrl_x = x_start + x_drift * 0.5 + random.uniform(-35, 35)
                ctrl_y = (y_start + y_end) / 2 + random.uniform(-55, 55)

                for s in range(1, steps + 1):
                    t = s / steps
                    eased = max(0.0, min(1.0, t * t * (3 - 2 * t) + random.uniform(-0.015, 0.015)))
                    px = (
                        (1 - eased) ** 2 * x_start
                        + 2 * (1 - eased) * eased * ctrl_x
                        + eased ** 2 * (x_start + x_drift)
                        + random.uniform(-1.5, 1.5)
                    )
                    py = (
                        (1 - eased) ** 2 * y_start
                        + 2 * (1 - eased) * eased * ctrl_y
                        + eased ** 2 * y_end
                        + random.uniform(-1.5, 1.5)
                    )
                    speed_mult = 0.5 + 1.5 * (1 - (2 * t - 1) ** 2)
                    delay = ((total_duration / steps) / speed_mult) * random.uniform(0.75, 1.35)

                    await cdp.send("Input.dispatchTouchEvent", {
                        "type": "touchMove",
                        "touchPoints": [{"x": px, "y": py}]
                    })
                    await asyncio.sleep(delay)

                await cdp.send("Input.dispatchTouchEvent", {
                    "type": "touchEnd",
                    "touchPoints": []
                })
                await asyncio.sleep(random.uniform(0.4, 1.4))

                if random.random() < 0.15:
                    await asyncio.sleep(random.uniform(0.3, 0.7))
                    adj_x = random.uniform(vp["width"] * 0.25, vp["width"] * 0.75)
                    adj_start = random.uniform(vp["height"] * 0.55, vp["height"] * 0.75)
                    adj_delta = random.uniform(40, 100) * (1 if scroll_down else -1)
                    adj_end = max(0, min(vp["height"], adj_start + adj_delta))
                    await cdp.send("Input.dispatchTouchEvent", {
                        "type": "touchStart",
                        "touchPoints": [{"x": adj_x, "y": adj_start}]
                    })
                    await asyncio.sleep(random.uniform(0.03, 0.07))
                    await cdp.send("Input.dispatchTouchEvent", {
                        "type": "touchMove",
                        "touchPoints": [{"x": adj_x + random.uniform(-15, 15), "y": adj_end}]
                    })
                    await asyncio.sleep(random.uniform(0.04, 0.10))
                    await cdp.send("Input.dispatchTouchEvent", {
                        "type": "touchEnd",
                        "touchPoints": []
                    })
            except Exception:
                await page.evaluate("window.scrollBy({top: 300, behavior: 'smooth'})")

            rem = end_time - time.time()
            if rem <= 0:
                break
            await asyncio.sleep(min(rem, random.uniform(1.2, 3.8)))

    @staticmethod
    async def mobile_click_link(cdp, page, tag, clicked_hrefs):
        try:
            links = await page.locator(f"a[href*='{TARGET_DOMAIN}']").all()
            valid = []
            current_url = page.url.rstrip("/")
            for link in links[:40]:
                href = await link.get_attribute("href")
                if not href or href.rstrip("/") == current_url or "#" in href or href in clicked_hrefs:
                    continue
                try:
                    if await link.is_visible():
                        box = await link.bounding_box()
                        if box and box["width"] > 20 and box["height"] > 10:
                            valid.append((link, href))
                except Exception:
                    continue
            if not valid:
                return False

            chosen_link, href = random.choice(valid)
            try:
                abs_y = await chosen_link.evaluate("el => el.getBoundingClientRect().top + window.scrollY")
                vp_h = page.viewport_size["height"] if page.viewport_size else 800
                target = abs_y - vp_h * random.uniform(0.20, 0.70) + random.uniform(-30, 30)
                current = await page.evaluate("window.scrollY")
                delta = target - current
                if abs(delta) > 25:
                    steps = random.randint(10, 22)
                    for s in range(1, steps + 1):
                        t = s / steps
                        eased = t * t * (3 - 2 * t)
                        await page.evaluate(f"window.scrollTo(0, {current + delta * eased})")
                        await asyncio.sleep(random.uniform(0.015, 0.045))
            except Exception:
                await chosen_link.scroll_into_view_if_needed()

            await asyncio.sleep(random.uniform(0.4, 1.2))
            box = await chosen_link.bounding_box()
            if not box:
                return False

            tap_x = box["x"] + box["width"] * random.uniform(0.25, 0.75) + random.uniform(-4, 4)
            tap_y = box["y"] + box["height"] * random.uniform(0.35, 0.65) + random.uniform(-4, 4)

            if random.random() < 0.40:
                await asyncio.sleep(random.uniform(0.15, 0.45))

            if cdp:
                await cdp.send("Input.dispatchTouchEvent", {
                    "type": "touchStart",
                    "touchPoints": [{"x": tap_x, "y": tap_y}]
                })
                await asyncio.sleep(random.uniform(0.04, 0.12))
                await cdp.send("Input.dispatchTouchEvent", {
                    "type": "touchEnd",
                    "touchPoints": []
                })
            else:
                await chosen_link.tap(position={"x": tap_x - box["x"], "y": tap_y - box["y"]})

            clicked_hrefs.add(href)
            print(f"{tag} 🖱️ Opened post: {href[:55]}")
            await page.wait_for_load_state("domcontentloaded", timeout=30000)
            await asyncio.sleep(random.uniform(2.0, 4.0))
            return True
        except Exception as e:
            print(f"{tag} Click error: {e}")
            return False

    @staticmethod
    async def desktop_click_link(page, tag, clicked_hrefs):
        try:
            links = await page.locator(f"a[href*='{TARGET_DOMAIN}']").all()
            valid = []
            current_url = page.url.rstrip("/")
            for link in links[:40]:
                href = await link.get_attribute("href")
                if not href or href.rstrip("/") == current_url or "#" in href or href in clicked_hrefs:
                    continue
                try:
                    if await link.is_visible():
                        box = await link.bounding_box()
                        if box and box["width"] > 20 and box["height"] > 10:
                            valid.append((link, href))
                except Exception:
                    continue
            if not valid:
                return False

            chosen_link, href = random.choice(valid)
            try:
                abs_y = await chosen_link.evaluate("el => el.getBoundingClientRect().top + window.scrollY")
                vp_h = page.viewport_size["height"] if page.viewport_size else 768
                landing = abs_y - vp_h * random.uniform(0.20, 0.70) + random.uniform(-30, 30)
                current = await page.evaluate("window.scrollY")
                delta = landing - current
                if abs(delta) > 25:
                    steps = random.randint(10, 22)
                    for s in range(1, steps + 1):
                        t = s / steps
                        eased = t * t * (3 - 2 * t)
                        await page.evaluate(f"window.scrollTo(0, {current + delta * eased})")
                        await asyncio.sleep(random.uniform(0.015, 0.045))
            except Exception:
                await chosen_link.scroll_into_view_if_needed()

            await asyncio.sleep(random.uniform(0.4, 1.2))
            box = await chosen_link.bounding_box()
            if not box:
                return False

            target_x = box["x"] + box["width"] * random.uniform(0.25, 0.75)
            target_y = box["y"] + box["height"] * random.uniform(0.35, 0.65)

            vp = page.viewport_size or {"width": 1366, "height": 768}
            start_x = random.uniform(60, vp["width"] - 60)
            start_y = random.uniform(80, vp["height"] - 80)

            await HumanBehavior.bezier_mouse_move(page, start_x, start_y, target_x, target_y)
            await asyncio.sleep(random.uniform(0.2, 0.7))

            if random.random() < 0.08:
                await page.mouse.move(
                    target_x + random.uniform(30, 80),
                    target_y + random.uniform(-20, 20)
                )
                await asyncio.sleep(random.uniform(0.3, 0.9))
                await HumanBehavior.bezier_mouse_move(
                    page, target_x + 50, target_y,
                    target_x + random.uniform(-3, 3),
                    target_y + random.uniform(-3, 3)
                )
                await asyncio.sleep(random.uniform(0.15, 0.35))

            await page.mouse.down()
            await asyncio.sleep(random.uniform(0.04, 0.12))
            await page.mouse.up()

            clicked_hrefs.add(href)
            print(f"{tag} 🖱️ Opened post: {href[:55]}")
            await page.wait_for_load_state("domcontentloaded", timeout=30000)
            await asyncio.sleep(random.uniform(2.0, 4.0))
            return True
        except Exception as e:
            print(f"{tag} Click error: {e}")
            return False


async def safe_navigate(page, url, tag, referer=None, is_mobile=False):
    """Zero-data local cross-site click referral."""
    try:
        if not referer:
            print(f"{tag} 🌐 Loading blog | Direct")
            await page.goto(url, timeout=80000, wait_until="domcontentloaded")
        else:
            print(f"{tag} 🌐 Cross-site click via {referer}")
            safe_url = url.replace('"', "&quot;")
            dummy_html = (
                "<!doctype html><html><head>"
                '<link rel="icon" href="data:,">'
                '<meta name="referrer" content="strict-origin-when-cross-origin">'
                "</head><body>"
                f'<a id="go" href="{safe_url}" style="display:inline-block;padding:24px;font-size:20px;">Continue</a>'
                "</body></html>"
            )

            async def _serve_ref(route):
                await route.fulfill(
                    status=200,
                    content_type="text/html; charset=utf-8",
                    body=dummy_html,
                )

            await page.route(referer, _serve_ref)
            try:
                await page.goto(referer, timeout=15000, wait_until="domcontentloaded")
                await asyncio.sleep(random.uniform(0.3, 0.9))
                link = page.locator("#go")
                if is_mobile:
                    await link.tap()
                else:
                    await link.click()
                await page.wait_for_url(
                    f"**{TARGET_DOMAIN}**",
                    timeout=80000,
                    wait_until="domcontentloaded",
                )
            finally:
                try:
                    await page.unroute(referer, _serve_ref)
                except Exception:
                    pass

        await asyncio.sleep(random.uniform(2.5, 5.0))
        content = await page.content()
        if any(x in content for x in ["Just a moment", "Attention Required", "cf-challenge"]):
            print(f"{tag} 🛑 Captcha detected! Closing tab.")
            return False
        return True
    except Exception as e:
        print(f"{tag} ❌ Nav Error: {e}")
        return False


async def run_tab_session(tab_id, manager):
    session_id = f"S-{uuid.uuid4().hex[:6]}"
    tag = f"[Tab-{tab_id} | {session_id}]"

    if random.random() < 0.5 and RESIDENTIAL_PROXIES:
        is_mobile_proxy = False
        country = random.choice(list(RESIDENTIAL_PROXIES.keys()))
        proxy_url = RESIDENTIAL_PROXIES[country]
        os_label = "WINDOWS"
    else:
        is_mobile_proxy = True
        country = random.choice(list(MOBILE_PROXIES.keys()))
        proxy_url = MOBILE_PROXIES[country]
        os_label = "ANDROID"

    proxy_config = build_proxy_config(proxy_url)
    if not proxy_config:
        print(f"{tag} ❌ Invalid proxy")
        return

    user_key = f"{country}_{'m' if is_mobile_proxy else 'd'}"
    user_pool = [f"{user_key}_{i}" for i in range(6)]
    returning = random.random() < 0.60
    if returning:
        free_users = [u for u in user_pool if u not in ACTIVE_USERS]
        if free_users:
            user_id = random.choice(free_users)
            ACTIVE_USERS.add(user_id)
        else:
            returning = False
            user_id = f"new_{uuid.uuid4().hex[:8]}"
    else:
        user_id = f"new_{uuid.uuid4().hex[:8]}"

    state_path = os.path.join(STORAGE_DIR, f"{user_id}.json")
    valid_state_path = _validate_state_file(state_path) if returning else None
    has_state = valid_state_path is not None

    context = None
    cdp = None
    popup_tasks = []

    try:
        browser = await manager.get_browser()
        fp = generate_fingerprint(country, is_mobile_proxy, browser.version, user_id)
        ref_name, ref_url = get_referral(fp["is_mobile"], is_returning=has_state)

        will_click_post = random.random() < INTERNAL_CLICK_CHANCE
        has_clicked_post = False

        label = f"returning:{user_id}" if has_state else ("returning-init" if returning else "new")
        print(
            f"{tag} 🚀 {country.upper()} | {os_label} | {fp['device_name']} ({fp['browser_name']} "
            f"v{browser.version.split('.')[0]}) | {ref_name} | {label} "
            f"| PostClick: {'YES' if will_click_post else 'NO'}"
        )

        # Geolocation permission pre-grant HATA DIYA gaya hai (natural 'prompt' state)
        ctx_kwargs = dict(
            user_agent=fp["user_agent"],
            viewport=fp["viewport"],
            screen=fp["screen"],
            device_scale_factor=fp["device_scale_factor"],
            is_mobile=fp["is_mobile"],
            has_touch=fp["has_touch"],
            timezone_id=fp["timezone_id"],
            locale=fp["locale"],
            extra_http_headers={
                "Accept-Language": fp["accept_lang"],
                **fp["client_hints"],
            },
            geolocation=fp["geolocation"],
            proxy=proxy_config,
        )
        if has_state:
            ctx_kwargs["storage_state"] = valid_state_path

        context = await browser.new_context(**ctx_kwargs)

        # Context-level protection (main page + click/ad se khulne wale har new tab par apply hoga)
        await context.route("**/*", _block_media_only)
        stealth_on_context = await _apply_stealth_context(context, fp, tag)
        await context.add_init_script(build_hardware_spoof_js(fp))

        page = await context.new_page()
        if not stealth_on_context:
            await _apply_stealth_page(page, tag)

        # Popup / new tab leak & RAM protection handler
        async def _handle_popup(new_page):
            try:
                if not stealth_on_context:
                    await _apply_stealth_page(new_page, tag)
                await asyncio.sleep(random.uniform(4.0, 9.0))
                if not new_page.is_closed():
                    await new_page.close()
            except Exception:
                pass

        context.on("page", lambda p: popup_tasks.append(asyncio.create_task(_handle_popup(p))))

        cdp = await context.new_cdp_session(page) if fp["is_mobile"] else None

        entry_url = f"https://{TARGET_DOMAIN}"
        if not await safe_navigate(page, entry_url, tag, referer=ref_url, is_mobile=fp["is_mobile"]):
            return

        duration = random.randint(MIN_DURATION, MAX_DURATION)
        print(f"{tag} ⏱️ Reading for {duration}s")

        now = time.time()
        loop_end = now + duration
        click_trigger_time = now + random.uniform(duration * 0.28, duration * 0.65)

        vp = fp["viewport"]
        current_x = random.randint(80, vp["width"] - 80)
        current_y = random.randint(100, 300)
        clicked_hrefs = set()

        while time.time() < loop_end:
            rem = loop_end - time.time()
            if rem <= 1.0:
                break

            step_sec = min(rem, random.uniform(3.5, 8.0))
            if fp["is_mobile"]:
                await HumanBehavior.mobile_touch_swipe(cdp, page, vp, step_sec)
            else:
                await HumanBehavior.desktop_scroll(page, step_sec)

                # Natural mouse hover on visible heading/paragraph/link
                if random.random() < 0.45:
                    current_x, current_y = await HumanBehavior.desktop_hover_element(
                        page, current_x, current_y
                    )
                elif random.random() < 0.55:
                    dx = max(60, min(vp["width"] - 60, current_x + random.randint(-140, 140)))
                    dy = max(80, min(vp["height"] - 80, current_y + random.randint(-90, 90)))
                    await HumanBehavior.bezier_mouse_move(page, current_x, current_y, dx, dy)
                    current_x, current_y = dx, dy

                # Occasional natural text highlight & deselect while reading
                if random.random() < 0.10:
                    try:
                        sx = random.uniform(150, vp["width"] - 250)
                        sy = random.uniform(200, vp["height"] - 150)
                        await HumanBehavior.bezier_mouse_move(page, current_x, current_y, sx, sy)
                        await page.mouse.down()
                        ex = sx + random.uniform(70, 190)
                        ey = sy + random.uniform(5, 28)
                        await page.mouse.move(ex, ey, steps=random.randint(8, 16))
                        await asyncio.sleep(random.uniform(0.3, 0.8))
                        await page.mouse.up()
                        await asyncio.sleep(random.uniform(0.5, 1.3))
                        await page.mouse.click(ex + random.uniform(10, 25), ey)
                        current_x, current_y = ex, ey
                    except Exception:
                        pass

            if will_click_post and not has_clicked_post and time.time() >= click_trigger_time:
                if fp["is_mobile"]:
                    ok = await HumanBehavior.mobile_click_link(cdp, page, tag, clicked_hrefs)
                else:
                    ok = await HumanBehavior.desktop_click_link(page, tag, clicked_hrefs)
                if ok:
                    has_clicked_post = True

            rem_after = loop_end - time.time()
            if rem_after > 0.5:
                # Natural reading pause
                await asyncio.sleep(min(rem_after, random.uniform(1.5, 4.2)))

        print(f"{tag} ✅ Tab finished cleanly.")
    except Exception as e:
        print(f"{tag} [!] Error: {e}")
    finally:
        for t in popup_tasks:
            if not t.done():
                t.cancel()
        if cdp:
            try:
                await cdp.detach()
            except Exception:
                pass
        if context:
            if returning:
                try:
                    tmp = state_path + ".tmp"
                    await context.storage_state(path=tmp)
                    os.replace(tmp, state_path)
                except Exception:
                    try:
                        os.remove(state_path + ".tmp")
                    except OSError:
                        pass
            try:
                await context.close()
            except Exception:
                pass
        if returning:
            ACTIVE_USERS.discard(user_id)


async def tab_worker(tab_id, manager):
    await asyncio.sleep((tab_id - 1) * random.uniform(2.0, 4.0))
    while True:
        await run_tab_session(tab_id, manager)
        await asyncio.sleep(random.uniform(1.5, 4.5))


async def main():
    print(
        f"🔥 Stealth Multi-Tab Engine ({MAX_TABS} tabs | {MIN_DURATION}-{MAX_DURATION}s | "
        f"{int(INTERNAL_CLICK_CHANCE * 100)}% Post Click)..."
    )
    async with async_playwright() as p:
        manager = SharedBrowserManager(p)
        try:
            workers = [asyncio.create_task(tab_worker(i, manager)) for i in range(1, MAX_TABS + 1)]
            await asyncio.gather(*workers)
        finally:
            await manager.close()


if __name__ == "__main__":
    asyncio.run(main())
