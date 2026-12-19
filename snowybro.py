import os
import sys
import threading
from urllib.parse import quote_plus

from PyQt6.QtCore import QStandardPaths, Qt, QUrl
from PyQt6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PyQt6.QtWebEngineCore import (
    QWebEngineCookieStore,
    QWebEnginePage,
    QWebEngineProfile,
    QWebEngineScript,
    QWebEngineSettings,
)
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import (
    QApplication,
    QDockWidget,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTabWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)


ALLOW_PASTING_JS = """
(() => {
  if (window.__snowyAllowPasteInstalled) return;
  window.__snowyAllowPasteInstalled = true;

  const unblockEvent = (e) => {
    if (e.type === 'paste' || e.type === 'beforepaste') {
      e.stopImmediatePropagation();
    }
  };

  for (const type of ['paste', 'beforepaste']) {
    window.addEventListener(type, unblockEvent, true);
    document.addEventListener(type, unblockEvent, true);
  }

  const cleanNode = (node) => {
    if (!node || node.nodeType !== 1) return;
    if (node.hasAttribute && node.hasAttribute('onpaste')) {
      node.removeAttribute('onpaste');
    }
    if (node.hasAttribute && node.hasAttribute('onbeforepaste')) {
      node.removeAttribute('onbeforepaste');
    }
  };

  const origAddEventListener = EventTarget.prototype.addEventListener;
  EventTarget.prototype.addEventListener = function(type, listener, options) {
    if (type === 'paste' || type === 'beforepaste') {
      return;
    }
    return origAddEventListener.call(this, type, listener, options);
  };

  const observer = new MutationObserver((mutations) => {
    for (const m of mutations) {
      if (m.type === 'attributes') {
        cleanNode(m.target);
      } else if (m.addedNodes) {
        for (const n of m.addedNodes) cleanNode(n);
      }
    }
  });

  const startObserver = () => {
    if (!document.documentElement) return;
    cleanNode(document.documentElement);
    observer.observe(document.documentElement, {
      subtree: true,
      childList: true,
      attributes: true,
      attributeFilter: ['onpaste', 'onbeforepaste'],
    });
  };

  if (document.documentElement) {
    startObserver();
  } else {
    window.addEventListener('DOMContentLoaded', startObserver, { once: true });
  }
})();
"""


def sanitize_filename(name: str, fallback: str = "download") -> str:
    cleaned = os.path.basename((name or "").strip())
    return cleaned if cleaned else fallback


def install_fd2_filter(blocked_substrings):
    """Redirect native fd=2 through a pipe so blocked lines never reach the terminal."""
    read_fd, write_fd = os.pipe()
    real_stderr_fd = os.dup(2)
    os.dup2(write_fd, 2)
    os.close(write_fd)

    def _reader():
        buf = b""
        with os.fdopen(read_fd, "rb", closefd=True) as pipe, os.fdopen(
            real_stderr_fd, "wb", closefd=True
        ) as out:
            while True:
                chunk = pipe.read(4096)
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    text = line.decode("utf-8", errors="replace")
                    if not any(s in text for s in blocked_substrings):
                        out.write(line + b"\n")
                        out.flush()
            if buf:
                text = buf.decode("utf-8", errors="replace")
                if not any(s in text for s in blocked_substrings):
                    out.write(buf)
                    out.flush()

    t = threading.Thread(target=_reader, daemon=True)
    t.start()


class FilteredStderr:
    """Suppresses harmless Chromium DevTools Autofill.enable console noise."""

    def __init__(self, stream, blocked_substrings=()):
        self._stream = stream
        self._blocked = tuple(blocked_substrings)

    def write(self, msg):
        if any(s in msg for s in self._blocked):
            return
        self._stream.write(msg)

    def flush(self):
        self._stream.flush()


# -----------------------------------
# Safe Browser Page
# -----------------------------------
class BrowserPage(QWebEnginePage):
    def __init__(self, controller, profile, parent=None):
        super().__init__(profile, parent)
        self.controller = controller
        self.featurePermissionRequested.connect(self.on_feature_permission)

    def on_feature_permission(self, security_origin, feature):
        self.setFeaturePermission(
            security_origin,
            feature,
            QWebEnginePage.PermissionPolicy.PermissionGrantedByUser,
        )

    def createWindow(self, _type):
        # Prevent popup tabs/windows
        return None


# -----------------------------------
# Browser Tab
# -----------------------------------
class Tab:
    def __init__(
        self,
        controller,
        profile,
        devtools_profile,
        url="https://www.google.com",
    ):
        self.controller = controller
        self.profile = profile
        self.devtools_profile = devtools_profile

        self.container = QWidget()
        self.layout = QVBoxLayout(self.container)
        self.layout.setContentsMargins(0, 0, 0, 0)

        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.layout.addWidget(self.splitter)

        # Main browser view using the persistent profile
        self.view = QWebEngineView()
        self.page = BrowserPage(controller, profile, self.view)
        self.view.setPage(self.page)
        self.view.setUrl(QUrl(url))
        self.splitter.addWidget(self.view)

        # DevTools view (owned by QWebEngineView; page created lazily on toggle)
        self.devtools_view = QWebEngineView()
        self.devtools_view.setPage(
            QWebEnginePage(self.devtools_profile, self.devtools_view)
        )
        self.devtools_view.hide()
        self.splitter.addWidget(self.devtools_view)

        self.splitter.setCollapsible(0, False)
        self.splitter.setCollapsible(1, True)
        self.splitter.setSizes([700, 0])

        self.devtools_visible = False
        self._devtools_attached = False

    def toggle_devtools(self):
        if self.devtools_visible:
            self.devtools_view.hide()
            self.splitter.setSizes([1, 0])
            self.devtools_visible = False
        else:
            if not self._devtools_attached:
                self.page.setDevToolsPage(self.devtools_view.page())
                self._devtools_attached = True
            self.devtools_view.show()
            self.splitter.setSizes([500, 300])
            self.devtools_visible = True

    def cleanup(self):
        self.page.setDevToolsPage(None)
        self.devtools_view.deleteLater()
        self.page.deleteLater()
        self.container.deleteLater()


# -----------------------------------
# Main Browser
# -----------------------------------
class SnowyBrowser(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("SnowyBrowser")
        self.resize(1400, 900)

        self.tabs = []
        self.active_tab = None
        self.download_items = {}
        self._closing_tab = False
        self._clearing_data = False

        self.profile = self.create_persistent_profile()
        self.devtools_profile = QWebEngineProfile("SnowyDevToolsProfile", self)

        self.build_ui()
        self.setup_download_manager()

        # Start with ONE tab
        self.create_new_tab()

    # -----------------------------------
    # Persistent Profile + Boot Scripts
    # -----------------------------------
    def install_allow_pasting_script(self, profile: QWebEngineProfile):
        script = QWebEngineScript()
        script.setName("SnowyAllowPasting")
        script.setSourceCode(ALLOW_PASTING_JS)
        script.setInjectionPoint(
            QWebEngineScript.InjectionPoint.DocumentCreation
        )
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
        script.setRunsOnSubFrames(True)

        scripts = profile.scripts()
        for existing_script in scripts.toList():
            if existing_script.name() == "SnowyAllowPasting":
                scripts.remove(existing_script)
        scripts.insert(script)

    def create_persistent_profile(self) -> QWebEngineProfile:
        base_dir = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.AppDataLocation
        )
        if not base_dir:
            base_dir = os.path.join(os.path.expanduser("~"), ".snowybrowser")

        storage_path = os.path.join(base_dir, "SnowyProfile")
        cache_path = os.path.join(base_dir, "SnowyCache")
        os.makedirs(storage_path, exist_ok=True)
        os.makedirs(cache_path, exist_ok=True)

        profile = QWebEngineProfile("SnowyPersistentProfile", self)
        profile.setPersistentStoragePath(storage_path)
        profile.setCachePath(cache_path)
        profile.setPersistentCookiesPolicy(
            QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies
        )
        profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.DiskHttpCache)

        settings = profile.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled, True)
        settings.setAttribute(QWebEngineSettings.WebAttribute.PluginsEnabled, True)
        settings.setAttribute(
            QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True
        )
        settings.setAttribute(
            QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True
        )

        self.install_allow_pasting_script(profile)

        return profile

    # -----------------------------------
    # UI
    # -----------------------------------
    def build_ui(self):
        self.starting_up = True

        self.tab_widget = QTabWidget()
        self.tab_widget.setTabsClosable(True)
        self.tab_widget.tabCloseRequested.connect(self.close_tab)
        self.tab_widget.currentChanged.connect(self.on_tab_changed)
        self.setCentralWidget(self.tab_widget)

        toolbar = QToolBar()
        self.addToolBar(toolbar)

        self.back_btn = QPushButton("←")
        self.forward_btn = QPushButton("→")
        self.reload_btn = QPushButton("⟳")
        self.downloads_btn = QPushButton("↓")
        self.devtools_btn = QPushButton("🛠")
        self.clear_data_btn = QPushButton("Clear Site Data")
        self.url_bar = QLineEdit()

        toolbar.addWidget(self.back_btn)
        toolbar.addWidget(self.forward_btn)
        toolbar.addWidget(self.reload_btn)
        toolbar.addWidget(self.downloads_btn)
        toolbar.addWidget(self.devtools_btn)
        toolbar.addWidget(self.clear_data_btn)
        toolbar.addWidget(self.url_bar)

        self.back_btn.clicked.connect(self.go_back)
        self.forward_btn.clicked.connect(self.go_forward)
        self.reload_btn.clicked.connect(self.reload_page)
        self.downloads_btn.clicked.connect(self.toggle_downloads)
        self.devtools_btn.clicked.connect(self.toggle_devtools)
        self.clear_data_btn.clicked.connect(self.confirm_clear_site_data)
        self.url_bar.returnPressed.connect(self.navigate)

        # "+" Tab
        self.plus_widget = QWidget()
        plus_index = self.tab_widget.addTab(self.plus_widget, "+")
        self.tab_widget.tabBar().setTabButton(
            plus_index,
            self.tab_widget.tabBar().ButtonPosition.RightSide,
            None,
        )

        # F12 DevTools shortcut
        self.devtools_shortcut = QShortcut(QKeySequence("F12"), self)
        self.devtools_shortcut.activated.connect(self.toggle_devtools)

        self.starting_up = False

    # -----------------------------------
    # Clear Cookies & Site Data
    # -----------------------------------
    def confirm_clear_site_data(self):
        if self._clearing_data:
            return

        reply = QMessageBox.question(
            self,
            "Clear Site Data & Cookies",
            "Clear all cookies, cache, local storage, and site data for this profile?\n"
            "You will be signed out of websites.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.clear_all_site_data()

    def clear_all_site_data(self):
        self._clearing_data = True
        self.clear_data_btn.setEnabled(False)
        self.clear_data_btn.setText("Clearing...")

        cookie_store: QWebEngineCookieStore = self.profile.cookieStore()
        cookie_store.deleteAllCookies()

        self.profile.clearHttpCache()
        self.profile.clearAllVisitedLinks()

        if hasattr(self.profile, "clearHttpAuthCache"):
            self.profile.clearHttpAuthCache()

        self._clearing_data = False
        self.clear_data_btn.setEnabled(True)
        self.clear_data_btn.setText("Clear Site Data")

        if self.active_tab:
            self.active_tab.view.reload()

    # -----------------------------------
    # Downloads
    # -----------------------------------
    def setup_download_manager(self):
        self.download_dock = QDockWidget("Downloads", self)
        self.download_list = QListWidget()
        self.download_dock.setWidget(self.download_list)
        self.addDockWidget(
            Qt.DockWidgetArea.BottomDockWidgetArea,
            self.download_dock,
        )
        self.download_dock.hide()

        self.profile.downloadRequested.connect(self.handle_download)

    def toggle_downloads(self):
        if self.download_dock.isVisible():
            self.download_dock.hide()
        else:
            self.download_dock.show()

    def handle_download(self, download):
        downloads_path = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DownloadLocation
        ) or os.path.join(os.path.expanduser("~"), "Downloads")
        os.makedirs(downloads_path, exist_ok=True)

        filename = sanitize_filename(download.downloadFileName())
        save_path = os.path.join(downloads_path, filename)

        download.setDownloadDirectory(downloads_path)
        download.setDownloadFileName(filename)

        item_widget = QWidget()
        layout = QHBoxLayout(item_widget)
        layout.setContentsMargins(5, 2, 5, 2)

        label = QLabel(f"{filename} - 0%")
        action_btn = QPushButton("Cancel")

        layout.addWidget(label)
        layout.addStretch()
        layout.addWidget(action_btn)

        item = QListWidgetItem()
        self.download_list.addItem(item)
        self.download_list.setItemWidget(item, item_widget)
        item.setSizeHint(item_widget.sizeHint())

        entry = {
            "request": download,
            "path": save_path,
            "filename": filename,
            "status": "downloading",
            "label": label,
            "button": action_btn,
            "item": item,
        }
        self.download_items[download] = entry

        action_btn.clicked.connect(
            lambda _checked=False, d=download: self.on_download_action(d)
        )
        download.receivedBytesChanged.connect(
            lambda d=download: self.update_download_progress(d)
        )
        download.isFinishedChanged.connect(
            lambda d=download: self.finish_download(d)
        )

        download.accept()
        self.download_dock.show()

    def on_download_action(self, download):
        data = self.download_items.get(download)
        if not data:
            return

        if data["status"] == "downloading":
            download.cancel()
            data["status"] = "cancelled"
            data["label"].setText(f"✕ {data['filename']} (Cancelled)")
            data["button"].hide()
        elif data["status"] == "finished":
            self.open_download(download)

    def update_download_progress(self, download):
        data = self.download_items.get(download)
        if not data or data["status"] != "downloading":
            return

        received = download.receivedBytes()
        total = download.totalBytes()
        filename = sanitize_filename(download.downloadFileName(), data["filename"])
        data["filename"] = filename

        percent = int((received / total) * 100) if total > 0 else 0
        data["label"].setText(f"{filename} - {percent}%")

    def finish_download(self, download):
        data = self.download_items.get(download)
        if not data:
            return

        filename = sanitize_filename(download.downloadFileName(), data["filename"])
        data["filename"] = filename
        state_name = download.state().name

        if state_name == "DownloadCompleted":
            data["status"] = "finished"
            data["label"].setText(f"✓ {filename}")
            data["button"].setText("Open")
            data["button"].show()
        elif state_name == "DownloadCancelled":
            data["status"] = "cancelled"
            data["label"].setText(f"✕ {filename}")
            data["button"].hide()
        else:
            data["status"] = "failed"
            data["label"].setText(f"! {filename} ({state_name})")
            data["button"].hide()

    def open_download(self, download):
        data = self.download_items.get(download)
        if not data:
            return
        path = data["path"]
        if os.path.exists(path):
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    # -----------------------------------
    # Tabs
    # -----------------------------------
    def create_new_tab(self, url="https://www.google.com"):
        tab = Tab(self, self.profile, self.devtools_profile, url)
        self.tabs.append(tab)

        insert_index = self.tab_widget.count() - 1
        self.tab_widget.insertTab(insert_index, tab.container, "New Tab")

        self._closing_tab = True
        self.tab_widget.setCurrentWidget(tab.container)
        self._closing_tab = False

        self.active_tab = tab
        self.url_bar.setText(url)

        tab.view.urlChanged.connect(lambda qurl, t=tab: self.sync_url(qurl, t))
        tab.view.titleChanged.connect(
            lambda title, t=tab: self.update_tab_title(t, title)
        )
        return tab

    def get_tab(self, widget):
        for tab in self.tabs:
            if tab.container == widget:
                return tab
        return None

    def on_tab_changed(self, index):
        if self.starting_up or self._closing_tab:
            return

        widget = self.tab_widget.widget(index)
        if widget == self.plus_widget:
            self.create_new_tab()
            return

        tab = self.get_tab(widget)
        if tab:
            self.active_tab = tab
            self.url_bar.setText(tab.view.url().toString())

    def close_tab(self, index):
        widget = self.tab_widget.widget(index)
        if widget == self.plus_widget:
            return

        tab = self.get_tab(widget)
        if not tab:
            return

        was_active = self.tab_widget.currentIndex() == index
        self.tabs.remove(tab)

        self._closing_tab = True
        self.tab_widget.removeTab(index)
        self._closing_tab = False

        tab.cleanup()

        if len(self.tabs) == 0:
            self.create_new_tab("about:blank")
            return

        if was_active:
            new_index = min(index, len(self.tabs) - 1)
            next_tab = self.tabs[new_index]
            self.active_tab = next_tab
            self.tab_widget.setCurrentWidget(next_tab.container)
            self.url_bar.setText(next_tab.view.url().toString())

    # -----------------------------------
    # Navigation
    # -----------------------------------
    def navigate(self):
        if not self.active_tab:
            return

        raw = self.url_bar.text().strip()
        if not raw:
            return

        if "://" in raw or raw.startswith(("about:", "data:", "file:")):
            qurl = QUrl(raw)
        elif " " in raw or "." not in raw:
            qurl = QUrl(f"https://www.google.com/search?q={quote_plus(raw)}")
        else:
            qurl = QUrl("https://" + raw)

        self.active_tab.view.setUrl(qurl)

    def sync_url(self, url, tab):
        if tab == self.active_tab:
            self.url_bar.setText(url.toString())

    def update_tab_title(self, tab, title):
        index = self.tab_widget.indexOf(tab.container)
        if index != -1:
            self.tab_widget.setTabText(index, title[:20] or "New Tab")

    def toggle_devtools(self):
        if self.active_tab:
            self.active_tab.toggle_devtools()

    def go_back(self):
        if self.active_tab:
            self.active_tab.view.back()

    def go_forward(self):
        if self.active_tab:
            self.active_tab.view.forward()

    def reload_page(self):
        if self.active_tab:
            self.active_tab.view.reload()


def build_chromium_flags() -> str:
    flags = [
        "--disable-blink-features=AutomationControlled",
        "--disable-features=AutofillServerCommunication,Autofill",
    ]
    existing = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "").strip()
    if existing:
        return f"{existing} {' '.join(flags)}"
    return " ".join(flags)


def main():
    blocked = (
        "Request Autofill.enable failed",
        "Request Storage.getStorageKeyForFrame failed",
    )
    install_fd2_filter(blocked)

    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = build_chromium_flags()
    os.environ.setdefault(
        "QT_LOGGING_RULES",
        "qt.webenginecontext.debug=false;js.info=false",
    )
    sys.stderr = FilteredStderr(sys.stderr, blocked)

    app = QApplication(sys.argv)
    browser = SnowyBrowser()
    browser.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()