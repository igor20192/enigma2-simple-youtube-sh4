# -*- coding: utf-8 -*-
import json
import os
import urllib
import urllib2
import ssl
import threading

from enigma import eServiceReference, eTimer
from Plugins.Plugin import PluginDescriptor
from Screens.Screen import Screen
from Screens.VirtualKeyBoard import VirtualKeyBoard
from Screens.MessageBox import MessageBox
from Components.ActionMap import ActionMap
from Components.MenuList import MenuList
from Components.Label import Label
from Components.ConfigList import ConfigListScreen
from Components.config import (
    config,
    configfile,
    ConfigSubsection,
    ConfigText,
    ConfigSelection,
    getConfigListEntry,
)
from Tools.LoadPixmap import LoadPixmap

DEFAULT_API_URL = "http://192.168.1.100:8088"
ICONS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons")
LOAD_MORE_ID = "__LOAD_MORE__"

# Configuration settings for the SimpleYouTube plugin
config.plugins.SimpleYouTube = ConfigSubsection()
config.plugins.SimpleYouTube.api_url = ConfigText(
    default=DEFAULT_API_URL, fixed_size=False
)
config.plugins.SimpleYouTube.player_type = ConfigSelection(
    default="4097",
    choices=[
        ("5002", "ExtePlayer3 (5002)"),
        ("4097", "GStreamer (4097)"),
    ],
)
config.plugins.SimpleYouTube.page_size = ConfigSelection(
    default="15",
    choices=[
        ("10", "10"),
        ("15", "15"),
        ("20", "20"),
        ("25", "25"),
    ],
)


def get_api_base_url():
    url = (config.plugins.SimpleYouTube.api_url.value or DEFAULT_API_URL).strip()
    if url and not url.startswith("http://") and not url.startswith("https://"):
        url = "http://" + url
    return url.rstrip("/")


def http_get_json(url, timeout=15):
    ctx = ssl._create_unverified_context()
    req = urllib2.Request(url, headers={"User-Agent": "Enigma2-SimpleYouTube/1.3"})
    resp = urllib2.urlopen(req, timeout=timeout, context=ctx)
    raw = resp.read()
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", "ignore")
    return json.loads(raw)


class SimpleYouTubeSetupScreen(ConfigListScreen, Screen):
    skin = """
    <screen name="SimpleYouTubeSetupScreen" position="center,center" size="920,460" title="Simple YouTube - Settings">
        <widget name="config" position="20,20" size="880,260" itemHeight="36" scrollbarMode="showOnDemand" />
        <widget name="hint" position="20,295" size="880,85" font="Regular;20" foregroundColor="#00ffcc00" />
        <ePixmap pixmap="%(icons)s/key_red.png" position="20,405" size="24,24" alphatest="blend" />
        <eLabel text="Cancel" position="50,402" size="130,30" font="Regular;20" valign="center" transparent="1" />
        <ePixmap pixmap="%(icons)s/key_green.png" position="200,405" size="24,24" alphatest="blend" />
        <eLabel text="Save" position="230,402" size="130,30" font="Regular;20" valign="center" transparent="1" />
        <ePixmap pixmap="%(icons)s/key_yellow.png" position="380,405" size="24,24" alphatest="blend" />
        <eLabel text="Test Server" position="410,402" size="180,30" font="Regular;20" valign="center" transparent="1" />
        <ePixmap pixmap="%(icons)s/key_ok.png" position="610,405" size="42,24" alphatest="blend" />
        <eLabel text="Edit URL" position="658,402" size="220,30" font="Regular;20" valign="center" transparent="1" />
    </screen>""" % {"icons": ICONS_DIR}

    def __init__(self, session):
        Screen.__init__(self, session)
        self.cfg_url = config.plugins.SimpleYouTube.api_url
        self.cfg_player = config.plugins.SimpleYouTube.player_type
        self.cfg_page = config.plugins.SimpleYouTube.page_size

        self.list = [
            getConfigListEntry("Bridge Server URL:", self.cfg_url),
            getConfigListEntry("Default Player:", self.cfg_player),
            getConfigListEntry("Videos per page:", self.cfg_page),
        ]
        ConfigListScreen.__init__(self, self.list, session=session)

        self["hint"] = Label(
            "Press OK on Bridge Server URL to open keyboard.\nPress YELLOW to test connection (/health)."
        )

        self["actions"] = ActionMap(
            ["SetupActions", "ColorActions"],
            {
                "ok": self.on_ok,
                "save": self.save_settings,
                "green": self.save_settings,
                "cancel": self.cancel_settings,
                "red": self.cancel_settings,
                "yellow": self.test_connection,
            },
            -2,
        )

    def on_ok(self):
        cur = self["config"].getCurrent()
        if cur and cur[1] is self.cfg_url:
            self.session.openWithCallback(
                self.on_url_entered,
                VirtualKeyBoard,
                title="Bridge Server URL (e.g. http://192.168.1.100:8088):",
                text=self.cfg_url.value,
            )

    def on_url_entered(self, new_url):
        if new_url is None:
            return
        if isinstance(new_url, unicode):
            new_url = new_url.encode("utf-8")
        new_url = new_url.strip()
        if (
            new_url
            and not new_url.startswith("http://")
            and not new_url.startswith("https://")
        ):
            new_url = "http://" + new_url
        self.cfg_url.value = new_url.rstrip("/")
        self["config"].invalidateCurrent()

    def test_connection(self):
        url = (self.cfg_url.value or "").strip()
        if url and not url.startswith("http://") and not url.startswith("https://"):
            url = "http://" + url
        url = url.rstrip("/")
        if not url:
            self["hint"].setText("Server URL is empty.")
            return

        self["hint"].setText("Testing %s/health ..." % url)
        try:
            data = http_get_json("%s/health" % url, timeout=6)
            if isinstance(data, dict) and data.get("status") == "ok":
                self["hint"].setText("OK! Server %s is reachable." % url)
            else:
                self["hint"].setText("Unexpected response from %s" % url)
        except Exception as e:
            self["hint"].setText("Connection failed: %s" % str(e))

    def save_settings(self):
        val = (self.cfg_url.value or DEFAULT_API_URL).strip()
        if val and not val.startswith("http://") and not val.startswith("https://"):
            val = "http://" + val
        self.cfg_url.value = val.rstrip("/")

        for item in self["config"].list:
            item[1].save()
        config.plugins.SimpleYouTube.save()
        configfile.save()
        self.close(True)

    def cancel_settings(self):
        for item in self["config"].list:
            item[1].cancel()
        self.close(False)


class SimpleYouTubeScreen(Screen):
    skin = """
    <screen name="SimpleYouTubeScreen" position="center,center" size="980,600" title="Simple YouTube (OpenPLi 5 SH4)">
        <widget name="query_lbl" position="20,12" size="940,30" font="Regular;22" foregroundColor="#00aaffff" />
        <widget name="status" position="20,44" size="940,34" font="Regular;22" foregroundColor="#00ffcc00" />
        <widget name="list" position="20,86" size="940,440" itemHeight="36" scrollbarMode="showOnDemand" />
        <ePixmap pixmap="%(icons)s/key_ok.png" position="20,549" size="42,24" alphatest="blend" />
        <eLabel text="Play" position="68,546" size="70,30" font="Regular;19" valign="center" transparent="1" />
        <ePixmap pixmap="%(icons)s/key_red.png" position="148,549" size="24,24" alphatest="blend" />
        <eLabel text="Search" position="178,546" size="90,30" font="Regular;19" valign="center" transparent="1" />
        <ePixmap pixmap="%(icons)s/key_green.png" position="278,549" size="24,24" alphatest="blend" />
        <eLabel text="Stop" position="308,546" size="70,30" font="Regular;19" valign="center" transparent="1" />
        <ePixmap pixmap="%(icons)s/key_yellow.png" position="388,549" size="24,24" alphatest="blend" />
        <eLabel text="Hide" position="418,546" size="75,30" font="Regular;19" valign="center" transparent="1" />
        <ePixmap pixmap="%(icons)s/key_blue.png" position="503,549" size="24,24" alphatest="blend" />
        <eLabel text="Player" position="533,546" size="85,30" font="Regular;19" valign="center" transparent="1" />
        <eLabel text="MENU: Settings" position="628,546" size="165,30" font="Regular;19" foregroundColor="#00aaffff" valign="center" transparent="1" />
        <ePixmap pixmap="%(icons)s/key_exit.png" position="803,549" size="52,24" alphatest="blend" />
        <eLabel text="Close" position="861,546" size="100,30" font="Regular;19" valign="center" transparent="1" />
    </screen>""" % {"icons": ICONS_DIR}

    def __init__(self, session):
        Screen.__init__(self, session)
        self.entries = []
        self.video_items = []
        self.service_type = int(config.plugins.SimpleYouTube.player_type.value)
        self.last_query = ""
        self.offset = 0
        self.has_more = False
        self.is_loading = False
        self._ui_queue = []

        self["query_lbl"] = Label("Server: %s" % get_api_base_url())
        self["status"] = Label("RED: Search | OK: Watch | MENU: Settings")
        self["list"] = MenuList([])

        self["actions"] = ActionMap(
            [
                "OkCancelActions",
                "ColorActions",
                "TextEntryActions",
                "ChannelSelectBaseActions",
                "MenuActions",
                "InfobarEPGActions",
            ],
            {
                "ok": self.on_ok,
                "cancel": self.on_exit,
                "red": self.open_search,
                "showVirtualKeyboard": self.open_search,
                "green": self.stop_playback,
                "yellow": self.toggle_visibility,
                "blue": self.toggle_player,
                "nextBouquet": self.load_more,
                "menu": self.open_settings,
                "showEventInfo": self.open_settings,
            },
            -1,
        )

        self.ui_timer = eTimer()
        self.ui_timer.callback.append(self._process_ui_queue)
        self.ui_timer.start(100)
        self.onClose.append(self._cleanup)

    def _cleanup(self):
        try:
            self.ui_timer.stop()
        except Exception:
            pass

    def call_in_ui(self, fn, *args, **kwargs):
        self._ui_queue.append((fn, args, kwargs))

    def _process_ui_queue(self):
        while self._ui_queue:
            fn, args, kwargs = self._ui_queue.pop(0)
            fn(*args, **kwargs)

    def open_settings(self):
        if not self.shown:
            self.show()
        self.session.openWithCallback(self.on_settings_closed, SimpleYouTubeSetupScreen)

    def on_settings_closed(self, saved):
        if saved:
            self.service_type = int(config.plugins.SimpleYouTube.player_type.value)
            self["query_lbl"].setText("Server: %s" % get_api_base_url())
            self["status"].setText("Settings saved.")

    def toggle_visibility(self):
        try:
            if self.shown:
                self.hide()
            else:
                self.show()
        except Exception:
            pass

    def stop_playback(self):
        try:
            self.session.nav.stopService()
            self["status"].setText("Playback stopped.")
            if not self.shown:
                self.show()
        except Exception as e:
            self["status"].setText("Error stopping playback: %s" % str(e))

    def on_exit(self):
        try:
            if not self.shown:
                self.show()
                return
        except Exception:
            pass
        self.close()

    def toggle_player(self):
        self.service_type = 4097 if self.service_type == 5002 else 5002
        config.plugins.SimpleYouTube.player_type.value = str(self.service_type)
        config.plugins.SimpleYouTube.player_type.save()
        name = "ExtePlayer3 (5002)" if self.service_type == 5002 else "GStreamer (4097)"
        self["status"].setText("Player: %s" % name)
        config.plugins.SimpleYouTube.save()
        configfile.save()

    def open_search(self):
        if not self.shown:
            self.show()
        self.session.openWithCallback(
            self.on_search_entered,
            VirtualKeyBoard,
            title="Search on YouTube:",
            text=self.last_query,
        )

    def on_search_entered(self, query):
        if not query:
            return
        if isinstance(query, unicode):
            query_utf8 = query.encode("utf-8")
        else:
            query_utf8 = query

        self.last_query = query_utf8
        self.offset = 0
        self.has_more = False
        self.video_items = []
        self.entries = []
        self["list"].setList([])

        self["query_lbl"].setText(
            "Query: %s | Server: %s" % (query_utf8, get_api_base_url())
        )
        self["status"].setText("Searching for videos...")
        self.is_loading = True
        threading.Thread(
            target=self._search_worker, args=(query_utf8, 0, False)
        ).start()

    def load_more(self):
        if self.is_loading or not self.last_query or not self.has_more:
            return
        self.is_loading = True
        self["status"].setText("Loading more videos (%d+)..." % len(self.video_items))
        threading.Thread(
            target=self._search_worker, args=(self.last_query, self.offset, True)
        ).start()

    def _search_worker(self, query_utf8, offset, append):
        try:
            page_size = int(config.plugins.SimpleYouTube.page_size.value)
            base_url = get_api_base_url()
            url = "%s/search?q=%s&offset=%d&limit=%d" % (
                base_url,
                urllib.quote_plus(query_utf8),
                offset,
                page_size,
            )
            data = http_get_json(url, timeout=20)

            if isinstance(data, dict):
                raw_items = data.get("items") or []
                has_more = bool(data.get("has_more"))
                total = data.get("total", 0)
            else:
                raw_items = data or []
                has_more = False
                total = len(raw_items)

            new_items = []
            for item in raw_items:
                vid = item.get("id", "")
                title = item.get("title", "No title")
                if isinstance(title, unicode):
                    title = title.encode("utf-8", "ignore")
                if vid:
                    new_items.append({"id": str(vid), "title": title})

            def update_ui():
                self.is_loading = False
                prev_count = len(self.video_items)

                if append:
                    existing_ids = set(x["id"] for x in self.video_items)
                    for it in new_items:
                        if it["id"] not in existing_ids:
                            self.video_items.append(it)
                            existing_ids.add(it["id"])
                else:
                    self.video_items = new_items

                self.offset = offset + len(new_items)
                self.has_more = has_more

                entries = []
                display_list = []
                for idx_num, it in enumerate(self.video_items, 1):
                    label = "%d. %s" % (idx_num, it["title"])
                    entries.append({"id": it["id"], "title": it["title"]})
                    display_list.append(label)

                if self.has_more:
                    entries.append({"id": LOAD_MORE_ID, "title": ">>> Load more..."})
                    display_list.append(">>> Load more...")

                self.entries = entries
                self["list"].setList(display_list)

                if append and prev_count < len(self.entries):
                    try:
                        self["list"].moveToIndex(prev_count)
                    except Exception:
                        pass

                status_txt = "Loaded: %d" % len(self.video_items)
                if total:
                    status_txt += " / %d" % total
                if self.has_more:
                    status_txt += " (OK on 'Load more' or CH+)"
                self["status"].setText(status_txt)

            self.call_in_ui(update_ui)
        except Exception as e:
            err = str(e)

            def on_err():
                self.is_loading = False
                self["status"].setText("Search error: %s" % err)

            self.call_in_ui(on_err)

    def on_ok(self):
        idx = self["list"].getSelectionIndex()
        if idx is None or idx < 0 or idx >= len(self.entries):
            return
        item = self.entries[idx]
        if item["id"] == LOAD_MORE_ID:
            self.load_more()
            return
        self.play_item(item)

    def play_item(self, item):
        self["status"].setText("Resolving stream: %s..." % item["title"])
        threading.Thread(target=self._resolve_and_play, args=(item,)).start()

    def _resolve_and_play(self, item):
        try:
            base_url = get_api_base_url()
            url = "%s/stream?id=%s" % (base_url, urllib.quote_plus(item["id"]))
            data = http_get_json(url, timeout=15)
            stream_url = data.get("url")
            if not stream_url:
                raise ValueError("Empty stream URL")

            if isinstance(stream_url, unicode):
                stream_url = stream_url.encode("utf-8")

            def start_playback():
                self["status"].setText("Playing: %s" % item["title"])
                ref = eServiceReference(self.service_type, 0, stream_url)
                ref.setName(item["title"])
                self.session.nav.playService(ref)
                try:
                    if self.shown:
                        self.hide()
                except Exception:
                    pass

            self.call_in_ui(start_playback)
        except Exception as e:
            err = str(e)
            self.call_in_ui(self["status"].setText, "Stream error: %s" % err)


def main(session, **kwargs):
    session.open(SimpleYouTubeScreen)


def Plugins(**kwargs):
    icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "plugin.png")
    icon = LoadPixmap(icon_path) if os.path.exists(icon_path) else None
    return [
        PluginDescriptor(
            name="Simple YouTube",
            description="YouTube client for OpenPLi 5 SH4",
            where=PluginDescriptor.WHERE_PLUGINMENU,
            icon=icon,
            fnc=main,
        )
    ]
