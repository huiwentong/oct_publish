"""
Page 3 - Task selection.
"""
from qtpy.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QListWidget, QListWidgetItem,
)
from qtpy.QtCore import Qt, Signal, QSize, QPropertyAnimation, QTimer, QUrl
from qtpy.QtGui import QCursor, QPixmap, QPixmapCache
from qtpy.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from publish_gui.ui.theme import Color, font_header
from publish_core.database.entity import SGEntity, get_entity_tasks


class TaskThumbnailPopup(QLabel):
    """One non-interactive preview shared by the rows in a task list."""

    def __init__(self, parent):
        super().__init__(parent, Qt.WindowType.ToolTip | Qt.WindowType.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setStyleSheet(f"background: {Color.BG_CARD}; border: 1px solid {Color.BORDER}; padding: 4px;")
        self._row = None
        self._reply = None
        self._network = QNetworkAccessManager(self)
        self._network.finished.connect(self._loaded)
        self._delay = QTimer(self)
        self._delay.setSingleShot(True)
        self._delay.timeout.connect(self._load)
        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(140)
        self._fade.finished.connect(self._finish_fade)
        if isinstance(parent, QListWidget):
            parent.verticalScrollBar().valueChanged.connect(self._on_scroll)

    def _on_scroll(self):
        # Scrolling can move a different row under a stationary cursor without a leave event.
        task_list = self.parentWidget()
        viewport = task_list.viewport()
        pos = viewport.mapFromGlobal(QCursor.pos())
        item = task_list.itemAt(pos) if viewport.rect().contains(pos) else None
        self.preview(task_list.itemWidget(item) if item is not None else None)

    def preview(self, row):
        if row is self._row:
            return
        if self._row is not None:
            self.dismiss(self._row)
        if row is None or not row.task.get("image"):
            return
        self._row = row
        self._delay.start(160)

    def dismiss(self, row):
        if row is not self._row:
            return
        self._row = None
        self._delay.stop()
        if self._reply is not None:
            reply, self._reply = self._reply, None
            reply.abort()
        if self.isVisible():
            self._animate(0.0)

    def _load(self):
        url = self._row.task["image"]
        self._cache_key = "task-thumbnail:" + url
        cached = QPixmapCache.find(self._cache_key)
        if cached is not None:
            self._display(cached)
            return
        self._reply = self._network.get(QNetworkRequest(QUrl(url)))

    def _loaded(self, reply):
        reply.deleteLater()
        if reply is not self._reply:
            return
        self._reply = None
        if self._row is None or reply.error() != QNetworkReply.NetworkError.NoError:
            return
        pixmap = QPixmap()
        if not pixmap.loadFromData(reply.readAll()):
            return
        pixmap = pixmap.scaled(320, 220, Qt.AspectRatioMode.KeepAspectRatio,
                               Qt.TransformationMode.SmoothTransformation)
        QPixmapCache.insert(self._cache_key, pixmap)
        self._display(pixmap)

    def _display(self, pixmap):
        cursor = QCursor.pos()
        if not self._row.visibleRegion().contains(self._row.mapFromGlobal(cursor)):
            return
        self.setPixmap(pixmap)
        self.adjustSize()
        screen = QApplication.screenAt(cursor) or self._row.screen()
        bounds = screen.availableGeometry()
        x = min(cursor.x() + 12, bounds.right() - self.width() + 1)
        y = self._row.mapToGlobal(self._row.rect().bottomLeft()).y() + 8
        if y + self.height() > bounds.bottom() + 1:
            y = self._row.mapToGlobal(self._row.rect().topLeft()).y() - self.height() - 8
        self.move(max(bounds.left(), x), max(bounds.top(), y))
        self.setWindowOpacity(0.0)
        self.show()
        self._animate(1.0)

    def _animate(self, opacity):
        self._fade.stop()
        self._fade.setStartValue(self.windowOpacity())
        self._fade.setEndValue(opacity)
        self._fade.start()

    def _finish_fade(self):
        if self._fade.endValue() == 0.0:
            self.hide()


class TaskItemWidget(QWidget):
    def __init__(self, task:dict, parent=None, *, popup=None):
        super().__init__(parent)
        self._task = task
        self._popup = popup
        self.setFixedHeight(52)
        version = task['sg_last_version']
        background = "transparent" if version else "rgba(255, 110, 110, 55)"
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setStyleSheet(
            f"TaskItemWidget {{"
            f"  background: {background};"
            f"  border: none;"
            f"  border-bottom: 1px solid {Color.BORDER};"
            f"}}"
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 8, 16, 8)
        layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        name = QLabel(task['content'])
        name.setStyleSheet(
            f"color: {Color.TEXT_PRIMARY};"
            f"background: transparent;"
            f"font-weight: bold;"
            f"font-size: 11pt;"
        )
        layout.addWidget(name)


        entity_name = QLabel(task['entity']['name'])
        entity_name.setStyleSheet(
            f"color: {Color.TEXT_SECONDARY};"
            f"background: transparent;"
            f"border: 1px solid {Color.BORDER};"
            f"border-radius: 10px;"
            f"padding: 2px 10px;"
            f"font-size: 9pt;"
        )
        layout.addWidget(entity_name)

        layout.addStretch()
        lv_text = version['name'] if version else 'no published version'
        last_version = QLabel(lv_text)
        last_version.setStyleSheet(
            f"color: {Color.TEXT_SECONDARY};"
            f"background: transparent;"
            f"font-weight: bold;"
            f"font-size: 11pt;"
        )
        layout.addWidget(last_version)
        # layout.addStretch()

        step = QLabel(task['step']['name'])
        step.setStyleSheet(
            f"color: {Color.TEXT_SECONDARY};"
            f"background: transparent;"
            f"border: 1px solid {Color.BORDER};"
            f"border-radius: 10px;"
            f"padding: 2px 10px;"
            f"font-size: 9pt;"
        )
        layout.addWidget(step)

        badge = QLabel(f"  {task['sg_status_list']}  ")
        badge.setStyleSheet(
            f"color: {Color.TEXT_SECONDARY};"
            f"background: transparent;"
            f"border: 1px solid {Color.BORDER};"
            f"border-radius: 10px;"
            f"padding: 2px 10px;"
            f"font-size: 9pt;"
        )
        layout.addWidget(badge)

    def enterEvent(self, event):
        super().enterEvent(event)
        if self._popup is None:
            self._popup = TaskThumbnailPopup(self)
        self._popup.preview(self)

    def leaveEvent(self, event):
        if self._popup is not None:
            self._popup.dismiss(self)
        super().leaveEvent(event)

    def hideEvent(self, event):
        if self._popup is not None:
            self._popup.dismiss(self)
        super().hideEvent(event)

    @property
    def task(self):
        return self._task


class TaskSelectPage(QWidget):
    task_selected = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(48, 24, 48, 24)

        header = QLabel("Select a Task")
        header.setFont(font_header(18))
        header.setStyleSheet(f"color: {Color.TEXT_PRIMARY};")
        outer.addWidget(header)

        self._context_label = QLabel("")
        self._context_label.setStyleSheet(f"color: {Color.TEXT_MUTED}; font-size: 10pt;")
        outer.addWidget(self._context_label)
        outer.addSpacing(16)

        self._list = QListWidget()
        self._thumbnail = TaskThumbnailPopup(self._list)
        self._list.setStyleSheet(
            f"QListWidget {{"
            f"  background-color: {Color.BG_LIGHT};"
            f"  border: 1px solid {Color.BORDER};"
            f"  border-radius: 10px;"
            f"  padding: 4px;"
            f"}}"
            f"QListWidget::item {{"
            f"  border: none;"
            f"  padding: 0;"
            f"}}"
            f"QListWidget::item:selected {{"
            f"  background-color: {Color.ACCENT_DIM};"
            f"  border-radius: 8px;"
            f"}}"
        )
        # self._populate()
        self._list.itemClicked.connect(self._on_selection_changed)
        outer.addWidget(self._list)

        bottom = QHBoxLayout()
        self._selected_label = QLabel("")
        self._selected_label.setStyleSheet(f"color: {Color.TEXT_SECONDARY};")
        bottom.addWidget(self._selected_label)
        bottom.addStretch()

        self._back_btn = QPushButton("<- Back")
        self._back_btn.setObjectName("ghost")
        self._back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        bottom.addWidget(self._back_btn)

        self._next_btn = QPushButton("Continue to Check ->")
        self._next_btn.setObjectName("accent")
        self._next_btn.setEnabled(False)
        self._next_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._next_btn.clicked.connect(self._emit_selection)
        bottom.addWidget(self._next_btn)

        outer.addLayout(bottom)

        self._selected = None
        # self._go_back = Signal()

    def _populate(self, entity:SGEntity):
        self._list.clear()
        for task in get_entity_tasks(entity):
            if task['content'] in ('model_low', 'rigging_low'):
                continue
            item = QListWidgetItem()
            widget = TaskItemWidget(task, popup=self._thumbnail)
            item.setSizeHint(QSize(0, 52))
            self._list.addItem(item)
            self._list.setItemWidget(item, widget)

    def _on_selection_changed(self, item):
        if item is None:
            self._selected = None
            self._next_btn.setEnabled(False)
            self._selected_label.setText("")
            return
        widget = self._list.itemWidget(item)
        self._selected = widget.task #type: ignore
        self._selected_label.setText(f"Selected: {widget.task['content']}") #type: ignore
        self._next_btn.setEnabled(True)
        self.task_selected.emit(self._selected)

    def _emit_selection(self):
        if self._selected:
            self.task_selected.emit(self._selected)

    def set_back_callback(self, cb):
        # self._go_back.connect(cb)
        self._back_btn.clicked.connect(cb)

    def set_context(self, project_name, entity_type):
        self._context_label.setText(f"Project: {project_name}  |  Entity: {entity_type}")
