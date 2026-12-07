# -*- coding: utf-8 -*-
import time
import traceback
import importlib
import threading
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED


try:
    import maya.utils as maya_utils
except ImportError:
    maya_utils = None


def _load_qt():
    for name in ('Qt', 'qtpy', 'PySide6', 'PySide2'):
        try:
            binding = importlib.import_module(name)
            core = getattr(binding, 'QtCore', None) or importlib.import_module(name + '.QtCore')
            widgets = getattr(binding, 'QtWidgets', None) or importlib.import_module(name + '.QtWidgets')
            return core, widgets
        except ImportError:
            continue
    raise ImportError('排序弹窗需要 Qt，请安装 PySide6、PySide2 或配置 Qt.py / qtpy')


QtCore, QtWidgets = _load_qt()
PROGRESS_UPDATE_INTERVAL = 0.08
_standalone_app = None
_qt_invoker = None
_qt_invoker_lock = threading.Lock()


def _ensure_app():
    global _standalone_app
    app = get_app()
    if app is None:
        if QtCore.QCoreApplication.instance() is not None:
            raise RuntimeError('当前应用不是 QApplication，无法显示排序弹窗')
        if threading.current_thread() is not threading.main_thread():
            raise RuntimeError('请先在主线程创建 QApplication，再从后台线程调用排序弹窗')
        _standalone_app = QtWidgets.QApplication([])
        app = _standalone_app
    return app


def get_app():
    app = QtCore.QCoreApplication.instance()
    if isinstance(app, QtWidgets.QApplication):
        return app
    return None


def is_maya_main_thread():
    app = get_app()
    return app is not None and QtCore.QThread.currentThread() == app.thread()


class _QtMainThreadInvoker(QtCore.QObject):
    request = QtCore.Signal(object)

    def __init__(self, app):
        super(_QtMainThreadInvoker, self).__init__()
        self.moveToThread(app.thread())
        self.request.connect(self._invoke, QtCore.Qt.QueuedConnection)

    def _invoke(self, data):
        try:
            data['result'] = data['func']()
        except Exception as error:
            data['error'] = error
        finally:
            data['event'].set()


def run_in_qt_main_thread(func, *args, **kwargs):
    """使用 Qt 信号调度，不依赖 Maya；后台调用时主线程需运行 Qt 事件循环。"""
    global _qt_invoker
    app = get_app()
    if app is None:
        raise RuntimeError('请先在主线程创建 QApplication')
    if QtCore.QThread.currentThread() == app.thread():
        return func(*args, **kwargs)
    with _qt_invoker_lock:
        if _qt_invoker is None:
            _qt_invoker = _QtMainThreadInvoker(app)
    data = {'func': lambda: func(*args, **kwargs), 'result': None,
            'error': None, 'event': threading.Event()}
    _qt_invoker.request.emit(data)
    data['event'].wait()
    if data['error'] is not None:
        raise data['error']
    return data['result']


def run_in_maya_main_thread(func, *args, **kwargs):
    if is_maya_main_thread():
        return func(*args, **kwargs)

    if maya_utils is None:
        return run_in_qt_main_thread(func, *args, **kwargs)
    return maya_utils.executeInMainThreadWithResult(
        lambda: func(*args, **kwargs)
    )


class DialogInvoker(QtCore.QObject):

    request = QtCore.Signal(object)

    def __init__(self):
        super(DialogInvoker, self).__init__()
        self.moveToThread(QtWidgets.QApplication.instance().thread())
        self.request.connect(self._show, QtCore.Qt.QueuedConnection)
        self._dialogs = set()

    def _show(self, data):

        box = QtWidgets.QMessageBox(data["parent"])
        box.setWindowTitle(data["title"])
        # 消息太长时弹窗会超出屏幕，按钮点不到；正文只放前 30 行 / 1500 字，全文放到可滚动的详情里。
        # 有的检查把整个列表格式化成一行，单靠行数拦不住，所以字数也要限
        message = data["message"]
        lines = message.splitlines()
        if len(lines) > 30 or len(message) > 1500:
            preview = "\n".join(lines[:30])[:1500]
            box.setText(preview + "\n……内容过长，完整内容见 Show Details")
            box.setDetailedText(message)
        else:
            box.setText(message)

        # 关键：非模态
        box.setModal(False)
        box.setWindowModality(QtCore.Qt.NonModal)

        button_map = {}

        for text in data["buttons"]:
            btn = box.addButton(text, QtWidgets.QMessageBox.ActionRole)
            button_map[btn] = text

        self._dialogs.add(box)

        def clicked(button):
            data["result"] = button_map.get(button)
            self._dialogs.discard(box)
            data["event"].set()
            box.close()
            box.deleteLater()

        box.buttonClicked.connect(clicked)
        box.show()

_dialog = None


def message_dialog(title, message, buttons, parent=None):
    global _dialog

    if _dialog is None:
        _dialog = DialogInvoker()

    data = {
        "title": title,
        "message": message,
        "buttons": buttons,
        "parent": parent,
        "result": None,
        "event": threading.Event(),
    }

    _dialog.request.emit(data)

    # 等待的是 worker thread
    # Maya UI 不会被阻塞
    data["event"].wait()

    return data["result"]


class VariantOrderDialog(QtWidgets.QDialog):
    """拖拽或按钮调整变体顺序，从上到下依次合成。"""

    def __init__(self, variants, counts=None, parent=None):
        parent = parent if isinstance(parent, QtWidgets.QWidget) else None
        super(VariantOrderDialog, self).__init__(parent)
        self.setWindowTitle(u"设置预览变体合成顺序")
        self.resize(520, 360)
        self.setModal(False)
        self.setWindowModality(QtCore.Qt.NonModal)
        layout = QtWidgets.QVBoxLayout(self)
        label = QtWidgets.QLabel(u"从上到下依次合成。拖动变体，或选中后点击右侧按钮调整顺序。")
        label.setWordWrap(True)
        layout.addWidget(label)
        row = QtWidgets.QHBoxLayout()
        self.variant_list = QtWidgets.QListWidget()
        self.variant_list.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.variant_list.setDragDropMode(QtWidgets.QAbstractItemView.InternalMove)
        self.variant_list.setDefaultDropAction(QtCore.Qt.MoveAction)
        self.variant_list.setSpacing(4)
        for variant in variants:
            text = variant or u"默认（无变体名）"
            if counts:
                text += u"    · {} 个视频".format(counts.get(variant, 0))
            item = QtWidgets.QListWidgetItem(text)
            item.setData(QtCore.Qt.UserRole, variant)
            item.setSizeHint(QtCore.QSize(0, 38))
            self.variant_list.addItem(item)
        self.variant_list.setCurrentRow(0)
        row.addWidget(self.variant_list, 1)
        buttons = QtWidgets.QVBoxLayout()
        for text, target in [(u"移到最前", 'first'), (u"上移", 'up'),
                             (u"下移", 'down'), (u"移到最后", 'last')]:
            button = QtWidgets.QPushButton(text)
            button.clicked.connect(lambda checked=False, target=target: self.move_selected(target))
            buttons.addWidget(button)
        buttons.addStretch()
        row.addLayout(buttons)
        layout.addLayout(row, 1)
        footer = QtWidgets.QHBoxLayout()
        footer.addStretch()
        cancel = QtWidgets.QPushButton(u"取消提交")
        cancel.clicked.connect(self.reject)
        confirm = QtWidgets.QPushButton(u"确认顺序")
        confirm.setDefault(True)
        confirm.clicked.connect(self.accept)
        footer.addWidget(cancel)
        footer.addWidget(confirm)
        layout.addLayout(footer)

    def move_selected(self, target):
        current = self.variant_list.currentRow()
        if current < 0:
            return
        last = self.variant_list.count() - 1
        destination = {'first': 0, 'up': max(0, current - 1),
                       'down': min(last, current + 1), 'last': last}[target]
        item = self.variant_list.takeItem(current)
        self.variant_list.insertItem(destination, item)
        self.variant_list.setCurrentRow(destination)
        self.variant_list.scrollToItem(item)

    def ordered_variants(self):
        return [self.variant_list.item(index).data(QtCore.Qt.UserRole)
                for index in range(self.variant_list.count())]


class VariantOrderDialogInvoker(QtCore.QObject):
    request = QtCore.Signal(object)

    def __init__(self):
        super(VariantOrderDialogInvoker, self).__init__()
        self.request.connect(self._show, QtCore.Qt.QueuedConnection)
        self._dialogs = set()

    def _show(self, data):
        try:
            dialog = VariantOrderDialog(data['variants'], data['counts'], data['parent'])
            self._dialogs.add(dialog)

            def finished(result):
                if result == QtWidgets.QDialog.Accepted:
                    data['result'] = dialog.ordered_variants()
                self._dialogs.discard(dialog)
                data['event'].set()
                if data['loop'] is not None:
                    data['loop'].quit()
                dialog.deleteLater()

            # 包括关闭窗口、Esc、取消按钮，均结束等待，避免发布线程挂起。
            dialog.finished.connect(finished)
            dialog.show()
            dialog.raise_()
            dialog.activateWindow()
        except Exception:
            data['error'] = traceback.format_exc()
            data['event'].set()
            if data['loop'] is not None:
                data['loop'].quit()


_variant_order_dialog = None


def variant_order_dialog(variants, counts=None, parent=None):
    """Maya 和普通 Qt 应用通用；独立脚本主线程调用时自动创建 QApplication。"""
    _ensure_app()

    def get_invoker():
        global _variant_order_dialog
        if _variant_order_dialog is None:
            _variant_order_dialog = VariantOrderDialogInvoker()
        return _variant_order_dialog

    invoker = run_in_qt_main_thread(get_invoker)
    on_main_thread = is_maya_main_thread()
    data = {
        'variants': list(variants), 'counts': counts or {}, 'parent': parent,
        'result': None, 'error': None, 'event': threading.Event(),
        'loop': QtCore.QEventLoop() if on_main_thread else None,
    }
    invoker.request.emit(data)
    if on_main_thread:
        if not data['event'].is_set():
            execute = getattr(data['loop'], 'exec', None) or data['loop'].exec_
            execute()
    else:
        data['event'].wait()
    if data['error']:
        raise RuntimeError(data['error'])
    return data['result']


class ProgressUI(object):

    def __init__(
        self,
        title,
        maximum=1000,
        parent=None,
        enabled=True,
        logger=None
    ):
        self.title = title
        self.maximum = max(1, int(maximum))
        self.parent = parent if isinstance(parent, QtWidgets.QWidget) else None
        self.enabled = enabled
        self.logger = logger

        self.dialog = None
        self.value = 0
        self.text = ""
        self.closed = False

        self.update_queued = False
        self.last_update_time = 0.0

    def _log_error(self):
        if self.logger:
            try:
                self.logger.error(traceback.format_exc())
            except Exception:
                pass

    def _dispatch(self, func):

        if not self.enabled or self.closed or get_app() is None:
            return False

        if is_maya_main_thread():
            func()
        else:
            maya_utils.executeDeferred(func)

        return True

    def _ensure_dialog(self):

        if self.closed or get_app() is None:
            return None

        if self.dialog is not None:
            return self.dialog

        dlg = QtWidgets.QProgressDialog(self.parent)
        dlg.resize(600, 100)
        dlg.setWindowTitle(self.title)
        dlg.setLabelText(self.text or u"处理中...")
        dlg.setRange(0, self.maximum)
        dlg.setValue(self.value)
        dlg.setCancelButton(None)
        dlg.setMinimumDuration(0)
        dlg.setWindowModality(QtCore.Qt.WindowModal)
        dlg.setAutoClose(False)
        dlg.setAutoReset(False)
        dlg.show()
        dlg.raise_()

        self.dialog = dlg

        return dlg

    def show(self, text=u"处理中..."):

        if not self.enabled:
            return

        self.text = text
        self._dispatch(self._ensure_dialog)

    def update(self, value, text=None, force=False):

        if not self.enabled or self.closed:
            return

        self.value = max(0, min(self.maximum, int(value)))

        if text is not None:
            self.text = str(text)

        now = time.time()

        if not force and now - self.last_update_time < PROGRESS_UPDATE_INTERVAL:
            return

        self.last_update_time = now

        if self.update_queued:
            return

        self.update_queued = True

        def _update():

            self.update_queued = False

            if self.closed:
                return

            dlg = self._ensure_dialog()

            if dlg is None:
                return

            dlg.setLabelText(self.text)
            dlg.setValue(self.value)

        if not self._dispatch(_update):
            self.update_queued = False

    def step(self, text=None, amount=1):
        self.update(self.value + amount, text)

    def pump(self):

        if is_maya_main_thread():
            QtCore.QCoreApplication.processEvents()

    def finish(self, text=u"完成"):
        self.update(self.maximum, text, force=True)

    def close(self):

        if self.closed:
            return

        self.closed = True
        self.update_queued = False

        if self.dialog is None:
            return

        def _close():

            if self.dialog is None:
                return

            self.dialog.close()
            self.dialog.deleteLater()
            self.dialog = None

        if is_maya_main_thread():
            _close()
        elif get_app() is not None:
            maya_utils.executeDeferred(_close)


def parallel_map(
    items,
    func,
    workers,
    progress=None,
    progress_start=0,
    progress_end=1000,
    label=None,
    on_result=None
):
    items = list(items)

    if not items:
        return {}

    total = len(items)
    result = {}

    with ThreadPoolExecutor(
        max_workers=min(workers, total)
    ) as executor:

        future_items = {
            executor.submit(func, item): item
            for item in items
        }

        pending = set(future_items)
        done_count = 0

        while pending:

            done_set, pending = wait(
                pending,
                timeout=0.05,
                return_when=FIRST_COMPLETED
            )

            if not done_set:
                if progress:
                    progress.pump()
                continue

            last_item = None

            for future in done_set:

                item = future_items[future]
                value = future.result()

                result[item] = value
                done_count += 1
                last_item = item

                if on_result:
                    on_result(
                        item,
                        value,
                        done_count,
                        total
                    )

            if progress and label:

                value = (
                    progress_start
                    + (progress_end - progress_start)
                    * float(done_count)
                    / float(total)
                )

                progress.update(
                    value,
                    u"{} {}/{}\n{}".format(
                        label,
                        done_count,
                        total,
                        last_item
                    )
                )

    return result
